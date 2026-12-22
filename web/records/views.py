import csv
import io
from datetime import date
from typing import ClassVar
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from defusedxml.common import DefusedXmlException
from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.debug import sensitive_post_parameters
from docx.opc.exceptions import PackageNotFoundError
from lxml.etree import XMLSyntaxError
from openpyxl.utils.exceptions import InvalidFileException

from .matching import Directory, name_key, phone_key, register_index
from .models import (
    Entry,
    Event,
    ImportRun,
    Maintenance,
    Mapping,
    Offering,
    Policy,
    Student,
    User,
    Version,
    localdate,
)


def admin(r):
    if not r.user.is_superuser:
        raise PermissionDenied


def scope(r):
    qs = Offering.objects.all()
    return qs if r.user.is_superuser else qs.filter(faculty=r.user)


def audit(r, a, e=None, d=""):
    Event.objects.create(actor=r.user, action=a, entry=e, detail=d)


def filtered(r, cohort=False):
    qs = allowed(r).select_related("offering", "student").order_by("-id")
    for key, field in [
        ("batch", "offering__batch"),
        ("status", "status"),
        ("course", "offering__course"),
        ("start", "applied__gte"),
        ("end", "applied__lte"),
    ]:
        if cohort and key == "status":
            continue
        if cohort:
            field = field.replace("applied", "enrolled")
        v = r.GET.get(key)
        if v:
            if key in ("start", "end"):
                try:
                    v = date.fromisoformat(v)
                except ValueError:
                    return qs.none()
            qs = qs.filter(**{field: v})
    q = r.GET.get("q", "").strip()
    qs = (
        qs.filter(
            Q(student__name__icontains=q)
            | Q(student__code__icontains=q)
            | Q(student__phone__icontains=q)
        )
        if q
        else qs
    )

    if r.user.is_superuser and r.GET.get("duplicate"):
        qs = register_index(r).apply(qs, r.GET["duplicate"])
    return qs


@login_required
def home(r):
    from django.core.paginator import Paginator

    from .desk import metrics

    data = filtered(r)
    groups = []
    for row in (
        filtered(r, True)
        .filter(enrolled__isnull=False)
        .values("offering__course", "offering__batch")
        .annotate(n=Count("enrolled"), done=Count("id", filter=Q(status="Completed")))
        .order_by("offering__batch", "offering__course")
    ):
        row["pct"] = round(row["done"] * 100 / row["n"]) if row["n"] else 0
        groups.append(row)
    opts = (
        scope(r) | Offering.objects.filter(pk__in=allowed(r).values("offering_id"))
        if not r.user.is_superuser
        else Offering.objects.all()
    )
    cycles = list(
        filtered(r, True)
        .exclude(enrolled=None)
        .values("offering__batch")
        .annotate(count=Count("id"))
        .order_by("offering__batch")
    )
    maximum = max((x["count"] for x in cycles), default=1)
    params = r.GET.copy()
    params.pop("page", None)
    extra = {}
    if r.user.is_superuser:
        index = register_index(r)
        extra = {"possible_count": len(index.possible), "dup_count": len(index.dupes)}
    return render(
        r,
        "home.html",
        {
            "maintenance": Maintenance.objects.first() if r.user.is_superuser else None,
            "cycles": cycles,
            **metrics(data),
            **extra,
            "maximum": maximum,
            "rows": Paginator(data, 25).get_page(r.GET.get("page")),
            "filters": params.urlencode(),
            "groups": groups,
            "total": data.count(),
            "active": data.filter(status="Active").count(),
            "done": data.filter(status="Completed").count(),
            "due": data.filter(fee__gt=0, method="", enrolled__isnull=False)
            .exclude(status="Left")
            .count(),
            "batches": opts.values_list("batch", flat=True).distinct(),
            "titles": opts.values_list("course", flat=True).distinct(),
            "states": ["Applied", "Active", "Completed", "Left", "Declined"],
        },
    )


@login_required
def export(r):
    admin(r)
    from openpyxl import Workbook

    wb = Workbook()
    sheet = wb.active
    sheet.append(
        [
            "ID",
            "Name",
            "Course",
            "Batch",
            "Application",
            "Status",
            "Fee",
            "Payment",
            "Exit",
            "Review date",
        ]
    )
    for idx, e in enumerate(filtered(r), 2):
        sheet.append(
            [
                e.student.code,
                e.student.name,
                e.offering.course,
                e.offering.batch,
                e.applied,
                e.status,
                e.fee,
                e.payment,
                e.exit_date,
                e.expiry,
            ]
        )
        for cell in (sheet.cell(idx, k) for k in range(1, 11)):
            if cell.data_type == "f":
                cell.data_type = "s"
    res = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    res["Content-Disposition"] = "attachment; filename=register.xlsx"
    wb.save(res)
    audit(r, "Exported register", d=str(sheet.max_row - 1) + " rows")
    return res


class FacultyForm(UserCreationForm):
    use_required_attribute = False
    first_name = forms.CharField(label="First name", max_length=150, required=False)
    last_name = forms.CharField(label="Last name", max_length=150, required=False)

    class Meta(UserCreationForm.Meta):
        fields = ("username", "first_name", "last_name")


class FacultyList(forms.ModelMultipleChoiceField):
    def label_from_instance(self, user):
        return teacher_name(user)


def teacher_name(user):
    return (
        f"{user.get_full_name()} ({user.username})"
        if user.get_full_name()
        else user.username
    )


