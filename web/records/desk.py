import base64
import io
import os
import shutil
from datetime import timedelta
from pathlib import Path

from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.sessions.models import Session
from django.core import signing
from django.db import connection, transaction
from django.db.models import Count, F, OuterRef, Subquery, Sum
from django.db.models.functions import TruncMonth
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST
from PIL import Image

from .deletion import Confirmation, hold
from .models import Attempt, Entry, Maintenance, OfficeControl, User, localdate
from .views import admin, audit, policy, save_version, scope


class Pause:
    def __init__(self, get_response):
        self.next = get_response

    def __call__(self, r):
        if (
            r.method not in ("GET", "HEAD", "OPTIONS")
            and r.path not in ("/login/", "/logout/", "/system/")
            and not (r.path == "/sharing/" and "remove" in r.POST)
            and OfficeControl.objects.filter(pk=1, paused=True).exists()
        ):
            return HttpResponse(
                "Maintenance in progress. No changes saved. Return after the administrator resumes work.",
                status=503,
            )
        return self.next(r)


def common(r):
    control = OfficeControl.objects.filter(pk=1).first()
    name = (control and control.portal_name) or policy().college
    if not r.user.is_authenticated:
        return {"brand": name, "control": control}
    topic = r.path.strip("/").split("/")[0] or "register"
    topic = {"delete": "recovery", "batch": "recovery", "guide": "register"}.get(
        topic, topic
    )
    return {
        "control": control,
        "topic": topic,
        "brand": name,
    }


def metrics(qs):
    monthly = list(
        qs.order_by()
        .annotate(month=TruncMonth("applied"))
        .values("month")
        .annotate(n=Count("pk"))
        .order_by("month")
    )
    halves = {}
    for row in monthly:
        d = row["month"]
        key = f"{d.year} " + ("Jan–Jun" if d.month <= 6 else "Jul–Dec")
        halves[key] = halves.get(key, 0) + row["n"]
    exams = qs.annotate(
        score=Subquery(
            Attempt.objects.filter(entry_id=OuterRef("pk"))
            .order_by("-pk")
            .values("marks")[:1]
        )
    ).exclude(score=None)
    tested = exams.count()
    return {
        "people": qs.values("student_id").order_by().distinct().count(),
        "pending": qs.filter(status="Applied").count(),
        "received": qs.exclude(method="").aggregate(v=Sum("fee"))["v"] or 0,
        "owed": qs.filter(method="", enrolled__isnull=False)
        .exclude(status="Left")
        .aggregate(v=Sum("fee"))["v"]
        or 0,
        "months": monthly,
        "halves": halves.items(),
        "tested": tested,
        "passrate": round(
            100 * exams.filter(score__gte=F("threshold")).count() / tested
        )
        if tested
        else None,
        "withdrawn": qs.filter(status="Left").count(),
        "distribution": qs.order_by()
        .values("offering__course")
        .annotate(n=Count("pk"))
        .order_by("-n"),
    }


@login_required
def calendar(r):
    events = []
    for o in scope(r).filter(retired=False):
        for field, title in [
            ("opens", "Admissions open"),
            ("closes", "Admissions close"),
            ("start", "Course starts"),
            ("end", "Course ends"),
        ]:
            day = getattr(o, field)
            if day:
                events.append((day, title, o))
    return render(
        r,
        "calendar.html",
        {"events": sorted(events, key=lambda x: x[0]), "today": localdate()},
    )


@login_required
@sensitive_post_parameters()
def password(r):
    f = PasswordChangeForm(r.user, r.POST or None)
    if f.is_valid():
        update_session_auth_hash(r, f.save())
        audit(r, "Changed own password")
        messages.success(r, "Password changed. Other sessions must sign in again.")
        return redirect("/")
    return render(r, "form.html", {"title": "Change my password", "form": f})


