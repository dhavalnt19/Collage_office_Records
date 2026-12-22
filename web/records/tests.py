import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from .models import (
    Attempt,
    Entry,
    ImportRun,
    Offering,
    Student,
    User,
    Version,
    localdate,
)
from .views import cutoff, parse, policy


class Flow(TestCase):
    def setUp(self):
        self.a = User.objects.create_superuser("admin")
        self.f = User.objects.create_user("teacher")
        self.client.force_login(self.a)
        self.o = Offering.objects.create(
            course="Python", batch="A", start="2026-01-01", end="2026-06-30", fee=500
        )
        self.d = {
            "code": "S1",
            "name": "Jay",
            "phone": "",
            "applied": localdate(),
            "offering": self.o.pk,
        }
        self.client.post("/apply/", self.d)
        self.e = Entry.objects.get()
        self.url = f"/record/{self.e.pk}/"

    def act(self, a, **kw):
        self.client.post(self.url, dict(action=a, revision=self.e.revision, **kw))
        self.e.refresh_from_db()

    def test_flow(self):
        self.act("Active")
        self.client.post(self.url, {"action": "Exam", "revision": 0, "marks": 99})
        self.assertFalse(Attempt.objects.exists())
        self.act("Pay", method="UPI")
        self.act("Pay", method="Cash")
        self.assertEqual(self.e.method, "UPI")
        self.act("Exam", marks=22)
        self.act("Completed", exit=localdate())
        self.assertEqual(self.e.status, "Active")
        self.act("Exam", marks=88)
        self.act("Completed", exit=localdate())
        self.assertContains(self.client.get(self.url), "Certificate of completion")
        self.assertEqual(self.e.expiry.year, localdate().year + 3)
        for p in ["/", "/courses/", "/export/", "/log/", "/import/", "/apply/"]:
            self.assertEqual(self.client.get(p).status_code, 200)

    def test_roles(self):
        self.act("Active")
        self.client.force_login(self.f)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.o.faculty.add(self.f)
        self.act("Exam", marks=80)
        self.act("Completed", exit=localdate())
        self.assertEqual(self.e.status, "Active")
        self.assertEqual(Attempt.objects.count(), 1)
        self.assertEqual(self.client.get("/export/").status_code, 403)

    def test_import(self):
        for i in range(2):
            f = SimpleUploadedFile("data.csv", b"code,name,phone\nS2,Ria,123\n")
            self.assertContains(
                self.client.post("/import/", {"file": f, "offering": self.o.pk}), "Ria"
            )
            self.client.post(
                "/import/", {"confirm": self.client.session["pending"]["token"]}
            )
        self.assertEqual(Entry.objects.count(), 2)

    def test_multiple(self):
        self.o.pk = None
        self.o.fee = 0
        self.o.course = "Excel"
        self.o.save()
        self.client.post(
            f"/apply/?student={self.e.student_id}", {"offering": self.o.pk}
        )
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(Entry.objects.last().payment, "Free")
        self.act("Active")
        self.act("Left", exit=localdate())
        self.assertEqual(self.e.status, "Left")

    def test_files(self):
        from docx import Document
        from openpyxl import Workbook

        rows = [["code", "name", "phone"], ["X1", "Asha", "01234"]]
        doc = Document()
        table = doc.add_table(rows=2, cols=3)
        book = Workbook()
        for i, row in enumerate(rows):
            book.active.append(row)
            for j, v in enumerate(row):
                table.cell(i, j).text = v
        for file, ext in [(doc, "docx"), (book, "xlsx")]:
            buf = io.BytesIO()
            file.save(buf)
            self.assertEqual(
                parse(SimpleUploadedFile("data." + ext, buf.getvalue()))[0]["phone"],
                "01234",
            )

    def change(self, op, **kw):
        e = self.e
        student = Student.objects.get(pk=e.student_id)
        self.client.post(
            f"/manage/{e.pk}/",
            dict(
                op=op,
                reason="Correction",
                rev=e.revision,
                student_rev=student.revision,
                **kw,
            ),
        )
        e.refresh_from_db()

    def test_recovery(self):
        self.change("profile", name="Jaya", phone="99")
        v = Version.objects.first()
        self.assertEqual(self.e.student.name, "Jaya")
        self.change("restore", part="profile", version=v.pk)
        self.assertEqual(self.e.student.name, "Jay")
        self.change("archive")
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.change("recover")
        self.assertEqual(self.client.get(self.url).status_code, 200)
        for url in ["/settings/", "/recovery/", "/imports/", f"/manage/{self.e.pk}/"]:
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_restore_scores(self):
        self.act("Active")
        self.act("Exam", marks=44)
        self.act("Exam", marks=77)
        v = Version.objects.last()
        self.change("restore", version=v.pk, part="enrollment")
        self.assertEqual(self.e.attempt_set.get().marks, 44)

    def test_individual_override(self):
        second = User.objects.create_user("teacher2")
        self.o.faculty.add(self.f)
        self.change("assign", teachers=[second.pk])
        self.client.force_login(self.f)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.client.force_login(second)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.assertEqual(self.client.get("/settings/").status_code, 403)

    def test_mapping_and_undo(self):
        f = SimpleUploadedFile("a.csv", b"Roll,Applicant Name,Mobile\nX11,Rahul,123\n")
        self.client.post(
            "/import/",
            {"file": f, "offering": self.o.pk, "col_code": "Roll", "layout": "roll"},
        )
        self.client.post("/import/", {"confirm": "stale"})
        self.assertFalse(ImportRun.objects.exists())
        self.client.post(
            "/import/", {"confirm": self.client.session["pending"]["token"]}
        )
        run = ImportRun.objects.get()
        self.client.post("/imports/", {"run": run.pk, "reason": "Wrong semester"})
        self.assertIsNotNone(run.entry_set.get().removed)

    def test_late(self):
        self.change("archive")
        from datetime import timedelta

        self.e.removed = cutoff(24) - timedelta(days=1)
        self.e.save()
        self.change("recover")
        self.assertIsNotNone(self.e.removed)

    def test_custom(self):
        cfg = policy()
        cfg.fields = "*Department"
        cfg.save()
        self.client.post("/apply/", dict(self.d, code=""))
        self.assertEqual(Entry.objects.count(), 1)
        self.client.post(
            "/apply/", dict(self.d, code="", field_Department="CS", distinct="1")
        )
        self.assertEqual(Student.objects.last().extra, {"Department": "CS"})

    def test_finance(self):
        self.act("Active")
        self.act("Pay", method="Cash")
        self.change("reverse")
        self.assertEqual(self.e.payment, "Unpaid")
        self.assertEqual(self.e.receipt, 2)

    def test_admission_window(self):
        from datetime import timedelta

        self.o.closes = localdate() - timedelta(days=1)
        self.o.save()
        self.client.post("/apply/", dict(self.d, code="NEW"))
        self.assertEqual(Entry.objects.count(), 1)

    def test_unauthenticated(self):
        self.client.logout()
        for url in ["/", "/log/", "/settings/", "/recovery/", "/import/", self.url]:
            self.assertEqual(self.client.get(url).status_code, 302)

    def test_stale_profile(self):
        self.change("profile", name="Rina", phone="")
        self.client.post(
            f"/manage/{self.e.pk}/",
            {
                "op": "profile",
                "reason": "stale",
                "rev": 0,
                "student_rev": 0,
                "name": "X",
            },
        )
        self.assertEqual(Student.objects.get().name, "Rina")

    def test_closed_results(self):
        self.act("Active")
        self.act("Exam", marks=101)
        self.assertFalse(Attempt.objects.exists())
        self.act("Exam", marks=50)
        self.act("Completed", exit=localdate())
        self.act("Exam", marks=70)
        self.assertEqual(Attempt.objects.count(), 1)
        self.change("reissue")
        self.assertEqual(self.e.certificate, 2)

    def test_closed_dates(self):
        from datetime import date

        self.e.exit_date = date(2024, 2, 29)
        self.assertEqual(self.e.expiry, date(2027, 2, 28))

    def test_settings(self):
        self.client.post(
            "/settings/",
            {
                "college": "Test College",
                "certificate_title": "Award",
                "signer": "Head",
                "fields": "*Group",
                "years": 3,
                "recovery_months": 24,
                "backup_months": 3,
                "backup_hour": 20,
            },
        )
        self.assertEqual(policy().college, "Test College")
        self.assertContains(self.client.get("/apply/"), "Group")

    def test_rejected_inputs(self):
        for name in ["fake.pdf", "picture.png", "data.zip", "bad.csv"]:
            self.client.post(
                "/import/",
                {"file": SimpleUploadedFile(name, b"wrong"), "offering": self.o.pk},
            )
            self.assertNotIn("pending", self.client.session)

    def test_status_denominator(self):
        self.act("Active")
        self.client.post("/apply/", dict(self.d, code="SECOND", distinct="1"))
        other = Entry.objects.last()
        other.enrolled = localdate()
        other.status = "Completed"
        other.save()
        self.assertEqual(
            self.client.get("/?status=Completed").context["groups"][0]["pct"], 50
        )

    def test_history(self):
        data = b"code,name,enrolled,marks,exam date,payment,amount,paid on,outcome,exit date\nH1,Sam,DAY,89,DAY,UPI,500,DAY,Completed,DAY".replace(
            b"DAY", str(localdate()).encode()
        )
        for amount in (b"25", b"500"):
            f = SimpleUploadedFile(
                "history.csv", data.replace(b",500,", b"," + amount + b",")
            )
            self.client.post(
                "/import/", {"history": "on", "file": f, "offering": self.o.pk}
            )
            if amount == b"25":
                self.assertNotIn("pending", self.client.session)
        self.client.post(
            "/import/", {"confirm": self.client.session["pending"]["token"]}
        )
        self.assertEqual(Entry.objects.last().status, "Completed")
        self.assertEqual(Entry.objects.last().payment, "Paid")

    def test_failure_rollback(self):
        f = SimpleUploadedFile(
            "a.csv",
            f"code,name,phone\nNEW,Jai,555\n{self.e.student.code},Jay,\n".encode(),
        )
        self.client.post("/import/", {"file": f, "offering": self.o.pk})
        self.client.post(
            "/import/", {"confirm": self.client.session["pending"]["token"]}
        )
        self.assertFalse(Student.objects.filter(code="NEW").exists())


