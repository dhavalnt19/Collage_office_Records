"""Exact, explainable name or phone matches. Never equate two blank phones."""

import json
import re
from collections import defaultdict

from django.utils.crypto import salted_hmac

from .models import Entry, IdentityDecision, Student


def name_key(value):
    return " ".join(value.casefold().split())


def phone_key(value):
    digits = re.sub(r"[^0-9]", "", value)
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 14 and digits.startswith("0091"):
        return digits[4:]
    return digits


def fingerprint(data):
    return salted_hmac(
        "duplicate-review",
        json.dumps(data, default=str, sort_keys=True),
        algorithm="sha256",
    ).hexdigest()


def identity(s):
    return [s.pk, s.name, s.phone, s.revision]


def signature(a, b):
    return fingerprint(sorted([identity(a), identity(b)]))


def strength(a, b):
    name = name_key(a.name) == name_key(b.name)
    phone = bool(phone_key(a.phone)) and phone_key(a.phone) == phone_key(b.phone)
    if name and phone:
        return "Name and phone"
    if name:
        return "Name only"
    if phone:
        return "Phone only"
    return ""


class Directory:
    def __init__(self):
        self.people = {}
        self.names = defaultdict(set)
        self.phones = defaultdict(set)
        for s in Student.objects.filter(merged_identity__isnull=True).order_by("pk"):
            self.people[s.pk] = s
            self.names[name_key(s.name)].add(s.pk)
            if phone_key(s.phone):
                self.phones[phone_key(s.phone)].add(s.pk)

    def find(self, name, phone):
        return self.names.get(name_key(name), set()) | self.phones.get(
            phone_key(phone), set()
        )


class Index(Directory):
    def __init__(self):
        super().__init__()
        self.entries = defaultdict(dict)
        self.courses = defaultdict(set)
        self.same = defaultdict(set)
        self.ignored = defaultdict(set)
        self.verified = set()
        for a, b, stamp in IdentityDecision.objects.values_list(
            "first_id", "second_id", "signature"
        ):
            if (
                a in self.people
                and b in self.people
                and signature(self.people[a], self.people[b]) == stamp
            ):
                self.ignored[a].add(b)
                self.ignored[b].add(a)
                self.verified.update((a, b))
        for pk, s, o, c in Entry.objects.filter(removed=None).values_list(
            "pk", "student_id", "offering_id", "offering__course"
        ):
            if s in self.people:
                self.entries[s][o] = pk
                self.courses[s].add(name_key(c))
                self.same[o].add(s)
        self.possible = set()
        self.dupes = set()
        self.multiple = set()
        self.repeat = set()
        for sid, offers in self.entries.items():
            if len(self.courses[sid]) > 1:
                self.multiple.add(sid)
            if len(offers) > len(self.courses[sid]):
                self.repeat.add(sid)
            matches = self.matches(sid)
            if matches:
                self.possible.add(sid)
                for oid, eid in offers.items():
                    if not matches.isdisjoint(self.same[oid]):
                        self.dupes.add(eid)

    def matches(self, sid):
        person = self.people[sid]
        return {
            i
            for i in self.find(person.name, person.phone)
            if i != sid and i not in self.ignored[sid] and i in self.entries
        }

    def apply(self, qs, mode):
        if mode == "applications":
            return qs.filter(pk__in=self.dupes)
        if mode == "unique":
            from django.db.models import Min

            return qs.filter(
                pk__in=qs.order_by()
                .values("student_id")
                .annotate(one=Min("pk"))
                .values("one")
            )
        choices = {
            "possible": self.possible,
            "multiple": self.multiple,
            "verified": self.verified,
            "repeat": self.repeat,
        }
        return qs.filter(student_id__in=choices[mode]) if mode in choices else qs


def register_index(request):
    if not hasattr(request, "duplicate_index"):
        request.duplicate_index = Index()
    return request.duplicate_index