def logo(file):
    if not file or file.size > 512000:
        raise ValueError
    with Image.open(file, formats=["PNG", "JPEG"]) as im:
        if im.width * im.height > 4000000:
            raise ValueError
        im.thumbnail((180, 100))
        out = io.BytesIO()
        im.convert("RGBA").save(out, "PNG")
        return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def appearance(r):
    admin(r)
    control, _ = OfficeControl.objects.select_for_update().get_or_create(pk=1)
    institute = policy().college
    value = control.portal_name or ""
    if r.method == "POST":
        value = r.POST.get("portal_name", "").strip()
        upload = r.FILES.get("logo")
        remove = r.POST.get("remove_logo") == "yes"
        try:
            if len(value) > 120 or any(not ch.isprintable() for ch in value):
                raise ValueError("Use a single line of up to 120 characters.")
            if upload and remove:
                raise ValueError("Choose either a new logo or Remove current logo.")
            image = control.logo
            if remove:
                image = ""
            elif upload:
                try:
                    image = logo(upload)
                except (
                    OSError,
                    ValueError,
                    Image.DecompressionBombError,
                    SyntaxError,
                ) as exc:
                    raise ValueError(
                        "Choose a valid PNG or JPEG up to 500 KB and 4 megapixels."
                    ) from exc
        except ValueError as error:
            messages.error(r, str(error) + " Nothing was saved.")
        else:
            changes = []
            if value != (control.portal_name or ""):
                changes.append(
                    f"Name changed from {control.portal_name or institute} to {value or institute}"
                )
            if image != control.logo:
                changes.append("Logo updated" if image else "Logo removed")
            if changes:
                control.portal_name = value or None
                control.logo = image
                control.save(update_fields=["portal_name", "logo"])
                audit(r, "Portal appearance changed", d=" | ".join(changes))
            messages.success(r, "Portal appearance saved.")
            return redirect("/appearance/")
    return render(r, "appearance.html", {"value": value, "institute": institute})


@login_required
def system(r):
    admin(r)
    c, _ = OfficeControl.objects.get_or_create(pk=1)
    sessions = []
    for s in Session.objects.filter(expire_date__gt=timezone.now()):
        uid = s.get_decoded().get("_auth_user_id")
        if uid:
            u = User.objects.filter(pk=uid, is_active=True).first()
            if (
                u
                and s.get_decoded().get("_auth_user_hash") == u.get_session_auth_hash()
            ):
                sessions.append(
                    (
                        u,
                        s.expire_date,
                        salted_hmac("session-list", s.session_key).hexdigest(),
                        s.session_key == r.session.session_key,
                        s,
                    )
                )
    if r.method == "POST":
        op = r.POST.get("op")
        if op == "end":
            for u, _, token, own, s in sessions:
                if token == r.POST.get("token") and not own:
                    s.delete()
                    audit(r, "Session ended", d=u.username)
                    messages.success(r, "Session ended.")
                    break
        elif op in ("pause", "resume"):
            c.paused = op == "pause"
            c.save(update_fields=["paused"])
            audit(r, "Maintenance " + op)
        elif op in ("logo", "clear"):
            try:
                c.logo = logo(r.FILES.get("logo")) if op == "logo" else ""
                c.save(update_fields=["logo"])
                audit(r, "Office logo updated")
            except (OSError, ValueError, Image.DecompressionBombError, SyntaxError):
                messages.error(r, "Choose a PNG or JPEG under 500 KB and 4 megapixels.")
        return redirect("/system/")
    m = Maintenance.objects.first()
    size = None
    if connection.vendor == "postgresql":
        with connection.cursor() as cur:
            cur.execute("SELECT pg_database_size(current_database())")
            size = cur.fetchone()[0]
    return render(
        r,
        "system.html",
        {
            "sessions": sessions,
            "accounts": len({row[0].pk for row in sessions}),
            "size": size,
            "engine": connection.vendor,
            "free": shutil.disk_usage("/").free,
            "cluster": bool(os.getenv("OFFICE_K3S")),
            "m": m,
            "fresh": m
            and not m.last_error
            and m.last_backup
            and m.last_backup >= timezone.now() - timedelta(days=1),
        },
    )


