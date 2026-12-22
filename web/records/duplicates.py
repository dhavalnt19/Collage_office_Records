"""Administrator review. No deletion of student records takes place here."""

from datetime import timedelta
from itertools import chain

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .matching import Index, fingerprint, identity, phone_key, signature, strength
from .models import (
    DuplicateReview,
    Entry,
    IdentityDecision,
    ProfileMerge,
    Student,
    localdate,
)
from .views import admin, audit, save_version

ACTIONS = {
    "archive": "Move duplicates to Recycle Bin",
    "merge": "Merge profiles",
    "undo": "Undo merge",
    "different": "Mark as different students",
    "recheck": "Return to duplicate review",
}


def can_archive(e):
    return not (
        e.removed
        or e.status not in ("Applied", "Declined")
        or e.method
        or e.paid_on
        or e.enrolled
        or e.exit_date
        or e.receipt != 1
        or e.certificate != 1
        or e.attempt_set.exists()
    )


def sheet(title, head, rows):
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Review")
    ws.append(head)
    for row in rows:
        cells = []
        for v in row:
            if isinstance(v, str):
                v = ILLEGAL_CHARACTERS_RE.sub("", v)
            cell = WriteOnlyCell(ws, value=v)
            if isinstance(v, str):
                cell.data_type = "s"
            cells.append(cell)
        ws.append(cells)
    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    response["Content-Disposition"] = f'attachment; filename="{title}.xlsx"'
    response["Cache-Control"] = "private, no-store"
    wb.save(response)
    return response


@login_required
def dashboard(r):
    admin(r)
    idx = Index()
    mode = r.GET.get("show", "possible")
    if mode not in ("possible", "applications", "verified"):
        mode = "possible"
    q = r.GET.get("q", "").strip().casefold()
    candidates = (
        idx.possible
        if mode == "possible"
        else {
            s
            for s, items in idx.entries.items()
            if not idx.dupes.isdisjoint(items.values())
        }
    )
    if mode == "verified":
        candidates = idx.verified

    def matching(s):
        return not q or q in f"{s.code} {s.name} {s.phone}".casefold()

    ids = sorted(i for i in candidates if matching(idx.people[i]))
    if r.GET.get("download"):

        def rows():
            for e in (
                Entry.objects.filter(student_id__in=ids, removed=None)
                .select_related("student", "offering")
                .order_by("student_id", "pk")
                .iterator()
            ):
                if mode == "applications" and e.pk not in idx.dupes:
                    continue
                s = e.student
                peers = idx.ignored[s.pk] if mode == "verified" else idx.matches(s.pk)
                if mode == "applications":
                    peers = peers & idx.same[e.offering_id]
                yield [
                    s.code,
                    s.name,
                    s.phone,
                    e.pk,
                    e.offering.course,
                    e.offering.batch,
                    e.status,
                    e.payment,
                    "Yes" if e.pk in idx.dupes else "No",
                    len(peers),
                    ", ".join(idx.people[p].code for p in sorted(peers)[:100]),
                ]

        audit(r, "Duplicate report exported", d=str(len(ids)))
        return sheet(
            "duplicate-review",
            [
                "Student ID",
                "Name",
                "Phone",
                "REG",
                "Course",
                "Batch",
                "Status",
                "Fee",
                "Same batch",
                "Matches",
                "Matching IDs (first 100)",
            ],
            rows(),
        )
    page = Paginator(ids, 25).get_page(r.GET.get("page"))
    items = []
    for sid in page:
        s = idx.people[sid]
        peers = idx.ignored[sid] if mode == "verified" else idx.matches(sid)
        if mode == "applications":
            peers = {
                p for p in peers if idx.entries[p].keys() & idx.entries[sid].keys()
            }
        items.append(
            (
                s,
                len(peers),
                [
                    (idx.people[p], strength(s, idx.people[p]))
                    for p in sorted(peers)[:3]
                ],
            )
        )
    removable = []
    if mode == "applications":
        apps = (
            Entry.objects.filter(pk__in=idx.dupes, student_id__in=list(page))
            .select_related("student", "offering")
            .prefetch_related("attempt_set")
            .order_by("offering_id", "pk")
        )
        for e in apps:
            peers = idx.matches(e.student_id) & idx.same[e.offering_id]
            removable.append(
                (
                    e,
                    can_archive(e),
                    [idx.entries[p][e.offering_id] for p in sorted(peers)[:50]],
                )
            )
    return render(
        r,
        "duplicates.html",
        {
            "items": items,
            "page": page,
            "q": r.GET.get("q", ""),
            "mode": mode,
            "count": len(idx.possible),
            "applications": len(idx.dupes),
            "merged": ProfileMerge.objects.select_related("source", "primary").order_by(
                "-id"
            ),
            "removable": removable,
        },
    )


