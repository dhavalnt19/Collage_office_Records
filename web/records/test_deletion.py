from datetime import timedelta

from django.test import Client, TestCase, override_settings
from django.utils import timezone

from .models import (
    Entry,
    Event,
    ImportRun,
    Maintenance,
    Mapping,
    Offering,
    Student,
    User,
    localdate,
)


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class DeleteTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_superuser("admin", password="demoOnly!")
        self.client.force_login(self.a)
        self.o = Offering.objects.create(
            course="Test", batch="A", start=localdate(), end=localdate(), fee=0
        )
        self.s = Student.objects.create(code="S", name="Example")
        self.e = Entry.objects.create(
            student=self.s, offering=self.o, fee=0, threshold=40
        )
        self.url = f"/delete/entry/{self.e.pk}/"
        self.purge = f"/delete/purge/{self.e.pk}/"
        self.runrow = ImportRun.objects.create(
            actor=self.a, offering=self.o, total=1, token="example"
        )
        self.layout = Mapping.objects.create(name="test", columns={"name": "Student"})
        self.exam = self.e.attempt_set.create(marks=70)
        self.examurl = f"/delete/exam/{self.exam.pk}/"
        self.course = f"/delete/course/{self.o.pk}/"
        self.imp = f"/delete/import/{self.runrow.pk}/"
        self.mapurl = f"/delete/layout/{self.layout.pk}/"

    def data(self, url):
        return {
            "stamp": self.client.get(url).context["form"].initial["stamp"],
            "reason": "Office review",
            "current": "demoOnly!",
            "confirm": "on",
        }

    def submit(self, url):
        return self.client.post(url, self.data(url))

    def test_permissions(self):
        teacher = User.objects.create_user("teacher")
        self.o.faculty.add(teacher)
        self.client.force_login(teacher)
        for url in [
            self.url,
            self.purge,
            self.course,
            self.imp,
            self.mapurl,
            self.examurl,
        ]:
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url).status_code, 403)
        for url in ["/", f"/record/{self.e.pk}/"]:
            self.assertNotContains(self.client.get(url), "/delete/")
        self.assertEqual(Client().get(self.url).status_code, 302)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.a)
        self.assertEqual(client.post(self.url).status_code, 403)

    def test_review_guard(self):
        data = self.data(self.url)
        for change in [
            {"current": "wrong"},
            {"confirm": ""},
            {"reason": " "},
            {"stamp": "bad"},
        ]:
            self.client.post(self.url, data | change)
        Entry.objects.update(revision=1)
        self.client.post(self.url, data)
        self.assertIsNone(Entry.objects.get().removed)
        self.assertFalse(Event.objects.filter(detail__contains="demoOnly!").exists())

    def test_archive_and_restore(self):
        self.assertContains(self.client.get("/"), self.url)
        self.assertEqual(self.client.get(self.purge).status_code, 404)
        self.assertRedirects(self.submit(self.url), "/recovery/")
        self.assertContains(self.client.get("/recovery/"), self.purge)
        self.submit(self.purge)
        self.assertTrue(Entry.objects.exists())
        self.client.post(
            f"/manage/{self.e.pk}/",
            {"op": "recover", "rev": 1, "student_rev": 0, "reason": "Restore"},
        )
        self.assertIsNone(Entry.objects.get().removed)

    def test_expiry_and_backup(self):
        Entry.objects.update(status="Left", exit_date=localdate())
        self.submit(self.url)
        self.submit(self.purge)
        self.assertTrue(Entry.objects.exists())
        Entry.objects.update(exit_date=localdate() - timedelta(days=1200))
        self.submit(self.purge)
        self.assertTrue(Entry.objects.exists())
        Maintenance.objects.update_or_create(
            pk=1, defaults={"last_backup": timezone.now()}
        )
        self.submit(self.purge)
        self.assertFalse(Student.objects.exists())
        self.assertFalse(Entry.objects.exists())
        self.assertTrue(
            Event.objects.filter(
                entry_id=self.e.pk,
                action="Registration permanently deleted",
                actor=self.a,
            ).exists()
        )

    def test_shared_profile(self):
        Entry.objects.update(
            status="Completed", exit_date=localdate() - timedelta(days=1200)
        )
        self.assertContains(self.client.get("/?status=Completed"), self.url)
        self.submit(self.url)
        other = Offering.objects.create(
            course="Second", batch="A", start=localdate(), end=localdate(), fee=0
        )
        kept = Entry.objects.create(student=self.s, offering=other, fee=0, threshold=40)
        Maintenance.objects.update_or_create(
            pk=1, defaults={"last_backup": timezone.now()}
        )
        self.submit(self.purge)
        self.assertEqual(Entry.objects.get().pk, kept.pk)
        self.assertTrue(Student.objects.exists())

    def test_course_and_import(self):
        Entry.objects.update(source=self.runrow)
        self.submit(self.course)
        self.submit(self.imp)
        self.assertTrue(Offering.objects.exists())
        self.assertTrue(ImportRun.objects.exists())
        self.submit(self.mapurl)
        self.assertFalse(Mapping.objects.exists())
        self.exam.delete()
        self.e.delete()
        self.submit(self.imp)
        self.submit(self.course)
        self.assertFalse(ImportRun.objects.exists())
        self.assertFalse(Offering.objects.exists())

    def test_attempt(self):
        self.submit(self.examurl)
        self.assertTrue(self.e.attempt_set.exists())
        Entry.objects.update(status="Active")
        self.submit(self.url)
        self.assertIsNone(Entry.objects.get().removed)
        self.submit(self.examurl)
        self.assertFalse(self.e.attempt_set.exists())
        self.assertEqual(self.e.version_set.get().snapshot["scores"][0][0], 70)

    def test_old_application_and_backup_age(self):
        Entry.objects.update(
            status="Declined", applied=localdate() - timedelta(days=1300)
        )
        self.submit(self.url)
        m, _ = Maintenance.objects.update_or_create(
            pk=1, defaults={"last_backup": timezone.now() - timedelta(hours=25)}
        )
        self.submit(self.purge)
        self.assertTrue(Entry.objects.exists())
        m.last_backup = timezone.now()
        m.save()
        self.submit(self.purge)
        self.assertFalse(Entry.objects.exists())

    def test_admin_links_and_closed_results(self):
        self.assertContains(self.client.get("/courses/"), self.course)
        self.assertContains(self.client.get("/imports/"), self.mapurl)
        self.assertContains(self.client.get("/imports/"), self.imp)
        self.assertContains(self.client.get(f"/record/{self.e.pk}/"), self.url)
        Entry.objects.update(status="Completed", exit_date=localdate())
        self.submit(self.examurl)
        self.assertTrue(self.e.attempt_set.exists())
        self.assertEqual(self.client.get("/delete/history/1/").status_code, 404)
