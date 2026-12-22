"""Non-destructive preview for both import formats."""

from collections import Counter, defaultdict
from datetime import date

from .matching import Directory, name_key, phone_key
from .models import Entry, Student, localdate
from .views import available, cutoff, extras, policy


def review_rows(rows, offer=None, india_ids=None, invalid=None):
    years = policy().years
    india = offer is None
    key = "ref" if india else "code"
    directory = Directory()
    existing = {
        getattr(s, "registration_ref" if india else "code"): s
        for s in Student.objects.select_related("merged_identity")
    }
    present = set(Entry.objects.values_list("student_id", "offering_id"))
    by_name = defaultdict(set)
    by_phone = defaultdict(set)
    variants = defaultdict(set)
    for row in rows:
        ref = row[key]
        by_name[name_key(row["name"])].add(ref)
        if phone_key(row["phone"]):
            by_phone[phone_key(row["phone"])].add(ref)
        variants[ref].add(
            str({k: v for k, v in row.items() if k not in ("line", "_line")})
        )
    seen = set()
    report = list(invalid or [])
    good = []
    for n, row in enumerate(rows, 2):
        ref = row[key]
        s = existing.get(ref)
        name = name_key(row["name"])
        phone = phone_key(row["phone"])
        matches = directory.find(row["name"], row["phone"])
        other = (by_name[name] | by_phone[phone]) - {ref}
        label, reason = "Ready", ""
        if len(variants[ref]) > 1:
            label, reason = (
                "Invalid",
                "Conflicting rows for this ID. Review all copies.",
            )
        elif ref in seen:
            label, reason = "Duplicate", "Repeated ID in this file"
        elif s and hasattr(s, "merged_identity"):
            label, reason = "Review", "Merged ID. Use the retained profile."
        elif s and (
            name_key(s.name) != name
            or ((india or row["phone"]) and phone_key(s.phone) != phone)
            or (
                not india
                and any(v and s.extra.get(k) != v for k, v in extras(row).items())
            )
        ):
            label, reason = "Invalid", "Existing ID has different details"
        elif s and not india and (s.pk, offer.pk) in present:
            label, reason = (
                "Duplicate",
                "duplicate application. Check Register or Recycle Bin.",
            )
        elif not india and not available(
            offer,
            date.fromisoformat(row["application date"])
            if row.get("application date")
            else localdate(),
        ):
            label, reason = "Invalid", "Outside admission dates"
        elif not india and row.get("amount") and row["amount"] != str(offer.fee):
            label, reason = "Invalid", "Payment does not match course fee"
        elif (
            not india
            and row.get("outcome") == "Completed"
            and int(row["marks"]) < offer.pass_mark
        ):
            label, reason = "Invalid", "Completion requires a passing mark"
        elif (
            not india
            and row.get("exit date")
            and date.fromisoformat(row["exit date"]) <= cutoff(12 * years)
        ):
            label, reason = "Invalid", "Outside retention period"
        elif not s and (matches or other):
            codes = [directory.people[x].code for x in sorted(matches)[:5]] + sorted(
                other
            )[:5]
            label, reason = "Review", "Possible profile match — " + ", ".join(codes)
        seen.add(ref)
        obj = [row.get("line", row.get("_line", n)), ref, row["name"], row["phone"]]
        if india:
            keep = []
            for idx in row["choices"]:
                if (
                    label == "Ready"
                    and s
                    and india_ids
                    and (s.pk, india_ids[idx]) in present
                ):
                    report.append(
                        obj + ["Duplicate", f"Choice {idx + 1} already recorded"]
                    )
                else:
                    report.append(obj + [label, f"Choice {idx + 1} · {reason}"])
                    if label == "Ready":
                        keep.append(idx)
            if keep:
                good.append(dict(row, choices=keep))
        else:
            report.append(obj + [label, reason])
            if label == "Ready":
                good.append(row)
    counts = Counter(x[4] for x in report)
    return {
        "report": report,
        "ready": counts["Ready"],
        "duplicates": counts["Duplicate"],
        "invalid": counts["Invalid"],
        "possible": counts["Review"],
        "total": len(report),
        "issues": [f"Row {x[0]} · {x[5]}" for x in report if x[4] != "Ready"],
    }, good