@login_required
def peers(r, pk):
    admin(r)
    idx = Index()
    if pk not in idx.people:
        return redirect("/duplicates/")
    s = idx.people[pk]
    matches = sorted(idx.matches(pk) | idx.ignored[pk])
    page = Paginator(matches, 30).get_page(r.GET.get("page"))
    return render(
        r,
        "peers.html",
        {
            "student": s,
            "page": page,
            "items": [
                (idx.people[p], strength(s, idx.people[p]), p in idx.ignored[pk])
                for p in page
            ],
        },
    )


def compared(a, b):
    return [
        (k, x, y, x != y)
        for k, x, y in [
            ("Student ID", a.code, b.code),
            ("Name", a.name, b.name),
            ("Phone", a.phone, b.phone),
            ("Import ID", a.registration_ref, b.registration_ref),
        ]
        + [
            (k, a.extra.get(k), b.extra.get(k))
            for k in sorted(a.extra.keys() | b.extra.keys())
        ]
    ]


def conflict(a, b):
    if a.phone and b.phone and phone_key(a.phone) != phone_key(b.phone):
        return "Phone numbers differ. Check and correct the records before merging."
    if any(a.extra.get(k) and v and a.extra[k] != v for k, v in b.extra.items()):
        return "Additional student fields conflict. Resolve the differences first."
    if (
        a.registration_ref
        and b.registration_ref
        and a.registration_ref != b.registration_ref
    ):
        return "Different IndiaAI IDs require manual review. These profiles cannot be merged."
    return ""


@login_required
def compare(r, a, b):
    admin(r)
    first = get_object_or_404(Student, pk=a, merged_identity__isnull=True)
    second = get_object_or_404(Student, pk=b, merged_identity__isnull=True)
    if a == b or not strength(first, second):
        messages.error(r, "These profiles no longer match.")
        return redirect("/duplicates/")
    entries = list(
        Entry.objects.filter(student_id__in=(a, b))
        .select_related("student", "offering")
        .prefetch_related("attempt_set")
        .order_by("student_id", "pk")
    )
    overlaps = {
        e.offering_id for e in entries if e.student_id == a and not e.removed
    } & {e.offering_id for e in entries if e.student_id == b and not e.removed}
    for e in entries:
        e.overlap = e.offering_id in overlaps and not e.removed
        e.eligible = e.overlap and can_archive(e)
    return render(
        r,
        "compare.html",
        {
            "a": first,
            "b": second,
            "fields": compared(first, second),
            "entries": entries,
            "match": strength(first, second),
            "ignored": ignored(first, second),
            "conflict": conflict(first, second),
            "overlap": bool(overlaps),
        },
    )


def ignored(a, b):
    return IdentityDecision.objects.filter(
        first_id=min(a.pk, b.pk), second_id=max(a.pk, b.pk), signature=signature(a, b)
    ).exists()


