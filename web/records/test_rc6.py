from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import Entry, Offering, User, localdate
from .monitor import sample


class RC6Tests(TestCase):
    def setUp(self):
        self.u = User.objects.create_superuser("main")
        self.client.force_login(self.u)

    def test_private(self):
        self.assertEqual(self.client.get("/system/readings/").status_code, 200)
        self.client.force_login(User.objects.create_user("staff"))
        self.assertEqual(self.client.get("/system/readings/").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/system/readings/").status_code, 302)

    @patch.dict("os.environ", OFFICE_K3S="1")
    @patch(
        "records.monitor.status",
        side_effect=[
            {"readyReplicas": 3},
            {
                "desiredReplicas": 6,
                "conditions": [{"type": "ScalingActive", "status": "True"}],
            },
        ],
    )
    def test_scale(self, lookup):
        stats = self.client.get("/system/readings/").json()
        self.assertEqual(
            (stats["ready"], stats["target"], stats["scaling"]), (3, 6, "Active")
        )
        self.assertEqual(lookup.call_count, 2)

    @patch.dict("os.environ", OFFICE_K3S="1")
    @patch("records.monitor.status", side_effect=TimeoutError)
    def test_unavailable(self, lookup):
        reading = sample()
        self.assertIn("Unavailable", reading["scaling"])
        self.assertNotIn("ready", reading)

    @patch("records.monitor.shutil.disk_usage")
    def test_disk(self, usage):
        usage.return_value.total = 100
        usage.return_value.used = 80
        self.assertTrue(sample()["warning"])

    def test_correct_row(self):
        o = Offering.objects.create(
            course="Test", batch="A", start=localdate(), end=localdate(), fee=0
        )
        file = SimpleUploadedFile("rows.csv", b"code,name,phone\nA,Demo,111\nB,,222\n")
        res = self.client.post("/import/", {"file": file, "offering": o.pk})
        self.assertContains(res, "Row 3")
        self.assertFalse(Entry.objects.exists())

    def test_missing_course(self):
        self.assertContains(
            self.client.post("/apply/", {"name": "Test"}), "Select a course and batch"
        )
