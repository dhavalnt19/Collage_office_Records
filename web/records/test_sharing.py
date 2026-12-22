from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import Event, StaffBrowser, User

LAN = "10.10.10.20"
REMOTE = {
    "HTTP_HOST": LAN + ":8443",
    "HTTP_X_FORWARDED_PROTO": "https",
    "HTTP_X_OFFICE_GATEWAY": "staff",
}


@override_settings(
    SHARE_IP=LAN,
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    ALLOWED_HOSTS=["127.0.0.1", LAN],
)
class ShareTest(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin")
        self.teacher = User.objects.create_user("teacher")
        self.local = Client(HTTP_HOST="127.0.0.1:8790")
        self.local.force_login(self.admin)
        self.remote = Client(**REMOTE)

    def issue(self):
        return self.local.post("/sharing/", {"label": "Lab"}).context["code"]

    def test_access(self):
        self.assertEqual(self.remote.get("/").url, "/pair/")
        self.assertEqual(self.remote.get("/login/").url, "/pair/")
        self.assertEqual(self.remote.get("/health/").status_code, 200)
        self.assertEqual(
            self.remote.get("/", HTTP_X_FORWARDED_PROTO="http").status_code, 400
        )
        self.assertEqual(self.remote.get("/", HTTP_HOST="localhost").status_code, 400)
        self.assertEqual(self.local.get("/").status_code, 200)

    def test_one_use(self):
        code = self.issue()
        res = self.remote.post("/pair/", {"code": code.lower()})
        self.assertEqual(res.url, "/login/")
        self.assertTrue(res.cookies["__Host-collage-device"]["secure"])
        self.assertTrue(res.cookies["__Host-collage-device"]["httponly"])
        self.assertEqual(self.remote.get("/login/").status_code, 200)
        self.assertContains(
            Client(**REMOTE).post("/pair/", {"code": code}), "Check the code"
        )
        self.assertFalse(Event.objects.filter(detail__contains=code).exists())
        self.remote.force_login(self.teacher)
        self.assertEqual(self.remote.get("/").status_code, 200)
        self.assertEqual(self.remote.get("/sharing/").status_code, 403)
        self.local.post("/sharing/", {"remove": StaffBrowser.objects.get().pk})
        self.assertEqual(self.remote.get("/").url, "/pair/")

    def test_admin_restriction(self):
        self.remote.post("/pair/", {"code": self.issue()})
        self.remote.force_login(self.admin)
        self.assertEqual(
            self.remote.post("/sharing/", {"label": "new"}).status_code, 403
        )
        self.local.force_login(self.teacher)
        self.assertEqual(self.local.get("/sharing/").status_code, 403)

    def test_timeout(self):
        code = self.issue()
        StaffBrowser.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.assertContains(
            self.remote.post("/pair/", {"code": code}), "Check the code"
        )

    def test_validated_login(self):
        self.teacher.set_password("Test-faculty-user-53")
        self.teacher.save()
        browser = Client(enforce_csrf_checks=True, **REMOTE)
        browser.get("/pair/")
        self.assertTrue(browser.cookies["college_csrf"]["secure"])

        def post(path, params):
            return browser.post(
                path,
                dict(params, csrfmiddlewaretoken=browser.cookies["college_csrf"].value),
                HTTP_ORIGIN="https://" + REMOTE["HTTP_HOST"],
            )

        self.assertEqual(post("/pair/", {"code": self.issue()}).status_code, 302)
        self.assertEqual(
            post(
                "/login/", {"username": "teacher", "password": "Test-faculty-user-53"}
            ).status_code,
            302,
        )
        self.assertTrue(browser.cookies["college_session"]["secure"])
        self.assertEqual(browser.get("/").status_code, 200)
        self.assertEqual(browser.get("/system/").status_code, 403)

    def test_qr(self):
        res = self.local.get("/sharing/")
        self.assertContains(res, "https://10.10.10.20:8443")
        self.assertContains(res, "data:image/png")

    @override_settings(SHARE_IP="")
    def test_off(self):
        self.assertNotContains(self.local.get("/sharing/"), "Create one-time code")
        self.assertEqual(self.remote.get("/").status_code, 400)
        self.assertEqual(self.local.get("/").status_code, 200)

    def test_expired_approval(self):
        self.remote.post("/pair/", {"code": self.issue()})
        StaffBrowser.objects.update(expires=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.remote.get("/login/").url, "/pair/")

    def test_remove_during_maintenance(self):
        from .models import OfficeControl

        self.remote.post("/pair/", {"code": self.issue()})
        OfficeControl.objects.create(pk=1, paused=True)
        self.assertEqual(
            self.local.post("/sharing/", {"label": "New"}).status_code, 503
        )
        response = self.local.post(
            "/sharing/", {"remove": StaffBrowser.objects.get().pk}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.remote.get("/").url, "/pair/")

    def test_rejected_code_logged_without_code(self):
        self.remote.post("/pair/", {"code": "BADCODE12345"})
        event = Event.objects.get(action="Staff browser pairing rejected")
        self.assertNotIn("BADCODE12345", event.detail)