def plan(op, ids, pair=None):
    if (
        op not in ACTIONS
        or not ids
        or len(set(ids)) != len(ids)
        or len(ids) > 50
        or min(ids) < 1
        or max(ids) > 2**63 - 1
    ):
        raise ValueError("Choose 1 to 50 different applications.")
    if op == "archive":
        selected = Entry.objects.filter(pk__in=ids).values_list(
            "student_id", "offering_id"
        )
        idx = Index()
        if not set(ids) <= idx.dupes:
            raise ValueError("Select only current same-batch matches.")
        keep = {}
        for sid, oid in selected:
            peers = idx.matches(sid) & idx.same[oid]
            if pair:
                if sid not in pair:
                    raise ValueError("Select an application from this comparison.")
                peers = peers.intersection(pair)
            choices = [
                idx.entries[p][oid] for p in peers if idx.entries[p][oid] not in ids
            ]
            if not choices:
                raise ValueError(
                    "Keep at least one matching registration for each application. Deselect the original."
                )
            keep[idx.entries[sid][oid]] = min(choices)
        if len(keep) != len(ids):
            raise ValueError("Records changed. Review again.")
        entries = list(
            Entry.objects.select_for_update()
            .select_related("student", "offering")
            .prefetch_related("attempt_set")
            .filter(pk__in=ids + list(keep.values()))
            .order_by("pk")
        )
        lookup = {e.pk: e for e in entries}
        if any(k not in lookup for k in chain(ids, keep.values())):
            raise ValueError("Records changed.")
        for eid, other in keep.items():
            e, peer = lookup[eid], lookup[other]
            if (
                not can_archive(e)
                or peer.removed
                or e.offering_id != peer.offering_id
                or not strength(e.student, peer.student)
                or ignored(e.student, peer.student)
            ):
                raise ValueError(
                    "Only duplicate pending or declined applications without enrollment, payment or exam records may be removed."
                )
        people = {e.student_id: e.student for e in entries}
        return entries, people, keep
    if len(ids) != 2:
        raise ValueError("Choose two profiles.")
    entries = list(
        Entry.objects.select_for_update()
        .select_related("student", "offering")
        .prefetch_related("attempt_set")
        .filter(student_id__in=ids)
        .order_by("pk")
    )
    people = {
        s.pk: s
        for s in Student.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    }
    if len(people) != 2:
        raise ValueError("Profile no longer available.")
    a, b = [people[i] for i in ids]
    if op == "undo":
        merge = ProfileMerge.objects.filter(primary=a, source=b).first()
        if not merge or not set(merge.moved) <= {
            e.pk for e in entries if e.student_id == a.pk
        }:
            raise ValueError("Original records are no longer available for undo.")
    else:
        if ProfileMerge.objects.filter(source_id__in=ids).exists() or not strength(
            a, b
        ):
            raise ValueError("Review the current profiles again.")
        if ignored(a, b) != (op == "recheck"):
            raise ValueError("The review status changed. Refresh the comparison.")
        if op == "merge":
            if conflict(a, b):
                raise ValueError(conflict(a, b))
            if b.registration_ref and not a.registration_ref:
                raise ValueError(
                    "Keep the profile with the IndiaAI registration ID so future imports can find it."
                )
            if b.aliases.exists():
                raise ValueError(
                    "Undo earlier merges into the second profile before merging it."
                )
            retained = {e.offering_id for e in entries if e.student_id == a.pk}
            if any(
                e.offering_id in retained and not e.removed
                for e in entries
                if e.student_id == b.pk
            ):
                raise ValueError(
                    "Conflicting batches. First remove only the duplicate pending application, then keep the profile with the original. Archived registrations also reserve their batch."
                )
            if not any(e.student_id == a.pk and not e.removed for e in entries):
                raise ValueError("Keep the profile with a current registration.")
    return entries, people, {}


def stamp(op, ids, entries, people, keep):
    return fingerprint(
        [
            op,
            ids,
            [identity(people[i]) for i in sorted(people)],
            [
                [
                    e.pk,
                    e.student_id,
                    e.offering_id,
                    e.offering.revision,
                    e.revision,
                    e.status,
                    e.removed,
                    e.method,
                    e.receipt,
                    e.certificate,
                    e.paid_on,
                    e.exit_date,
                    e.enrolled,
                    e.fee,
                    sorted((x.pk, x.marks, x.date) for x in e.attempt_set.all()),
                ]
                for e in entries
            ],
            keep,
        ]
    )


@login_required
@require_POST
@transaction.atomic
def review(r):
    admin(r)
    op = r.POST.get("operation")
    try:
        ids = list(map(int, r.POST.getlist("ids")))
        if op == "merge" and r.POST.get("primary") not in [str(i) for i in ids]:
            raise ValueError("Choose which profile to keep.")
        if op == "merge" and r.POST.get("primary") == str(ids[-1]):
            ids.reverse()
        pair = list(map(int, r.POST.getlist("pair"))) if op == "archive" else []
        if pair and len(set(pair)) != 2:
            raise ValueError("Review the selected pair again.")
        entries, people, keep = plan(op, ids, pair)
        job = DuplicateReview.objects.create(
            actor=r.user,
            operation=op,
            selection={"ids": ids, "pair": pair},
            signature=stamp(op, ids, entries, people, keep),
            state="ready" if op in ("different", "recheck") else "pending",
        )
        audit(r, "Duplicate review requested", d=f"{op} #{job.pk}")
        return redirect(f"/duplicates/review/{job.pk}/")
    except (ValueError, IndexError) as error:
        messages.error(r, str(error)[:240] or "Choose profiles to review.")
        return redirect("/duplicates/")


