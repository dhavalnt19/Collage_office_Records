"""IndiaAI CSV adapter. Keep source details with the application, outside audit messages."""

import csv
import io
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils.timezone import localdate

from .import_review import review_rows
from .matching import name_key, phone_key
from .models import Entry, ImportRun, Offering, Student
from .views import admission_message, audit, create, new_code, policy

HEADERS = [
    "Registration ID",
    "Submitted At",
    "First Name",
    "Last Name",
    "Email",
    "Mobile Number (WhatsApp)",
    "Selected Course(s)",
    "Profile",
    "College / Organization",
    "Qualification / Designation",
    "Course Studying",
    "Prior Knowledge of AI",
    "Eligibility Document (Std 10+)",
    "Google Form Synced",
]


class ImportProblem(ValueError):
    pass


def read_rows(f):
    if not f.name.lower().endswith(".csv") or f.size > 2_000_000:
        raise ImportProblem("Choose an IndiaAI CSV file up to 2 MB.")
    reader = csv.reader(io.StringIO(f.read().decode("utf-8-sig")), strict=True)
    headings = [name.strip() for name in next(reader, [])]
    if len(headings) != len(HEADERS) or set(headings) != set(HEADERS):
        missing = ", ".join(x for x in HEADERS if x not in headings)
        raise ImportProblem(
            "Check the 14 headings in Sample.csv. Missing headings — "
            + (missing or "remove duplicate or additional columns.")
        )
    records = []
    courses = []
    invalid = []
    for line, row in enumerate(reader, 2):
        if not any(row):
            continue
        if line > 1501:
            raise ImportProblem("Use up to 1,500 rows.")
        start = len(courses)
        try:
            if len(row) != len(headings) or len(records) >= 1500:
                raise ImportProblem(
                    f"Row {line} has an unexpected length or exceeds the 1,500 row limit."
                )
            d = dict(zip(headings, [v.strip() for v in row]))
            if any("\0" in x or len(x) > 1500 for x in row):
                raise ImportProblem(f"Row {line} contains invalid text.")
            ref = d["Registration ID"].upper()
            name = " ".join(filter(None, [d["First Name"], d["Last Name"]]))
            phone = d["Mobile Number (WhatsApp)"]
            if (
                not ref
                or len(ref) > 80
                or not name
                or len(name) > 100
                or len(phone) > 20
            ):
                raise ImportProblem(
                    f"Row {line} — check registration ID, name and phone length."
                )

            if d["Email"]:
                try:
                    validate_email(d["Email"])
                except ValidationError:
                    raise ImportProblem(f"Row {line} — check email format.") from None
            try:
                dt = datetime.fromisoformat(d["Submitted At"])
                india = ZoneInfo("Asia/Kolkata")
                day = (
                    dt.astimezone(india) if dt.tzinfo else dt.replace(tzinfo=india)
                ).date()
            except (ValueError, OverflowError):
                raise ImportProblem(
                    f"Row {line} — use an ISO timestamp under Submitted At."
                ) from None
            if day > localdate():
                raise ImportProblem(f"Row {line} has a future application date.")
            choices = []
            for part in d["Selected Course(s)"].split(";"):
                part = part.strip()
                if not part:
                    continue
                if part not in courses:
                    courses.append(part)
                if courses.index(part) not in choices:
                    choices.append(courses.index(part))
            if not choices or len(courses) > 100:
                raise ImportProblem(
                    f"Check selected course names on row {line}. Maximum 100 different course names."
                )
            records.append(
                {
                    "line": line,
                    "ref": ref,
                    "name": name,
                    "phone": phone,
                    "day": day.isoformat(),
                    "choices": choices,
                    "fields": d,
                }
            )
        except ImportProblem as exc:
            del courses[start:]
            invalid.append(
                [
                    line,
                    dict(zip(headings, row)).get("Registration ID", "")[:80],
                    "",
                    "",
                    "Invalid",
                    str(exc),
                ]
            )
    if not records and not invalid:
        raise ImportProblem("No registration rows found.")
    return {
        "token": uuid.uuid4().hex,
        "rows": records,
        "courses": courses,
        "invalid_rows": invalid,
    }


def options(data):
    offers = list(Offering.objects.filter(retired=False).order_by("course", "batch"))
    mappings = []
    for i, title in enumerate(data["courses"]):
        days = [
            datetime.fromisoformat(row["day"]).date()
            for row in data["rows"]
            if i in row["choices"]
        ]
        first, last = min(days), max(days)
        valid = [
            o
            for o in offers
            if not admission_message(o, first) and not admission_message(o, last)
        ]
        matches = [o for o in valid if o.course.casefold() == title.casefold()]
        mappings.append(
            {
                "title": title,
                "valid": valid,
                "selected": matches[0].pk if len(matches) == 1 else None,
                "first": first,
                "last": last,
            }
        )
    data["revisions"] = {str(o.pk): o.revision for o in offers}
    return mappings


