from datetime import timedelta
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from .models import Entry, Event, Maintenance, Offering, Student, User, localdate


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class Desk(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("boss", password="Test-password-50")
        self.user = User.objects.create_user("staff", password="sample")
        self.client.force_login(self.admin)
        self.o = Offering.objects.create(
            course="Demo", batch="AA", start=localdate(), end=localdate(), fee=50
        )
        self.e = Entry.objects.create(
            student=Student.objects.create(name="Demo", phone="55566", code="EX"),
            offering=self.o,
            fee=50,
            threshold=40,
        )

    def test_roles(self):
        self.assertContains(self.client.get("/guide/?q=remove"), "Remove faculty")
        self.assertContains(self.client.get("/calendar/"), "Demo")
        self.assertEqual(self.client.get("/?q=5566").context["people"], 1)
        self.client.force_login(self.user)
        self.assertNotContains(self.client.get("/guide/"), "Remove faculty")
        self.assertEqual(self.client.get("/guide/system/").status_code, 404)
        self.assertEqual(self.client.get("/system/").status_code, 403)
        self.assertEqual(self.client.post("/batch/").status_code, 403)
        self.assertNotContains(self.client.get("/calendar/"), "Demo")
        self.assertEqual(self.client.get("/?q=5566").context["people"], 0)

    def test_controls(self):
        self.client.post("/system/", {"op": "pause"})
        self.assertEqual(self.client.post("/apply/", {}).status_code, 503)
        self.assertEqual(self.client.get("/health/").status_code, 200)
        self.client.post("/system/", {"op": "resume"})
        buf = BytesIO()
        Image.new("RGB", (30, 30)).save(buf, "PNG")
        self.client.post(
            "/system/",
            {"op": "logo", "logo": SimpleUploadedFile("sample.png", buf.getvalue())},
        )
        self.assertContains(self.client.get("/"), "data:image/png")

    def test_logout(self):
        second = Client()
        second.force_login(self.user)
        sessions = self.client.get("/system/").context["sessions"]
        token = next(x[2] for x in sessions if x[0] == self.user)
        self.client.post("/system/", {"op": "end", "token": token})
        self.assertEqual(second.get("/").status_code, 302)

    def test_password(self):
        self.client.post(
            "/password/",
            {
                "old_password": "Test-password-50",
                "new_password1": "New-demo-change-2026",
                "new_password2": "New-demo-change-2026",
            },
        )
        self.assertTrue(Event.objects.filter(action="Changed own password").exists())
        self.assertEqual(self.client.get("/").status_code, 200)

    def review(self, mode):
        res = self.client.post("/batch/", {"mode": mode, "ids": [self.e.pk]})
        return {
            "review": res.context["review"],
            "current": "Test-password-50",
            "stamp": "batch",
            "confirm": "on",
            "reason": "review",
        }

    def test_batch(self):
        for mode in ["archive", "restore", "archive"]:
            self.client.post("/batch/", self.review(mode))
            self.e.refresh_from_db()
            self.assertEqual(bool(self.e.removed), mode == "archive")
        self.assertEqual(
            self.client.post(
                "/batch/", {"mode": "purge", "ids": [self.e.pk]}
            ).status_code,
            302,
        )
        self.assertTrue(Entry.objects.exists())
        Entry.objects.update(applied=localdate() - timedelta(days=1200))
        Maintenance.objects.create(pk=1, last_backup=timezone.now())
        self.client.post("/batch/", self.review("purge"))
        self.assertFalse(Entry.objects.exists())
        self.assertTrue(Event.objects.filter(action="Bulk purge").exists())

    def test_stale(self):
        data = self.review("archive")
        Entry.objects.update(revision=1)
        self.client.post("/batch/", data)
        self.assertIsNone(Entry.objects.get().removed)

    def test_report(self):
        res = self.client.post(
            "/import/",
            {
                "file": SimpleUploadedFile(
                    "d.csv", b"code,name,phone\nEX,Demo,55566\n"
                ),
                "offering": self.o.pk,
            },
        )
        self.assertContains(res, "duplicate application")
        self.assertNotContains(res, "Confirm import")

    def test_metrics(self):
        self.e.attempt_set.create(marks=89)
        self.e.attempt_set.create(marks=12)
        self.assertEqual(self.client.get("/").context["passrate"], 0)