def execute(r, job, entries, people, keep, reason):
    op, ids = job.operation, job.selection["ids"]
    if op == "archive":
        for e in entries:
            if e.pk in ids:
                save_version(r, e, reason)
                e.removed = localdate()
                e.revision += 1
                e.save(update_fields=["removed", "revision"])
                audit(
                    r,
                    "Duplicate moved to Recycle Bin",
                    e,
                    f"Kept REG-{keep[e.pk]} · {reason}",
                )
        return
    a, b = [people[i] for i in ids]
    if op in ("different", "recheck"):
        qs = IdentityDecision.objects.filter(first_id=min(ids), second_id=max(ids))
        if op == "different":
            qs.update_or_create(
                first_id=min(ids),
                second_id=max(ids),
                defaults={"signature": signature(a, b)},
            )
        else:
            qs.delete()
    else:
        if op == "merge":
            moved = [e.pk for e in entries if e.student_id == b.pk and not e.removed]
            ProfileMerge.objects.create(primary=a, source=b, moved=moved)
        else:
            merge = ProfileMerge.objects.get(primary=a, source=b)
            moved = merge.moved
            merge.delete()
        for e in entries:
            if e.pk in moved:
                e.student = a if op == "merge" else b
                e.revision += 1
                e.save(update_fields=["student", "revision"])
                audit(
                    r, "Registration reassigned", e, f"{a.code} / {b.code} · {reason}"
                )
        for person in (a, b):
            person.revision += 1
            person.save(update_fields=["revision"])
    audit(r, ACTIONS[op], d=f"{a.code} / {b.code} · {reason}")


@login_required
@sensitive_post_parameters()
@transaction.atomic
def confirm(r, pk):
    admin(r)
    job = get_object_or_404(
        DuplicateReview.objects.select_for_update(), pk=pk, actor=r.user
    )
    if job.state in ("done", "failed") or timezone.now() - job.at > timedelta(
        minutes=10
    ):
        messages.error(
            r,
            "Backup failed, expired or review already used. No additional changes. Check the vault service and start again.",
        )
        return redirect("/duplicates/")
    if job.state != "ready":
        return render(r, "waiting.html", {"job": job})
    try:
        entries, people, keep = plan(
            job.operation, job.selection["ids"], job.selection["pair"]
        )
        if (
            stamp(job.operation, job.selection["ids"], entries, people, keep)
            != job.signature
        ):
            raise ValueError(
                "Records changed since review. Nothing saved. Review again."
            )
        if job.operation not in ("different", "recheck") and not job.archive:
            raise ValueError("Verified backup required.")
    except ValueError as error:
        messages.error(r, str(error))
        return redirect("/duplicates/")
    if r.method == "POST":
        reason = r.POST.get("reason", "").strip()
        if (
            not reason
            or "\x00" in reason
            or len(reason) > 150
            or not r.POST.get("confirm")
            or not r.user.check_password(r.POST.get("current", ""))
        ):
            audit(r, "Duplicate confirmation refused", d=f"Review {pk}")
            messages.error(
                r, "Enter a reason, tick the box and check the administrator password."
            )
        else:
            try:
                with transaction.atomic():
                    execute(r, job, entries, people, keep, reason)
                    job.state = "done"
                    job.save(update_fields=["state"])
                    audit(
                        r,
                        "Duplicate review completed",
                        d=f"#{pk} {job.operation} {job.archive}",
                    )
            except IntegrityError:
                messages.error(r, "Conflicting record. Nothing changed.")
                return redirect("/duplicates/")
            messages.success(r, ACTIONS[job.operation] + " · Saved")
            if job.operation == "archive" and len(people) == 2:
                left, right = sorted(people)
                return redirect(f"/duplicates/compare/{left}/{right}/")
            return redirect("/duplicates/")
    for e in entries:
        e.destination = keep.get(e.pk)
        if (
            job.operation == "merge"
            and e.student_id != job.selection["ids"][0]
            and not e.removed
        ):
            e.transfer = people[job.selection["ids"][0]].code
        if (
            job.operation == "undo"
            and e.pk in people[job.selection["ids"][1]].merged_identity.moved
        ):
            e.transfer = people[job.selection["ids"][1]].code
    return render(
        r,
        "duplicate_confirm.html",
        {
            "job": job,
            "action": ACTIONS[job.operation],
            "entries": entries,
            "people": [people[i] for i in job.selection["ids"] if i in people]
            if job.operation != "archive"
            else [],
            "primary": job.selection["ids"][0],
        },
    )


@login_required
def import_report(r):
    admin(r)
    data = r.session.get("india_preview" if r.GET.get("india") else "pending")
    if not data and not r.GET.get("india"):
        data = r.session.get("invalid_report")
    if not data or data.get("token") != r.GET.get("token"):
        messages.error(r, "Upload the file again to see its review.")
        return redirect("/import/")
    audit(r, "Import review downloaded")
    return sheet(
        "import-review",
        ["Row", "Student or import ID", "Name", "Phone", "Decision", "Check"],
        data.get("report", []),
    )