class CourseForm(forms.ModelForm):
    stamp = forms.IntegerField(widget=forms.HiddenInput, initial=0)
    faculty = FacultyList(
        queryset=User.objects.filter(is_active=True, is_superuser=False).order_by(
            "username"
        ),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Offering
        fields = (
            "course",
            "batch",
            "start",
            "end",
            "fee",
            "pass_mark",
            "opens",
            "closes",
            "faculty",
            "retired",
        )
        widgets: ClassVar = {
            k: forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
            for k in ["start", "end", "opens", "closes"]
        }
        labels: ClassVar = {
            "course": "Course name",
            "batch": "Batch / intake",
            "fee": "Full fee (₹)",
            "pass_mark": "Pass mark out of 100",
            "start": "Course starts",
            "end": "Course ends",
            "opens": "Applications open",
            "closes": "Applications close",
            "retired": "Retire this course and close admissions",
        }

    def clean(self):
        d = super().clean()
        if d.get("start") and d.get("end") and d["end"] <= d["start"]:
            self.add_error("end", "Choose an end date after the start date.")
        if d.get("opens") and d.get("closes") and d["closes"] < d["opens"]:
            self.add_error("closes", "Choose a date on or after opening.")
        if d.get("stamp") != self.instance.revision:
            raise forms.ValidationError(
                "Another user changed this course. Reload before saving."
            )
        if (
            d.get("course")
            and d.get("batch")
            and Offering.objects.filter(
                course__iexact=d["course"], batch__iexact=d["batch"]
            )
            .exclude(pk=self.instance.pk)
            .exists()
        ):
            self.add_error(
                "batch",
                "This course and batch already exist. Edit the existing course or choose another batch.",
            )
        return d


@login_required
def catalog(r):
    admin(r)
    if r.method == "POST":
        return courses(r)
    q = r.GET.get("q", "").strip()
    items = (
        Offering.objects.prefetch_related("faculty")
        .annotate(applications=Count("entry", filter=Q(entry__removed=None)))
        .order_by("-id")
    )
    if q:
        items = items.filter(Q(course__icontains=q) | Q(batch__icontains=q))
    items = list(items)
    for item in items:
        item.names = ", ".join(
            teacher_name(t)
            for t in item.faculty.all()
            if not t.is_superuser and t.is_active
        )
        item.open_now = available(item, localdate())
    return render(r, "catalog.html", {"items": items, "q": q})


@login_required
@transaction.atomic
@sensitive_post_parameters("new-password1", "new-password2")
def courses(r, pk=None):
    admin(r)
    post = r.method == "POST"
    lookup = Offering.objects.select_for_update() if post else Offering.objects.all()
    obj = get_object_or_404(lookup, pk=pk) if pk else None
    before = list(obj.faculty.values_list("username", flat=True)) if obj else []
    locked = bool(obj and (obj.entry_set.exists() or obj.importrun_set.exists()))
    if post and "remove" in r.POST and obj:
        return redirect(f"/delete/course/{obj.pk}/")
    f = CourseForm(
        r.POST if post else None,
        instance=obj,
        initial={"stamp": obj.revision if obj else 0, **({} if obj else {"fee": 0})},
    )
    if locked:
        for k in ("course", "batch"):
            f.fields[k].disabled = True
    creating = post and any(v for k, v in r.POST.items() if k.startswith("new-"))
    new = FacultyForm(r.POST if creating else None, prefix="new")
    if post:
        valid = f.is_valid()
        if creating and not new.is_valid():
            valid = False
        if valid:
            try:
                with transaction.atomic():
                    teacher = new.save() if creating else None
                    f.instance.revision += 1
                    item = f.save()
                    if teacher:
                        item.faculty.add(teacher)
                        audit(r, "Created faculty login", d=teacher.username)
                    after = list(item.faculty.values_list("username", flat=True))
                    changes = [
                        f"{k}: {f.initial.get(k)} → {f.cleaned_data[k]}"
                        for k in f.changed_data
                        if k not in ("faculty", "stamp")
                    ]
                    changes.append(f"Faculty: {before} → {after}")
                    audit(
                        r,
                        "Updated course" if pk else "Added course",
                        d=str(item) + " • " + " | ".join(changes),
                    )
            except IntegrityError:
                f.add_error(
                    None,
                    "This course or username was just saved elsewhere. Reload and check the list.",
                )
            else:
                messages.success(
                    r,
                    f"{item} saved."
                    + (
                        f" Faculty login {teacher.username} created and assigned."
                        if teacher
                        else ""
                    ),
                )
                return redirect("/courses/")
    return render(
        r,
        "course.html",
        {
            "form": f,
            "new": new,
            "editing": bool(pk),
            "locked": locked,
            "adding": creating,
        },
    )


class Person(forms.Form):
    def __init__(self, *args, cfg=None, **kw):
        super().__init__(*args, **kw)
        if cfg:
            for label in cfg.labels:
                name = label.lstrip("*").strip()
                self.fields["field_" + name] = forms.CharField(
                    label=name, required=label.startswith("*"), max_length=200
                )

    code = forms.RegexField(r"^[a-zA-Z0-9_-]+$", max_length=32, label="Student ID")
    name = forms.CharField(max_length=100)
    phone = forms.CharField(required=False, max_length=20)

    def clean_code(self):
        return self.cleaned_data["code"].upper()


def new_code():
    import uuid

    return "STU-" + uuid.uuid4().hex[:12].upper()


class Admission(Person):
    code = None
    offering = forms.ModelChoiceField(
        Offering.objects.filter(retired=False).order_by("course", "batch"),
        label="Course and batch",
        empty_label="Choose a course",
        error_messages={"required": "Select a course and batch before you save."},
    )


def admission_message(o, day):
    if o.retired:
        return "This course is closed. Choose an open batch."
    if o.opens and day < o.opens:
        return (
            "Admissions open on "
            + o.opens.strftime("%d %b %Y")
            + ". Choose another batch or check the opening date under Courses."
        )
    if o.closes and day > o.closes:
        return (
            "Admissions closed on "
            + o.closes.strftime("%d %b %Y")
            + ". Choose another batch or check the closing date under Courses."
        )
    return ""


def create(r, o, d, cfg=None, run=None):
    if d.get("application date"):
        d["applied"] = date.fromisoformat(d["application date"])
    if not available(o, d.get("applied", localdate())):
        raise ValueError("Offering retired.")
    s, _ = Student.objects.get_or_create(
        code=d["code"],
        defaults={"name": d["name"], "phone": d["phone"], "extra": extras(d)},
    )
    s = Student.objects.select_for_update().get(pk=s.pk)
    if (
        hasattr(s, "merged_identity")
        or any(v and s.extra.get(k) != v for k, v in extras(d).items())
        or name_key(s.name) != name_key(d["name"])
        or (d["phone"] and phone_key(s.phone) != phone_key(d["phone"]))
    ):
        raise ValueError("Student ID already has different details.")
    e = Entry.objects.create(
        source=run,
        student=s,
        offering=o,
        applied=d.get("applied", localdate()),
        fee=o.fee,
        threshold=o.pass_mark,
        years=(cfg or policy()).years,
    )
    audit(r, "Application received", e)
    if d.get("enrolled"):
        e.enrolled = date.fromisoformat(d["enrolled"])
        e.status = "Active"
        if d.get("payment"):
            if (
                not o.fee
                or d["payment"] not in ["Cash", "Bank", "UPI"]
                or d.get("amount") != str(o.fee)
            ):
                raise ValueError
            e.method = d["payment"]
            e.paid_on = date.fromisoformat(d["paid on"])
        if d.get("marks"):
            e.attempt_set.create(
                marks=int(d["marks"]), date=date.fromisoformat(d["exam date"])
            )
        if d.get("outcome"):
            if d["outcome"] == "Completed" and int(d["marks"]) < o.pass_mark:
                raise ValueError
            e.status = d["outcome"]
            e.exit_date = date.fromisoformat(d["exit date"])
            if e.expiry <= localdate():
                raise ValueError
        e.save()
        audit(
            r, "Imported enrollment", e, f"{e.status} {e.method} {d.get('marks', '')}"
        )
    return e


@login_required
def apply(r):
    admin(r)
    initial = {}
    person = None
    candidates = []
    cfg = policy()
    if r.GET.get("student", "").isdigit() and len(r.GET["student"]) <= 18:
        person = get_object_or_404(
            Student, pk=r.GET["student"], merged_identity__isnull=True
        )
    if r.GET.get("offering", "").isdigit():
        initial["offering"] = r.GET["offering"]
    f = Admission(r.POST or None, cfg=cfg, initial=initial)
    if person:
        for k in list(f.fields):
            if k != "offering":
                del f.fields[k]
    today = localdate()
    if f.is_valid():
        d = f.cleaned_data
        try:
            with transaction.atomic():
                o = Offering.objects.select_for_update().get(pk=d["offering"].pk)
                problem = admission_message(o, today)
                if problem:
                    f.add_error("offering", problem)
                else:
                    if person:
                        person = Student.objects.select_for_update().get(pk=person.pk)
                        if Entry.objects.filter(student=person, offering=o).exists():
                            f.add_error(
                                "offering",
                                "This student already has an application for this batch. Check Register or the Recycle Bin.",
                            )
                        d.update(name=person.name, phone=person.phone, code=person.code)
                    else:
                        d["code"] = new_code()
                        directory = Directory()
                        matches = sorted(directory.find(d["name"], d.get("phone", "")))
                        candidates = [directory.people[i] for i in matches[:30]]
                        if matches and not r.POST.get("distinct"):
                            f.add_error(
                                None,
                                "Possible existing student. Check the records below before saving.",
                            )
                    if not f.errors:
                        d["applied"] = today
                        e = create(r, o, d, cfg)
                        if not person and candidates:
                            audit(r, "New student confirmed as distinct", e)
                        if r.POST.get("action") == "enroll":
                            e.status = "Active"
                            e.enrolled = today
                            e.save()
                            audit(r, "Enrolled at registration", e)
                        messages.success(
                            r, f"Saved {e.student.name} · {o} · {e.status}"
                        )
                        return redirect(
                            "/apply/?offering=" + str(o.pk)
                            if r.POST.get("action") == "another"
                            else f"/record/{e.pk}/"
                        )
        except (
            Offering.DoesNotExist,
            Student.DoesNotExist,
            IntegrityError,
            ValueError,
        ):
            f.add_error(
                None,
                "The student or batch changed while saving. Reload and check the register before retrying.",
            )
    choices = {
        str(o.pk): admission_message(o, today) for o in f.fields["offering"].queryset
    }
    return render(
        r,
        "admission.html",
        {
            "form": f,
            "person": person,
            "today": today,
            "choices": choices,
            "candidates": candidates,
        },
    )


@login_required
@transaction.atomic
def record(r, pk):
    e = get_object_or_404(allowed(r).select_for_update(), pk=pk)
    if r.method == "GET":
        audit(r, "Opened application", e)
    last = e.attempt_set.last()
    if r.method == "POST":
        a = r.POST.get("action")
        if a != "Exam":
            admin(r)
        old = e.status
        before = snapshot(e)
        detail = ""
        try:
            if str(e.revision) != r.POST.get("revision"):
                messages.error(
                    r,
                    "Someone changed this registration. Review the latest details and try again.",
                )
                return redirect(r.path)
            if old == "Applied" and a in ("Active", "Declined"):
                e.status = a
                if a == "Active":
                    e.enrolled = localdate()
            elif (
                old in ("Active", "Completed")
                and a == "Pay"
                and e.payment == "Unpaid"
                and r.POST.get("method") in ["Cash", "UPI", "Bank"]
            ):
                e.method = r.POST["method"]
                e.paid_on = localdate()
                detail = f"{e.method} INR {e.fee}"
            elif old == "Active" and a == "Exam":
                score = int(r.POST.get("marks", ""))
                if not 0 <= score <= 100:
                    raise ValueError
                e.attempt_set.create(marks=score)
                detail = f"{score}/100"
            elif old == "Active" and a in ("Left", "Completed"):
                if a == "Completed" and (not last or last.marks < e.threshold):
                    raise ValueError
                day = date.fromisoformat(r.POST.get("exit", ""))
                if not e.enrolled <= day <= localdate() or (last and day < last.date):
                    raise ValueError
                e.status = a
                e.exit_date = day
                detail = str(day)
            else:
                raise ValueError
        except ValueError:
            messages.error(
                r,
                (
                    "Enter a whole number from 0 to 100 for an active student."
                    if a == "Exam"
                    else "Check the last exam score and exit date. The date cannot be before the last exam or after today."
                    if a in ("Completed", "Left")
                    else "This record may have changed. Refresh the page and check its status before saving again."
                ),
            )
        else:
            Version.objects.create(entry=e, actor=r.user, reason=a, snapshot=before)
            e.revision += 1
            e.save()
            audit(r, a, e, f"{old} → {e.status} {detail}")
        return redirect(r.path)
    return render(
        r, "record.html", {"e": e, "last": last, "today": localdate(), "cfg": policy()}
    )


@login_required
def log(r):
    from django.core.paginator import Paginator

    rows = Event.objects.select_related("actor").order_by("-pk")
    if not r.user.is_superuser:
        rows = rows.filter(actor=r.user)
    return render(
        r, "log.html", {"rows": Paginator(rows, 100).get_page(r.GET.get("page"))}
    )


history_fields = [
    "application date",
    "enrolled",
    "marks",
    "exam date",
    "payment",
    "amount",
    "paid on",
    "outcome",
    "exit date",
]


def validate_history(values):
    from decimal import Decimal, InvalidOperation

    row = {k: v for k, v in values.items() if k in history_fields and v}
    if not row:
        return {}
    for k in ["application date", "enrolled", "exam date", "paid on", "exit date"]:
        if k in row:
            row[k] = date.fromisoformat(row[k].split(" ")[0]).isoformat()
    first = row.get("application date", localdate().isoformat())
    last = row.get("exit date", localdate().isoformat())
    if not first <= row["enrolled"] <= last <= localdate().isoformat():
        raise ValueError
    if ("marks" in row) != ("exam date" in row):
        raise ValueError
    if "marks" in row and (
        not 0 <= int(row["marks"]) <= 100
        or not row["enrolled"] <= row["exam date"] <= last
    ):
        raise ValueError
    if ("exit date" in row) != ("outcome" in row) or row.get("outcome", "Left") not in [
        "Completed",
        "Left",
    ]:
        raise ValueError
    if row.get("outcome") == "Completed" and "marks" not in row:
        raise ValueError
    if any(k in row for k in ["amount", "paid on", "payment"]):
        if not row["enrolled"] <= row["paid on"] <= localdate().isoformat() or row[
            "payment"
        ] not in ["Cash", "UPI", "Bank"]:
            raise ValueError
        try:
            amount = Decimal(row["amount"])
            if not 0 < amount < 100000000 or amount != amount.quantize(Decimal(".01")):
                raise ValueError
            row["amount"] = f"{amount:.2f}"
        except InvalidOperation:
            raise ValueError
    return row


class FileProblem(ValueError):
    """Plain-language feedback for a file the user can correct."""


def parse(f, mapping=None, cfg=None, history=False, invalid=None):
    if f.size > 2_000_000:
        raise FileProblem("Choose a file smaller than 2 MB.")
    ext = f.name.lower().split(".")[-1]
    if ext not in ("csv", "xlsx", "docx"):
        raise FileProblem("Choose a CSV, Excel (.xlsx) or Word (.docx) file.")
    if ext == "csv":
        rows = csv.reader(io.StringIO(f.read().decode("utf-8-sig")))
    else:
        import zipfile

        with zipfile.ZipFile(f) as z:
            if any(i.filename.lower().endswith("vbaproject.bin") for i in z.infolist()):
                raise ValueError
            if sum(i.file_size for i in z.infolist()) > 12000000:
                raise ValueError
        f.seek(0)
        if ext == "xlsx":
            from openpyxl import load_workbook

            sheet = load_workbook(f, read_only=True).worksheets[0]
            if (sheet.max_row or 0) > 1501 or (sheet.max_column or 0) > 80:
                raise ValueError
            rows = sheet.values
        elif ext == "docx":
            from docx import Document

            doc = Document(f)
            if doc.tables:
                table = doc.tables[0]
                matrix = [[c.text for c in row.cells] for row in table.rows]
                rows = (
                    zip(*matrix)
                    if matrix
                    and all(len(x) == 2 for x in matrix)
                    and matrix[0][0].lower() in ["code", "student id", "student code"]
                    and matrix[0][1].lower()
                    not in ["name", "student name", "full name"]
                    else matrix
                )
            else:
                pairs = [p.text.split(":", 1) for p in doc.paragraphs if ":" in p.text]
                rows = zip(*pairs)
        else:
            raise ValueError
    rows = iter(rows)
    headers = [str(x).strip().lower() for x in next(rows)]
    aliases = {
        "code": ["code", "id", "student id", "student code", "registration no"],
        "name": ["name", "student name", "applicant name", "full name"],
        "phone": ["phone", "mobile", "mobile number", "contact no", "contact"],
    }
    if history:
        aliases.update({k: [k] for k in history_fields})
    for label in cfg.labels if cfg else []:
        key = label.lstrip("*").strip()
        aliases["field_" + key] = [key.lower()]
    for key, value in (mapping or {}).items():
        if value:
            aliases[key] = [value.strip().lower()]
    indexes = {}
    for key, values in aliases.items():
        hits = [i for i, v in enumerate(headers) if v in values]
        if len(hits) > 1:
            raise ValueError
        if hits:
            indexes[key] = hits[0]
    if not {"code", "name"} <= indexes.keys() or len(set(indexes.values())) != len(
        indexes
    ):
        raise FileProblem(
            "Check the first row. Include separate code and name columns, as in Standard.csv."
        )
    out = []
    for number, row in enumerate(rows, 2):
        if not any(row):
            continue
        if len(out) >= 1500:
            raise ValueError
        values = {
            k: str(row[i]).strip() if i < len(row) and row[i] is not None else ""
            for k, i in indexes.items()
        }
        if number > 1501:
            raise FileProblem("Use up to 1,500 rows.")
        try:
            if any(v.startswith("=") for v in values.values()):
                raise FileProblem(
                    f"Row {number} contains a formula. Paste the value instead."
                )
            form = Person(values, cfg=cfg)
            if not form.is_valid():
                key = next(iter(form.errors))
                raise FileProblem(
                    f"Row {number} · {form.fields[key].label or key}: {form.errors[key][0]}"
                )
            try:
                out.append(
                    form.cleaned_data | (validate_history(values) if history else {})
                )
            except (ValueError, KeyError, OverflowError) as exc:
                raise FileProblem(
                    f"Row {number} · Check the dates, payment and exam details against History.csv."
                ) from exc
            if invalid is not None:
                out[-1]["_line"] = number
        except FileProblem as exc:
            if invalid is None:
                raise
            invalid.append(
                [
                    number,
                    *[values.get(k, "")[:100] for k in ("code", "name", "phone")],
                    "Invalid",
                    str(exc),
                ]
            )
    if not out and not invalid:
        raise ValueError
    return out


@login_required
def bulk(r):
    import uuid

    from .import_review import review_rows

    admin(r)
    if r.method == "POST" and (
        "india" in r.POST or "india_confirm" in r.POST or "remap" in r.POST
    ):
        from .india import india_import

        return india_import(r)
    data = None
    cfg = policy()
    if r.method == "POST":
        if "confirm" in r.POST:
            data = r.session.get("pending")
            if data and (
                "report" not in data
                or (data.get("issues") and r.POST.get("valid_only") != "yes")
            ):
                r.session.pop("pending")
                messages.error(
                    r,
                    "Fix the flagged records and preview again. Nothing was imported.",
                )
            elif data and data["token"] == r.POST.get("confirm"):
                r.session.pop("pending")
                try:
                    with transaction.atomic():
                        o = Offering.objects.select_for_update().get(pk=data["id"])
                        if (
                            o.revision != data["revision"]
                            or data["fields"] != cfg.fields
                        ):
                            raise ValueError
                        review, valid = review_rows(
                            data["rows"], o, invalid=data["invalid_rows"]
                        )
                        if not valid or review["report"] != data["report"]:
                            raise ValueError
                        run = ImportRun.objects.create(
                            token=data["token"],
                            actor=r.user,
                            offering=o,
                            total=len(valid),
                        )
                        for d in valid:
                            create(r, o, d, cfg, run)
                        audit(
                            r,
                            "Imported applications",
                            d=f"{len(valid)} saved, {len(review['issues'])} skipped • {o}",
                        )
                    messages.success(
                        r,
                        f"Import complete. {len(valid)} saved. {len(review['issues'])} skipped.",
                    )
                    return redirect("/")
                except (Offering.DoesNotExist, IntegrityError, ValueError, KeyError):
                    messages.error(
                        r,
                        "Duplicate, closed intake or changed settings. No rows saved.",
                    )
            else:
                messages.error(r, "Preview changed or expired. Preview the file again.")
            data = None
        else:
            r.session.pop("pending", None)
            r.session.pop("invalid_report", None)
            try:
                o = Offering.objects.get(pk=r.POST["offering"], retired=False)
                cols = {
                    k: r.POST.get("col_" + k, "").strip()
                    for k in ["code", "name", "phone"]
                }
                if r.POST.get("mapping"):
                    cols = Mapping.objects.get(pk=r.POST["mapping"]).columns
                invalid = []
                rows = parse(r.FILES["file"], cols, cfg, "history" in r.POST, invalid)
                review, valid = review_rows(rows, o, invalid=invalid)
                if not valid and review["invalid"] == review["total"]:
                    # Show the error report even when there is nothing to import.
                    messages.error(r, review["issues"][0])
                name = r.POST.get("layout", "").strip()[:60]
                if name:
                    Mapping.objects.update_or_create(
                        name=name, defaults={"columns": cols}
                    )
                    audit(r, "Saved import layout", d=name)
                data = {
                    **review,
                    "invalid_rows": invalid,
                    "id": o.pk,
                    "title": str(o),
                    "rows": rows,
                    "token": uuid.uuid4().hex,
                    "revision": o.revision,
                    "fields": cfg.fields,
                }
                if valid or review["duplicates"] or review["possible"]:
                    r.session["pending"] = data
                else:
                    r.session["invalid_report"] = data
            except FileProblem as error:
                messages.error(r, f"{error} No records were added.")
            except (
                KeyError,
                IndexError,
                TypeError,
                AttributeError,
                ValueError,
                OverflowError,
                StopIteration,
                RuntimeError,
                Offering.DoesNotExist,
                Mapping.DoesNotExist,
                InvalidFileException,
                PackageNotFoundError,
                BadZipFile,
                ParseError,
                XMLSyntaxError,
                DefusedXmlException,
                csv.Error,
                OSError,
            ) as exc:
                import logging

                logging.getLogger(__name__).warning(
                    "Import rejected (%s)", type(exc).__name__
                )
                messages.error(
                    r,
                    "Check file type, layout, required fields, full fees, dates, formulas and duplicate IDs. No rows imported.",
                )
    return render(
        r,
        "bulk.html",
        {
            "data": data,
            "items": Offering.objects.filter(retired=False),
            "layouts": Mapping.objects.all(),
        },
    )


def policy():
    return Policy.objects.get_or_create(pk=1)[0]


def available(o, day):
    return (
        not o.retired
        and (not o.opens or o.opens <= day)
        and (not o.closes or day <= o.closes)
    )


def allowed(r):
    qs = Entry.objects.filter(removed=None)
    if r.user.is_superuser:
        return qs
    mine = Entry.objects.filter(assigned=r.user)
    overrides = Entry.objects.filter(assigned__isnull=False)
    return qs.filter(needs_assignment=False).filter(
        Q(pk__in=mine) | (Q(offering__in=scope(r)) & ~Q(pk__in=overrides))
    )


def live(r):
    return HttpResponse("OK")


def health(r):
    from django.db import connection

    with connection.cursor() as c:
        c.execute("SELECT 1 FROM records_entry LIMIT 1")
    return HttpResponse("OK")


class SettingsForm(forms.ModelForm):
    class Meta:
        model = Policy
        fields = "__all__"
        labels: ClassVar = {
            "years": "Keep records for (years)",
            "recovery_months": "Allow restore for (months)",
            "backup_months": "Keep backups for (months)",
            "backup_hour": "Daily backup hour (India, 0–23)",
            "fields": "Extra student details",
            "college": "Institute name",
        }
        help_texts: ClassVar = {
            "years": "At least 3 years after the student finishes or leaves. Applies to new registrations.",
            "backup_hour": "For example, enter 20 for 8 pm.",
        }

    def clean_fields(self):
        value = self.cleaned_data["fields"]
        names = [
            x.strip().lstrip("*").strip().lower() for x in value.split(",") if x.strip()
        ]
        if (
            len(set(names)) != len(names)
            or any(not n or n in ["code", "name", "phone"] for n in names)
            or len(names) > 15
        ):
            raise forms.ValidationError("Use up to 15 distinct field names.")
        return value


@login_required
@transaction.atomic
def settings_page(r):
    admin(r)
    obj = policy()
    obj = Policy.objects.select_for_update().get(pk=obj.pk)
    f = SettingsForm(r.POST or None, instance=obj)
    if f.is_valid():
        audit(
            r,
            "Settings changed",
            d=" | ".join(
                f"{k}: {f.initial[k]} → {f.cleaned_data[k]}" for k in f.changed_data
            ),
        )
        f.save()
        messages.success(r, "Settings saved.")
        return redirect("/settings/")
    return render(r, "form.html", {"form": f, "title": "Office settings"})


def snapshot(e):
    return {
        "name": e.student.name,
        "phone": e.student.phone,
        "extra": e.student.extra,
        "status": e.status,
        "enrolled": str(e.enrolled or ""),
        "exit": str(e.exit_date or ""),
        "removed": str(e.removed or ""),
        "scores": [[a.marks, str(a.date)] for a in e.attempt_set.order_by("id")],
        "method": e.method,
    }


def save_version(r, e, reason):
    Version.objects.create(
        entry=e, actor=r.user, reason=reason[:200], snapshot=snapshot(e)
    )


def cutoff(months):
    from calendar import monthrange

    d = localdate()
    y, m = divmod(d.year * 12 + d.month - 1 - months, 12)
    return date(y, m + 1, min(d.day, monthrange(y, m + 1)[1]))


@login_required
@transaction.atomic
def manage(r, pk):
    admin(r)
    e = get_object_or_404(Entry.objects.select_for_update(), pk=pk)
    s = Student.objects.select_for_update().get(pk=e.student_id)
    e.student = s
    if hasattr(s, "merged_identity"):
        messages.error(
            r,
            "Undo this profile merge under Duplicates before restoring archived records.",
        )
        return redirect("/duplicates/")
    cfg = policy()
    versions = e.version_set.filter(at__date__gte=cutoff(cfg.recovery_months)).order_by(
        "-id"
    )
    if e.expiry and e.expiry <= localdate():
        versions = versions.none()
    if r.method == "POST":
        reason = r.POST.get("reason", "").strip()[:180]
        op = r.POST.get("op")
        try:
            with transaction.atomic():
                if (
                    not reason
                    or str(e.revision) != r.POST.get("rev")
                    or str(s.revision) != r.POST.get("student_rev")
                ):
                    raise ValueError
                save_version(r, e, reason)
                if op == "restore" and str(e.pk) != str(r.POST.get("entry", e.pk)):
                    raise ValueError
                if (
                    op == "recover"
                    and e.removed
                    and not hasattr(s, "merged_identity")
                    and e.removed >= cutoff(cfg.recovery_months)
                    and (not e.expiry or e.expiry > localdate())
                ):
                    e.removed = None
                elif e.removed:
                    raise ValueError
                elif op == "archive" and e.status != "Active":
                    e.removed = localdate()
                elif op == "assign":
                    e.assigned.set(
                        User.objects.filter(
                            is_superuser=False,
                            is_active=True,
                            is_staff=False,
                            pk__in=r.POST.getlist("teachers"),
                        )
                    )
                    e.needs_assignment = False
                elif op == "reverse" and e.method:
                    reason = f"R-{e.pk}-{e.receipt} {e.method} INR {e.fee} • " + reason
                    e.receipt += 1
                    e.method = ""
                    e.paid_on = None
                elif op == "reissue" and e.status == "Completed":
                    e.certificate += 1
                elif op == "reopen" and e.status in ["Completed", "Left"]:
                    e.certificate += 1
                    e.status = "Active"
                    e.exit_date = None
                elif op == "correct exit" and e.exit_date:
                    d = date.fromisoformat(r.POST.get("day", ""))
                    if (
                        not e.enrolled <= d <= localdate()
                        or e.attempt_set.filter(date__gt=d).exists()
                    ):
                        raise ValueError
                    e.exit_date = d
                    e.certificate += 1
                elif op == "profile":
                    f = Person(dict(r.POST.items()) | {"code": s.code}, cfg=cfg)
                    if not f.is_valid():
                        raise ValueError
                    s.name = f.cleaned_data["name"]
                    s.phone = f.cleaned_data["phone"]
                    s.extra.update(extras(f.cleaned_data))
                    s.revision += 1
                    s.save()
                elif op == "restore":
                    v = versions.exclude(pk=e.version_set.latest("pk").pk).get(
                        pk=r.POST.get("version")
                    )
                    old = v.snapshot
                    if r.POST.get("part") == "profile":
                        s.name, s.phone, s.extra = (
                            old["name"],
                            old["phone"],
                            old["extra"],
                        )
                        s.revision += 1
                        s.save()
                    else:
                        if old["removed"] or (e.method and not old["enrolled"]):
                            raise ValueError
                        e.status = old["status"]
                        e.enrolled = (
                            date.fromisoformat(old["enrolled"])
                            if old["enrolled"]
                            else None
                        )
                        e.exit_date = (
                            date.fromisoformat(old["exit"]) if old["exit"] else None
                        )
                        if e.expiry and e.expiry <= localdate():
                            raise ValueError
                        e.certificate += 1
                        e.attempt_set.all().delete()
                        for mark, day in old["scores"]:
                            e.attempt_set.create(marks=mark, date=day)
                    reason = f"Version {v.pk} • " + reason
                else:
                    raise ValueError
                e.revision += 1
                e.save()
                audit(r, op, e, reason)
        except (ValueError, Version.DoesNotExist):
            messages.error(
                r,
                "Check the reason, required fields, dates and revision. Expired records cannot be restored.",
            )
        else:
            messages.success(r, "Change recorded.")
        return redirect(r.path)
    f = Person(
        cfg=cfg,
        initial={
            "name": s.name,
            "phone": s.phone,
            **{"field_" + k: v for k, v in s.extra.items()},
        },
    )
    del f.fields["code"]
    return render(
        r,
        "manage.html",
        {
            "e": e,
            "versions": versions,
            "form": f,
            "teachers": User.objects.filter(
                is_superuser=False, is_active=True, is_staff=False
            ),
            "selected": list(e.assigned.values_list("id", flat=True)),
        },
    )


@login_required
def recovery(r):
    admin(r)
    from datetime import timedelta

    qs = Entry.objects.select_related("student", "offering")
    return render(
        r,
        "recovery.html",
        {
            "deleted": qs.exclude(removed=None),
            "upcoming": [
                e
                for e in qs.exclude(exit_date=None)
                if localdate() < e.expiry <= localdate() + timedelta(days=90)
            ],
            "due": [e for e in qs.exclude(exit_date=None) if e.expiry <= localdate()],
        },
    )


def extras(d):
    return {k[6:]: v for k, v in d.items() if k.startswith("field_")}


@login_required
@transaction.atomic
def imports(r):
    admin(r)
    if r.method == "POST":
        run = get_object_or_404(
            ImportRun.objects.select_for_update(), pk=r.POST.get("run")
        )
        entries = list(run.entry_set.select_for_update().order_by("pk"))
        reason = r.POST.get("reason", "").strip()[:150]
        if (
            not reason
            or run.reverted
            or len(entries) != run.total
            or any(e.revision or e.removed or e.status != "Applied" for e in entries)
        ):
            messages.error(
                r, "Cannot undo. Check the reason and whether any records have changed."
            )
        else:
            for e in entries:
                save_version(r, e, reason)
                e.removed = localdate()
                e.revision += 1
                e.save()
                audit(r, "Reversed import", e, reason)
            run.reverted = True
            run.save()
            messages.success(r, "Applications moved to the Recycle Bin.")
        return redirect("/imports/")
    from django.core.paginator import Paginator

    runs = ImportRun.objects.select_related("actor", "offering").order_by("-id")
    return render(
        r,
        "imports.html",
        {
            "runs": Paginator(runs, 50).get_page(r.GET.get("page")),
            "layouts": Mapping.objects.order_by("name"),
        },
    )


class FacultyReset(SetPasswordForm):
    current = forms.CharField(
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
        label="Your administrator password",
    )
    reason = forms.ChoiceField(
        choices=[
            ("", "Select a reason"),
            ("Forgotten", "Forgotten password"),
            ("Requested", "Faculty request"),
            ("Security", "Security precaution"),
        ]
    )


@login_required
@sensitive_post_parameters()
@transaction.atomic
def faculty(r, pk=None, restore=False):
    admin(r)
    users = User.objects.filter(
        is_active=True, is_superuser=False, is_staff=False
    ).order_by("username")
    inactive = User.objects.filter(
        is_active=False, is_superuser=False, is_staff=False
    ).order_by("username")
    target = None
    form = None
    if pk:
        target = get_object_or_404(
            (inactive if restore else users).select_for_update(), pk=pk
        )
        form = FacultyReset(target, r.POST or None)
        if restore:
            form.fields["reason"].choices = [("Returning", "Returning faculty")]
        if r.method == "POST":
            if form.is_valid():
                if not r.user.check_password(form.cleaned_data["current"]):
                    form.add_error("current", "Incorrect administrator password.")
                elif target.check_password(form.cleaned_data["new_password1"]):
                    form.add_error("new_password1", "Choose a different password.")
                else:
                    target.is_active = True
                    form.save()
                    audit(
                        r,
                        "Faculty restored" if restore else "Faculty password reset",
                        d=f"{target.username} • {form.cleaned_data['reason']}",
                    )
                    messages.success(
                        r,
                        f"{target.username} restored. Assign courses separately."
                        if restore
                        else f"Password changed for {target.username}. Previous sessions will require sign-in.",
                    )
                    return redirect("/faculty/")
            audit(r, "Faculty password reset rejected", d=target.username)
    return render(
        r,
        "faculty.html",
        {
            "teachers": users,
            "target": target,
            "form": form,
            "inactive": inactive,
            "restore": restore,
            "pending": Entry.objects.filter(
                needs_assignment=True, removed=None
            ).select_related("student", "offering"),
        },
    )


class Removal(forms.Form):
    reason = forms.ChoiceField(
        choices=[
            ("", "Choose a reason"),
            ("Left", "Left institution"),
            ("Transferred", "Transferred"),
            ("Inactive", "No longer teaching"),
            ("Duplicate", "Duplicate login"),
        ]
    )
    current = forms.CharField(
        widget=forms.PasswordInput, label="Your administrator password"
    )
    confirm = forms.BooleanField(
        label="I confirm removal of this faculty login and its assignments."
    )


@login_required
@sensitive_post_parameters()
@transaction.atomic
def remove_teacher(r, pk):
    admin(r)
    teacher = get_object_or_404(
        User.objects.select_for_update(),
        pk=pk,
        is_active=True,
        is_superuser=False,
        is_staff=False,
    )
    courses = Offering.objects.filter(faculty=teacher)
    individual = Entry.objects.filter(assigned=teacher)
    form = Removal(r.POST or None)
    if r.method == "POST":
        if form.is_valid():
            if r.user.check_password(form.cleaned_data["current"]):
                teacher.is_active = False
                teacher.set_unusable_password()
                teacher.save(update_fields=["password", "is_active"])
                for o in courses.select_for_update().order_by("pk"):
                    o.faculty.remove(teacher)
                    o.revision += 1
                    o.save(update_fields=["revision"])
                    audit(
                        r,
                        "Course assignment removed",
                        d=f"{teacher.username} · course {o.pk}",
                    )
                for e in individual.select_for_update().order_by("pk"):
                    e.assigned.remove(teacher)
                    e.needs_assignment = not e.assigned.filter(is_active=True).exists()
                    e.revision += 1
                    e.save(update_fields=["needs_assignment", "revision"])
                    audit(r, "Student assignment removed", e, teacher.username)
                audit(
                    r,
                    "Faculty removed",
                    d=teacher.username + " • " + form.cleaned_data["reason"],
                )
                messages.success(
                    r,
                    f"{teacher.username} removed. Review courses and students awaiting reassignment.",
                )
                return redirect("/faculty/")
            form.add_error("current", "Incorrect administrator password.")
        audit(r, "Removal rejected", d=teacher.username)
    return render(
        r,
        "remove.html",
        {
            "form": form,
            "teacher": teacher,
            "courses": courses,
            "total": individual.count(),
        },
    )