def versions(rows):
    return [[e.pk, e.revision, e.student.revision] for e in rows]


@login_required
@require_POST
@sensitive_post_parameters()
@transaction.atomic
def batch(r):
    admin(r)
    mode = r.POST.get("mode")
    final = "review" in r.POST
    try:
        if final:
            uid, mode, expected = signing.loads(
                r.POST["review"], salt="bulk-review", max_age=600
            )
            if uid != r.user.pk:
                raise ValueError
            ids = [v[0] for v in expected]
        else:
            ids = [int(i) for i in r.POST.getlist("ids")]
        if not 1 <= len(ids) <= 50 or mode not in ["archive", "restore", "purge"]:
            raise ValueError
        rows = list(
            Entry.objects.select_for_update()
            .select_related("student", "offering")
            .filter(pk__in=ids)
            .order_by("pk")
        )
        if len(rows) != len(ids) or (final and versions(rows) != expected):
            raise ValueError
    except (ValueError, signing.BadSignature):
        messages.error(
            r,
            "Select 1 to 50 records and try again. If a record changed or 10 minutes passed, review it again.",
        )
        return redirect("/recovery/")
    from .views import cutoff

    for e in rows:
        issue = ""
        if mode == "archive" and (e.removed or e.status == "Active"):
            issue = (
                "Only non-active registrations outside the Recycle Bin can be archived."
            )
        if mode != "archive" and not e.removed:
            issue = "Select records in the Recycle Bin."
        elif mode == "restore" and (
            hasattr(e.student, "merged_identity")
            or e.removed < cutoff(policy().recovery_months)
            or (e.expiry and e.expiry <= localdate())
        ):
            issue = "The time to restore this record has passed."
        elif mode == "purge":
            issue = hold(e)
        if issue:
            messages.error(r, f"REG-{e.pk} · {issue} No records changed.")
            return redirect("/recovery/")
    token = signing.dumps([r.user.pk, mode, versions(rows)], salt="bulk-review")
    form = Confirmation(r.POST if final else None, initial={"stamp": "batch"})
    if final and form.is_valid():
        if r.user.check_password(form.cleaned_data["current"]):
            reason = form.cleaned_data["reason"]
            for e in rows:
                audit(r, "Bulk " + mode, e, reason)
                if mode == "purge":
                    student = e.student
                    e.attempt_set.all().delete()
                    e.delete()
                    student.cleanup_after_purge()
                else:
                    save_version(r, e, reason)
                    e.removed = localdate() if mode == "archive" else None
                    e.revision += 1
                    e.save()
            messages.success(r, f"{len(rows)} records processed.")
            return redirect("/recovery/")
        audit(r, "Bulk action refused")
        form.add_error("current", "Incorrect administrator password.")
    return render(
        r, "batch.html", {"rows": rows, "mode": mode, "review": token, "form": form}
    )


def articles(r):
    for line in (
        Path(__file__).with_name("guide.txt").read_text(encoding="utf8").splitlines()
    ):
        role, key, title, url, *steps = line.split("|")
        if key == "sharing" and (
            os.getenv("OFFICE_K3S") or getattr(r, "staff_remote", False)
        ):
            continue
        if role == "all" or r.user.is_superuser:
            yield {
                "key": key,
                "title": title,
                "url": url,
                "steps": steps,
                "image": (Path(__file__).parent / "pictures" / (key + ".png")).exists(),
            }


@login_required
def guide(r):
    q = r.GET.get("q", "").strip().lower()
    topics = [a for a in articles(r) if not q or q in str(a).lower()]
    return render(r, "guide.html", {"topics": topics, "q": q})


@login_required
def picture(r, slug):
    if any(a["key"] == slug and a["image"] for a in articles(r)):
        return FileResponse(
            open(Path(__file__).parent / "pictures" / (slug + ".png"), "rb"),
            content_type="image/png",
        )
    raise Http404
