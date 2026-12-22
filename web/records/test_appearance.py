from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from PIL import Image

from .models import Event, OfficeControl, Policy, User


class AppearanceTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser("chief"))
        Policy.objects.create(pk=1, college="Official College")
        self.staff = Client()
        self.staff.force_login(User.objects.create_user("facultyuser"))

    def photo(self, color):
        buf = BytesIO()
        Image.new("RGB", (220, 200), color).save(buf, "JPEG")
        return SimpleUploadedFile("sample.jpg", buf.getvalue())

    def test_admin_only(self):
        self.assertContains(self.client.get("/settings/"), "/appearance/")
        self.assertEqual(self.staff.get("/appearance/").status_code, 403)
        self.assertEqual(
            self.staff.post("/appearance/", {"portal_name": "No"}).status_code, 403
        )
        self.assertEqual(Client().get("/appearance/").status_code, 302)

    def test_rename(self):
        self.assertRedirects(
            self.client.post(
                "/appearance/",
                {"portal_name": "My & Our Campus", "logo": self.photo("blue")},
            ),
            "/appearance/",
        )
        for response in (
            self.staff.get("/"),
            Client().get("/login/"),
            self.client.get("/system/"),
        ):
            self.assertContains(response, "My &amp; Our Campus", count=2)
            self.assertContains(response, "data:image/png;base64,")
        self.assertEqual(Policy.objects.get().college, "Official College")
        self.assertTrue(
            Event.objects.filter(action="Portal appearance changed").exists()
        )

    def test_change_and_clear(self):
        self.client.post(
            "/appearance/", {"portal_name": "ABC", "logo": self.photo("blue")}
        )
        old = OfficeControl.objects.get().logo
        self.client.post("/appearance/", {"portal_name": "New"})
        self.assertEqual(OfficeControl.objects.get().logo, old)
        self.client.post(
            "/appearance/", {"portal_name": "New", "logo": self.photo("red")}
        )
        self.assertNotEqual(OfficeControl.objects.get().logo, old)
        self.client.post("/appearance/", {"portal_name": "", "remove_logo": "yes"})
        self.assertContains(Client().get("/login/"), "Official College")
        self.assertFalse(OfficeControl.objects.get().logo)

    def test_invalid_keeps_both(self):
        self.client.post(
            "/appearance/", {"portal_name": "ABC", "logo": self.photo("blue")}
        )
        original = OfficeControl.objects.get()
        for data in (
            {"portal_name": "n" * 121},
            {"portal_name": "Oops", "logo": SimpleUploadedFile("bad.png", b"invalid")},
            {"portal_name": "Oops", "logo": self.photo("red"), "remove_logo": "yes"},
        ):
            self.assertContains(
                self.client.post("/appearance/", data), "Nothing was saved"
            )
            current = OfficeControl.objects.get()
            self.assertEqual(
                (current.portal_name, current.logo), ("ABC", original.logo)
            )
