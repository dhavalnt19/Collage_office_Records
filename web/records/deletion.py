"""Single-record reviews. All checks are repeated under row locks on POST."""

from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from .models import Attempt, Entry, ImportRun, Maintenance, Mapping, Offering, Student
from .views import admin, audit, cutoff, policy, save_version


class Confirmation(forms.Form):
    stamp = forms.CharField(widget=forms.HiddenInput)
    reason = forms.CharField(max_length=150, label="Reason (omit personal details)")
    current = forms.CharField(
        strip=False, widget=forms.PasswordInput, label="Your administrator password"
    )
    confirm = forms.BooleanField(
        label="I have checked the record and understand the result."
    )


def hold(e):
    if e.status in ("Completed", "Left") and e.exit_date:
        if e.expiry > timezone.localdate():
            return (
                f"Keep this record until {e.expiry} under the course retention policy."
            )
    elif e.status in ("Applied", "Declined") and not e.enrolled and not e.exit_date:
        if e.applied > cutoff(12 * e.years):
            return f"Keep this application for {e.years} years from {e.applied}."
    else:
        return "An enrollment needs a completion or withdrawal date before permanent deletion. Restore it and record the outcome."
    if not Maintenance.objects.filter(
        pk=1, last_error=None, last_backup__gte=timezone.now() - timedelta(days=1)
    ).exists():
        return "A verified backup from the last 24 hours is required. Run the Backup launcher and try again."
    return ""


@login_required
@sensitive_post_parameters()
@require_http_methods(["GET", "POST"])
@transaction.atomic
def review(request, kind, pk):
    admin(request)
    model = {
        "entry": Entry,
        "purge": Entry,
        "course": Offering,
        "import": ImportRun,
        "layout": Mapping,
        "exam": Attempt,
    }.get(kind)
    if not model:
        raise Http404
    blocked = ""
    entry = None
    back = "/imports/"
    title = "Delete permanently"
    if kind in ("entry", "purge", "exam"):
        # Lock in the same order as enrollment edits.
        entry_id = get_object_or_404(Attempt, pk=pk).entry_id if kind == "exam" else pk
        entry = get_object_or_404(Entry.objects.select_for_update(), pk=entry_id)
        student = Student.objects.select_for_update().get(pk=entry.student_id)
        obj = entry
        label = f"REG-{entry.pk} · {student} · {entry.offering} · {entry.status}"
        back = f"/record/{entry.pk}/"
        if kind == "entry":
            if entry.removed:
                raise Http404
            title = "Move to the Recycle Bin"
            effect = f"Hide this registration, fees and results from the register and alumni list. Other courses stay unchanged. You can restore this record for up to {policy().recovery_months} months."
            if entry.expiry:
                effect += f" The restore period ends at retention expiry on {entry.expiry}, even if earlier."
            if entry.status == "Active":
                blocked = "Record a withdrawal or completion before deleting an active enrollment."
        elif kind == "purge":
            if not entry.removed:
                raise Http404
            back = "/recovery/"
            blocked = hold(entry)
            shared = student.entry_set.exclude(pk=entry.pk).exists()
            effect = "Permanently erase this registration, fee details, exam results, certificate and previous versions. "
            effect += (
                "Other courses and the shared student profile stay."
                if shared
                else "This is the last registration, so the student profile will also be deleted."
            )
            effect += (
                " You cannot undo this. Audit history and existing backups remain."
            )
        else:
            obj = get_object_or_404(
                Attempt.objects.select_for_update(), pk=pk, entry=entry
            )
            label += f" · {obj.date} · {obj.marks}/100"
            title = "Delete exam attempt"
            effect = "Remove this score. The last remaining attempt determines eligibility. A previous version is saved."
            if entry.removed or entry.status != "Active":
                blocked = "Only an active enrollment can have scores corrected. Review its status first."
    else:
        obj = get_object_or_404(model.objects.select_for_update(), pk=pk)
        if kind == "course":
            label = str(obj)
            back = "/courses/"
            effect = (
                "Delete this course batch and its assignments. Faculty logins stay."
            )
            if obj.entry_set.exists() or obj.importrun_set.exists():
                blocked = "This batch has registrations, archived records or imports. Choose Edit course and close it to new students. Only empty batches can be deleted."
        elif kind == "import":
            label = f"Import #{pk} · {obj.offering} · {obj.at.date()} · {obj.total} applications"
            effect = "Remove this empty import summary. Audit history stays."
            if obj.entry_set.exists():
                blocked = "Applications still reference this import, including records in the Recycle Bin. Use batch reversal for unchanged applications."
        else:
            label = f"Column layout · {obj.name}"
            effect = "Delete this saved column mapping. Imported students stay."
    # Invalidate confirmation if the target, user, or consequences change.
    stamp = salted_hmac(
        "record-review",
        str(
            (
                request.user.pk,
                kind,
                pk,
                label,
                effect,
                getattr(obj, "revision", None),
                getattr(entry, "revision", None),
                getattr(obj, "columns", None),
            )
        ),
    ).hexdigest()
    form = Confirmation(
        request.POST if request.method == "POST" else None, initial={"stamp": stamp}
    )
    if request.method == "POST":
        if blocked or request.POST.get("stamp") != stamp:
            audit(request, "Deletion blocked", entry, f"{kind} #{pk}")
            messages.error(request, blocked or "The record changed. Review it again.")
            return redirect(request.path)
        if form.is_valid():
            if request.user.check_password(form.cleaned_data["current"]):
                reason = form.cleaned_data["reason"]
                detail = f"{kind} #{pk} · {reason}"
                if kind == "entry":
                    save_version(request, entry, reason)
                    entry.removed = timezone.localdate()
                    entry.revision += 1
                    entry.save()
                    audit(request, "Moved to the Recycle Bin", entry, detail)
                    messages.success(request, "Registration moved to the Recycle Bin.")
                    return redirect("/recovery/")
                if kind == "exam":
                    save_version(request, entry, reason)
                    entry.revision += 1
                    entry.save()
                action = {
                    "purge": "Registration permanently deleted",
                    "exam": "Exam attempt deleted",
                    "course": "Course batch deleted",
                    "import": "Import summary deleted",
                    "layout": "Column layout deleted",
                }[kind]
                audit(request, action, entry, detail)
                if kind == "purge":
                    entry.attempt_set.all().delete()
                obj.delete()
                if kind == "purge" and not student.entry_set.exists():
                    student.delete()
                messages.success(request, "Record deleted. History preserved.")
                return redirect(back)
            form.add_error("current", "Incorrect administrator password.")
        audit(request, "Deletion rejected", entry, f"{kind} #{pk}")
    return render(
        request,
        "delete.html",
        {
            "title": title,
            "label": label,
            "effect": effect,
            "blocked": blocked,
            "form": form,
            "back": back,
        },
    )