@transaction.atomic
def commit(r, data):
    ids = [int(r.POST[f"batch{i}"]) for i in range(len(data["courses"]))]
    if len(ids) != len(set(ids)):
        raise ImportProblem("Choose different batches for different course names.")
    offers = {
        o.pk: o
        for o in Offering.objects.select_for_update().filter(pk__in=ids).order_by("pk")
    }
    for pk in ids:
        if pk not in offers or offers[pk].revision != data["revisions"].get(str(pk)):
            raise ImportProblem("The batch changed. Preview the file again.")
    review, accepted = review_rows(
        data["rows"], india_ids=ids, invalid=data["invalid_rows"]
    )
    if data.get("chosen") != ids or review["report"] != data["report"]:
        raise ImportProblem(
            "Batch selection or matches changed. Review the selection again."
        )
    if (review["possible"] or review["invalid"]) and r.POST.get("valid_only") != "yes":
        raise ImportProblem(
            "Review the flagged rows or choose import valid records only."
        )
    runs = {}
    skipped = review["duplicates"]
    saved = 0
    cfg = policy()
    for row in accepted:
        s = (
            Student.objects.select_for_update()
            .filter(registration_ref=row["ref"])
            .first()
        )
        if s and (
            name_key(s.name) != name_key(row["name"])
            or phone_key(s.phone) != phone_key(row["phone"])
        ):
            raise ImportProblem(
                f"Row {row['line']} conflicts with a saved registration. Check name and phone."
            )
        if (
            not s
            and row["phone"]
            and Student.objects.filter(
                name__iexact=row["name"], phone=row["phone"]
            ).exists()
        ):
            raise ImportProblem(
                f"Row {row['line']} matches a different student by name and phone. Check the existing record before importing."
            )
        for i in row["choices"]:
            o = offers[ids[i]]
            day = datetime.fromisoformat(row["day"]).date()
            if admission_message(o, day):
                raise ImportProblem(
                    f"Row {row['line']} is outside the admission dates for {o}."
                )
            if s and Entry.objects.filter(student=s, offering=o).exists():
                skipped += 1
                continue
            if i not in runs:
                runs[i] = ImportRun.objects.create(
                    actor=r.user, token=uuid.uuid4().hex, offering=o, total=0
                )
            e = create(
                r,
                o,
                {
                    "name": row["name"],
                    "phone": row["phone"],
                    "code": s.code if s else new_code(),
                    "applied": day,
                },
                cfg,
                runs[i],
            )
            if not s:
                s = e.student
                s.registration_ref = row["ref"]
                s.save(update_fields=["registration_ref"])
            e.source_fields = row["fields"]
            e.save(update_fields=["source_fields"])
            runs[i].total += 1
            saved += 1
    for run in runs.values():
        run.save(update_fields=["total"])
    audit(r, "IndiaAI import", d=f"{saved} added, {skipped} already present")
    return saved, skipped


def india_import(r):
    try:
        if "india_confirm" in r.POST:
            data = r.session.pop("india_preview", None)
            if (
                not data
                or "report" not in data
                or data["token"] != r.POST["india_confirm"]
            ):
                raise ImportProblem(
                    "Preview expired or changed. Upload the file again."
                )
            saved, skipped = commit(r, data)
            messages.success(
                r,
                f"{saved} applications saved. {skipped} duplicates skipped. {data['possible'] + data['invalid']} for review.",
            )
            return redirect("/")
        prev = r.session.pop("india_preview", None)
        if "remap" in r.POST:
            if not prev or prev["token"] != r.POST["remap"]:
                raise ImportProblem("Preview expired. Upload again.")
            data = prev
            data["token"] = uuid.uuid4().hex
        else:
            data = read_rows(r.FILES["file"])
        mapping = options(data)
        if "remap" in r.POST:
            for i, m in enumerate(mapping):
                selected = int(r.POST[f"batch{i}"])
                if selected not in [o.pk for o in m["valid"]]:
                    raise ImportProblem("Choose a valid batch.")
                m["selected"] = selected
        chosen = [m["selected"] for m in mapping]
        if all(chosen) and len(set(chosen)) != len(chosen):
            raise ImportProblem("Choose different batches for different courses.")
        data["chosen"] = chosen if all(chosen) else None
        info, _ = review_rows(
            data["rows"], india_ids=data["chosen"], invalid=data["invalid_rows"]
        )
        data.update(info)
        r.session["india_preview"] = data
        audit(r, "IndiaAI preview", d=f"{len(data['rows'])} rows")
        return render(
            r,
            "india.html",
            {
                "data": data,
                "mapping": mapping,
                "total": sum(len(x["choices"]) for x in data["rows"]),
            },
        )
    except ImportProblem as err:
        messages.error(r, str(err) + " No rows saved.")
    except (KeyError, ValueError, csv.Error, IntegrityError, OverflowError):
        messages.error(
            r,
            "Check the UTF-8 CSV, selected batches and existing records. No rows saved.",
        )
    audit(r, "IndiaAI import rejected")
    return redirect("/import/")
