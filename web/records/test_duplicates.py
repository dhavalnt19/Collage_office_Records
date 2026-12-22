from datetime import timedelta
from io import BytesIO
from unittest.mock import Mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from openpyxl import load_workbook

from .management.commands.vault import pending_backup
from .models import (
    Attempt,
    DuplicateReview,
    Entry,
    Event,
    Offering,
    ProfileMerge,
    Student,
    User,
    localdate,
)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DuplicateTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_superuser("test", password="examplepass")
        self.client.force_login(self.user)
        self.a = Student.objects.create(
            code="S1", name="Ravi Patel", phone="+91 91234 56789"
        )
        self.b = Student.objects.create(
            code="S2", name="  rAvi  Patel ", phone="9123456789"
        )
        self.o = Offering.objects.create(
            course="Python", batch="A", start=localdate(), end=localdate(), fee=10
        )
        self.second = Offering.objects.create(
            course="Data", batch="A", start=localdate(), end=localdate(), fee=10
        )
        self.x = self.entry(self.a, self.o)
        self.y = self.entry(self.b, self.o)
        self.auth = {
            "confirm": "yes",
            "reason": "Office review",
            "current": "examplepass",
        }

    def entry(self, s, o):
        return Entry.objects.create(student=s, offering=o, fee=10, threshold=40)

    def start(self, op, ids):
        res = self.client.post(
            "/duplicates/review/", {"operation": op, "ids": ids, "primary": ids[0]}
        )
        self.assertIn(
            "/duplicates/review/",
            res.url,
            str([str(m) for m in res.wsgi_request._messages]),
        )
        return res.url

    def finish(self, url):
        pending_backup(lambda: "verified.enc")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, self.auth)

    def test_list(self):
        self.assertContains(self.client.get("/duplicates/"), "Name and phone")
        self.assertContains(
            self.client.get("/duplicates/?show=applications"), "Remove REG-"
        )
        self.assertContains(
            self.client.get(f"/duplicates/compare/{self.a.pk}/{self.b.pk}/"),
            "Review duplicate removal",
        )
        self.assertContains(
            self.client.get(f"/duplicates/peers/{self.a.pk}/"), "Name and phone"
        )
        for mode in ["applications", "possible", "unique"]:
            self.assertEqual(self.client.get("/?duplicate=" + mode).context["total"], 2)
        self.assertEqual(self.client.get("/?duplicate=multiple").context["total"], 0)
        self.entry(self.a, self.second)
        self.assertEqual(self.client.get("/?duplicate=multiple").context["total"], 2)
        self.assertEqual(self.client.get("/?duplicate=unique").context["total"], 2)
        self.assertEqual(
            self.client.get("/?duplicate=applications").context["total"], 2
        )

    def test_separate_batch(self):
        self.second.course = "Python"
        self.second.batch = "B"
        self.second.save()
        self.entry(self.a, self.second)
        self.assertEqual(self.client.get("/?duplicate=repeat").context["total"], 2)
        self.assertEqual(self.client.get("/?duplicate=multiple").context["total"], 0)

    def test_archive_and_recovery(self):
        url = self.start("archive", [self.y.pk])
        self.assertContains(self.client.get(url), "Checking the backup")
        self.client.post(url, self.auth)
        self.assertFalse(Entry.objects.filter(removed__isnull=False).exists())
        self.finish(url)
        self.y.refresh_from_db()
        self.assertTrue(self.y.removed)
        self.assertTrue(
            Event.objects.filter(action="Duplicate moved to Recycle Bin").exists()
        )
        self.assertContains(self.client.get("/recovery/"), "S2")
        self.client.post(
            f"/manage/{self.y.pk}/",
            {"op": "recover", "reason": "Mistake", "rev": 1, "student_rev": 0},
        )
        self.y.refresh_from_db()
        self.assertIsNone(self.y.removed)
        self.client.post(url, self.auth)
        self.assertFalse(Entry.objects.filter(removed__isnull=False).exists())

    def test_bulk(self):
        x2 = self.entry(self.a, self.second)
        y2 = self.entry(self.b, self.second)
        url = self.start("archive", [self.y.pk, y2.pk])
        self.finish(url)
        self.assertEqual(
            set(Entry.objects.filter(removed=None).values_list("pk", flat=True)),
            {self.x.pk, x2.pk},
        )

    def test_conflicts(self):
        for op, ids in [
            ("archive", [self.x.pk, self.y.pk]),
            ("merge", [self.a.pk, self.b.pk]),
        ]:
            self.client.post(
                "/duplicates/review/", {"operation": op, "ids": ids, "primary": ids[0]}
            )
        self.y.method = "Cash"
        self.y.save()
        self.client.post(
            "/duplicates/review/", {"operation": "archive", "ids": [self.y.pk]}
        )
        self.y.method = ""
        self.y.save()
        Attempt.objects.create(entry=self.y, marks=45, date=localdate())
        self.client.post(
            "/duplicates/review/", {"operation": "archive", "ids": [self.y.pk]}
        )
        self.assertFalse(DuplicateReview.objects.exists())

    def test_expired(self):
        url = self.start("archive", [self.x.pk])
        DuplicateReview.objects.update(at=timezone.now() - timedelta(minutes=11))
        pending_backup(Mock(side_effect=AssertionError()))
        self.client.post(url, self.auth)
        self.assertFalse(Entry.objects.exclude(removed=None).exists())

    def test_backup_failure(self):
        url = self.start("archive", [self.x.pk])
        with self.assertRaises(OSError):
            pending_backup(Mock(side_effect=OSError()))
        self.client.post(url, self.auth)
        self.assertFalse(Entry.objects.exclude(removed=None).exists())
        self.assertEqual(DuplicateReview.objects.get().state, "failed")

    def test_password_and_stale(self):
        url = self.start("archive", [self.y.pk])
        pending_backup(lambda: "ok.enc")
        self.client.post(url, dict(self.auth, current="wrong"))
        self.client.post(url, dict(self.auth, reason="  "))
        self.assertFalse(Entry.objects.exclude(removed=None).exists())
        self.x.revision += 1
        self.x.save()
        self.client.post(url, self.auth)
        self.assertFalse(Entry.objects.exclude(removed=None).exists())

    def test_verified(self):
        ids = [self.a.pk, self.b.pk]
        self.finish(self.start("different", ids))
        self.assertEqual(self.client.get("/?duplicate=verified").context["total"], 2)
        self.assertEqual(self.client.get("/?duplicate=possible").context["total"], 0)
        self.finish(self.start("recheck", ids))
        self.assertEqual(self.client.get("/?duplicate=possible").context["total"], 2)

    def test_merge_undo(self):
        self.y.offering = self.second
        self.y.status = "Completed"
        self.y.method = "Cash"
        self.y.exit_date = localdate()
        self.y.save()
        Attempt.objects.create(entry=self.y, marks=91, date=localdate())
        ids = [self.a.pk, self.b.pk]
        self.finish(self.start("merge", ids))
        self.assertTrue(
            ProfileMerge.objects.filter(source=self.b, primary=self.a).exists()
        )
        self.assertEqual(self.client.get("/").context["people"], 1)
        self.assertEqual(
            self.client.get(f"/apply/?student={self.b.pk}").status_code, 404
        )
        self.finish(self.start("undo", ids))
        self.y.refresh_from_db()
        self.assertEqual(self.y.student, self.b)
        self.assertEqual(self.y.method, "Cash")
        self.assertEqual(self.y.attempt_set.get().marks, 91)
        self.assertEqual(self.y.certificate, 1)
        self.assertFalse(ProfileMerge.objects.exists())

    def test_archive_then_merge(self):
        self.finish(self.start("archive", [self.y.pk]))
        ids = [self.a.pk, self.b.pk]
        self.finish(self.start("merge", ids))
        self.assertTrue(ProfileMerge.objects.exists())
        self.assertEqual(self.client.get(f"/manage/{self.y.pk}/").status_code, 302)
        self.finish(self.start("undo", ids))
        self.assertEqual(self.client.get(f"/manage/{self.y.pk}/").status_code, 200)

    def test_warning(self):
        for name, phone in [("Ravi Patel", ""), ("Different", "00919123456789")]:
            self.assertContains(
                self.client.post(
                    "/apply/", {"name": name, "phone": phone, "offering": self.o.pk}
                ),
                "Check possible matches",
            )
        self.assertEqual(Student.objects.count(), 2)

    def test_roles(self):
        url = self.start("archive", [self.y.pk])
        self.client.force_login(User.objects.create_user("other"))
        for path in [
            "/duplicates/",
            "/duplicates/?download=1",
            url,
            "/duplicates/import.xlsx",
            f"/duplicates/compare/{self.a.pk}/{self.b.pk}/",
        ]:
            self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post("/duplicates/review/").status_code, 403)
        self.assertNotContains(self.client.get("/"), "Possible duplicate students")

    def test_mixed(self):
        file = SimpleUploadedFile(
            "x.csv",
            b"code,name,phone\nS1,Ravi Patel,9123456789\nNEW,Ravi Patel,\nABC,Asha,1234\nB,,000\nABC,Asha,1234",
        )
        res = self.client.post("/import/", {"file": file, "offering": self.o.pk})
        self.assertContains(res, "Import valid records only")
        data = self.client.session["pending"]
        self.assertEqual(
            [data[x] for x in ("ready", "possible", "duplicates", "invalid")],
            [1, 1, 2, 1],
        )
        file = self.client.get("/duplicates/import.xlsx?token=" + data["token"])
        self.assertEqual(
            len(list(load_workbook(BytesIO(file.content)).active.values)), 6
        )
        self.client.post("/import/", {"confirm": data["token"], "valid_only": "yes"})
        self.assertEqual(Student.objects.count(), 3)
        self.assertTrue(Student.objects.filter(code="ABC").exists())

    def test_report(self):
        self.a.name = "=NoFormula"
        self.a.save()
        wb = load_workbook(BytesIO(self.client.get("/duplicates/?download=1").content))
        self.assertEqual(wb.active["B2"].data_type, "s")

    def test_india_rows(self):
        import csv
        import io

        from .india import HEADERS

        stream = io.StringIO()
        writer = csv.writer(stream)
        writer.writerow(HEADERS)
        for i, person in enumerate(["Jaya", "Ravi", ""]):
            writer.writerow(
                [
                    str(i),
                    "2026-01-01T08:00:00Z",
                    person,
                    "Patel" if person else "",
                    "",
                    "9123456789" if i == 1 else "8888888888",
                    "Python",
                    "Student",
                    "Demo",
                    "BA",
                    "Test",
                    "No",
                    "",
                    "",
                ]
            )
        self.client.post(
            "/import/",
            {
                "india": "1",
                "file": SimpleUploadedFile("i.csv", stream.getvalue().encode()),
            },
        )
        data = self.client.session["india_preview"]
        self.assertEqual((data["ready"], data["possible"], data["invalid"]), (1, 1, 1))
        self.client.post("/import/", {"remap": data["token"], "batch0": self.second.pk})
        updated = self.client.session["india_preview"]
        self.assertEqual(updated["chosen"], [self.second.pk])
        self.client.post(
            "/import/",
            {
                "india_confirm": updated["token"],
                "valid_only": "yes",
                "batch0": self.second.pk,
            },
        )
        self.assertEqual(
            Entry.objects.get(offering=self.second).student.name, "Jaya Patel"
        )

    def test_phone_conflict(self):
        self.y.offering = self.second
        self.y.save()
        self.b.phone = "9876543210"
        self.b.save()
        res = self.client.post(
            "/duplicates/review/",
            {"operation": "merge", "ids": [self.a.pk, self.b.pk], "primary": self.b.pk},
            follow=True,
        )
        self.assertContains(res, "Phone numbers differ")
        self.assertFalse(DuplicateReview.objects.exists())

    def test_purge_retained_ids(self):
        self.y.offering = self.second
        self.y.save()
        self.finish(self.start("merge", [self.a.pk, self.b.pk]))
        self.assertTrue(ProfileMerge.objects.exists())
        self.y.delete()
        self.a.cleanup_after_purge()
        self.assertFalse(Student.objects.filter(pk=self.b.pk).exists())
        self.assertTrue(Student.objects.filter(pk=self.a.pk).exists())

    def test_late_changes_dont_replace_new_registrations(self):
        self.y.offering = self.second
        self.y.save()
        ids = [self.a.pk, self.b.pk]
        self.finish(self.start("merge", ids))
        extra = Offering.objects.create(
            course="Extra", batch="A", start=localdate(), end=localdate(), fee=10
        )
        new = self.entry(self.a, extra)
        self.finish(self.start("undo", ids))
        new.refresh_from_db()
        self.assertEqual(new.student_id, self.a.pk)
        self.assertEqual(Entry.objects.get(pk=self.y.pk).student_id, self.b.pk)

    def test_selected_pair_of_three(self):
        third = Student.objects.create(code="S3", name="Ravi Patel")
        original = self.entry(third, self.o)
        url = self.client.post(
            "/duplicates/review/",
            {"ids": [self.y.pk], "pair": [self.b.pk, third.pk], "operation": "archive"},
        ).url
        pending_backup(lambda: "ok.enc")
        self.assertContains(self.client.get(url), f"keep REG-{original.pk}")
        self.client.post(url, self.auth)
        self.assertTrue(Entry.objects.get(pk=self.y.pk).removed)
        self.assertIsNone(Entry.objects.get(pk=original.pk).removed)

    def test_review_is_bound_to_requester(self):
        url = self.start("archive", [self.x.pk])
        pending_backup(lambda: "ok.enc")
        self.client.force_login(
            User.objects.create_superuser("secondadmin", password="examplepass")
        )
        self.assertEqual(self.client.post(url, self.auth).status_code, 404)
        self.assertFalse(Entry.objects.exclude(removed=None).exists())