class CourseWorkflow(TestCase):
    def test_optional_login_fields(self):
        response = self.client.get("/courses/new/")
        self.assertNotIn("required", str(response.context["new"]["password1"]))
        self.assertNotIn("required", str(response.context["new"]["username"]))

    def setUp(self):
        self.admin = User.objects.create_superuser("admin")
        self.teacher = User.objects.create_user("existing")
        self.client.force_login(self.admin)
        self.d = {
            "course": "Python",
            "batch": "A",
            "fee": 0,
            "pass_mark": 40,
            "start": "2027-01-01",
            "end": "2027-06-30",
            "stamp": 0,
            "faculty": [self.teacher.pk],
        }
        self.new = {
            "new-username": "newteacher",
            "new-password1": "TestOnly!4276_xyz",
            "new-password2": "TestOnly!4276_xyz",
        }

    def test_create(self):
        from .models import Event

        res = self.client.post("/courses/new/", self.d | self.new, follow=True)
        self.assertContains(res, "newteacher")
        self.assertEqual(Offering.objects.get().faculty.count(), 2)
        self.assertFalse(
            Event.objects.filter(detail__contains=self.new["new-password1"]).exists()
        )
        self.assertContains(self.client.get("/"), "Python")
        self.client.force_login(User.objects.get(username="newteacher"))
        self.assertContains(self.client.get("/"), "Python")
        self.assertEqual(self.client.get("/courses/new/").status_code, 403)

    def test_password(self):
        self.assertContains(
            self.client.post(
                "/courses/new/", self.d | self.new | {"new-password2": "no"}
            ),
            "Nothing was saved",
        )
        self.assertFalse(Offering.objects.exists())
        self.assertFalse(User.objects.filter(username="newteacher").exists())

    def test_duplicate(self):
        self.client.post("/courses/new/", self.d)
        self.assertContains(
            self.client.post("/courses/new/", self.d | self.new), "already exist"
        )
        self.assertFalse(User.objects.filter(username="newteacher").exists())

    def test_existing(self):
        self.client.post("/courses/new/", self.d)
        o = Offering.objects.get()
        url = f"/courses/{o.pk}/"
        self.assertContains(self.client.get(url), "Save changes")
        self.assertContains(
            self.client.post(url, self.d | {"stamp": 1} | self.new, follow=True),
            "newteacher",
        )
        self.assertContains(
            self.client.post(url, self.d | {"stamp": 1}), "Reload before saving"
        )
        self.assertEqual(o.faculty.count(), 2)

    def test_probes(self):
        self.client.logout()
        for url in ["/live/", "/health/"]:
            self.assertEqual(self.client.get(url).content, b"OK")


class RC3(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("principal")
        self.client.force_login(self.admin)
        self.o = Offering.objects.create(
            course="Data", batch="B", start="2026-01-01", end="2026-06-30", fee=0
        )

    def test_auto(self):
        page = self.client.get("/apply/")
        self.assertNotContains(page, 'name="code"')
        self.assertNotContains(page, 'name="applied"')
        self.client.post(
            "/apply/",
            {
                "name": "Demo",
                "offering": self.o.pk,
                "code": "MANUAL",
                "applied": "2000-01-01",
                "action": "enroll",
            },
        )
        e = Entry.objects.get()
        self.assertEqual(e.applied, localdate())
        self.assertEqual(e.enrolled, localdate())
        self.assertTrue(e.student.code.startswith("STU-"))

    def test_closed(self):
        from datetime import timedelta

        self.o.opens = localdate() + timedelta(days=1)
        self.o.save()
        self.assertContains(
            self.client.post("/apply/", {"name": "Test", "offering": self.o.pk}),
            "Admissions open on",
        )
        self.assertFalse(Student.objects.exists())

    def test_audit_protection(self):
        from django.db import DatabaseError, connection, transaction

        from .models import Event

        for query in [
            "UPDATE records_event SET detail='abc'",
            "DELETE FROM records_event",
        ] + (["TRUNCATE records_event"] if connection.vendor == "postgresql" else []):
            with (
                self.assertRaises(DatabaseError),
                transaction.atomic(),
                connection.cursor() as c,
            ):
                c.execute(query)
        self.assertTrue(Event.objects.exists())

    def test_retention_preserves_audit(self):
        from .models import Event

        self.client.post("/apply/", {"name": "Demo", "offering": self.o.pk})
        e = Entry.objects.get()
        pk = e.pk
        e.delete()
        self.assertTrue(Event.objects.filter(entry_id=pk).exists())

    def test_reset(self):
        from django.test import Client

        from .models import Event

        self.admin.set_password("Old!Admin_456")
        self.admin.save()
        self.client.force_login(self.admin)
        u = User.objects.create_user("prof", password="Old-Teacher!98")
        c = Client()
        c.force_login(u)
        url = f"/faculty/{u.pk}/reset/"
        self.assertEqual(c.get(url).status_code, 403)
        self.assertEqual(
            self.client.get(f"/faculty/{self.admin.pk}/reset/").status_code, 404
        )
        d = {
            "current": "bad",
            "new_password1": "New-Teacher!92",
            "new_password2": "New-Teacher!92",
            "reason": "Forgotten",
        }
        self.assertContains(
            self.client.post(url, d), "Incorrect administrator password"
        )
        self.assertEqual(
            self.client.post(url, d | {"current": "Old!Admin_456"}).status_code, 302
        )
        self.assertEqual(c.get("/").status_code, 302)
        u.refresh_from_db()
        self.assertTrue(u.check_password("New-Teacher!92"))
        self.assertTrue(Event.objects.filter(action="Faculty password reset").exists())
        self.assertFalse(Event.objects.filter(detail__contains="Teacher!").exists())

    def test_india(self):
        import csv

        from .india import HEADERS

        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(HEADERS)
        w.writerow(
            [
                "ABC",
                "2026-01-01T21:05:00.000Z",
                "Test",
                "Person",
                "test@example.org",
                "0000000001",
                "Data; Python",
                "Student",
                "College",
                "BA",
                "Arts",
                "Beginner",
                "a.pdf",
                "No",
            ]
        )
        o = Offering.objects.create(
            course="Python", batch="B", start="2026-01-01", end="2026-06-30", fee=0
        )
        for _ in range(2):
            self.client.post(
                "/import/",
                {
                    "india": "",
                    "file": SimpleUploadedFile("test.csv", s.getvalue().encode()),
                },
            )
            self.client.post(
                "/import/",
                {
                    "india_confirm": self.client.session["india_preview"]["token"],
                    "batch0": self.o.pk,
                    "batch1": o.pk,
                },
            )
        self.assertEqual(Student.objects.count(), 1)
        self.assertEqual(Entry.objects.count(), 2)
        self.assertEqual(str(Entry.objects.first().applied), "2026-01-02")
        self.assertEqual(len(Entry.objects.first().source_fields), 14)

    def test_remove_restore(self):
        from django.test import Client

        from .models import Event

        self.admin.set_password("Test!Admin912")
        self.admin.save()
        self.client.force_login(self.admin)
        u = User.objects.create_user("oldteacher")
        other = User.objects.create_user("second")
        self.o.faculty.add(u, other)
        self.client.post(
            "/apply/", {"name": "Student", "offering": self.o.pk, "action": "enroll"}
        )
        e = Entry.objects.get()
        e.assigned.add(u)
        old = Event.objects.create(actor=u, entry=e, action="Exam")
        c = Client()
        c.force_login(u)
        url = f"/faculty/{u.pk}/remove/"
        self.assertEqual(c.get(url).status_code, 403)
        self.assertEqual(
            self.client.get(f"/faculty/{self.admin.pk}/remove/").status_code, 404
        )
        self.assertContains(self.client.get(url), "Confirm removal")
        d = {"reason": "Left", "current": "Test!Admin912", "confirm": "on"}
        self.assertContains(
            self.client.post(url, d | {"current": "bad"}),
            "Incorrect administrator password",
        )
        self.assertContains(
            self.client.post(url, d, follow=True), "awaiting reassignment"
        )
        self.assertEqual(c.get("/").status_code, 302)
        self.assertFalse(self.o.faculty.filter(pk=u.pk).exists())
        self.assertFalse(e.assigned.exists())
        self.assertTrue(Event.objects.filter(pk=old.pk).exists())
        c.force_login(other)
        self.assertEqual(c.get(f"/record/{e.pk}/").status_code, 404)
        self.client.post(
            f"/faculty/{u.pk}/restore/",
            {
                "reason": "Returning",
                "current": "Test!Admin912",
                "new_password1": "Back123!xyZ",
                "new_password2": "Back123!xyZ",
            },
        )
        u.refresh_from_db()
        self.assertTrue(u.is_active)
        self.assertTrue(u.check_password("Back123!xyZ"))
        self.assertFalse(self.o.faculty.filter(pk=u.pk).exists())
