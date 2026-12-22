from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from records.models import Entry, Event, Student, localdate


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--confirm-count", type=int)

    @transaction.atomic
    def handle(self, confirm_count, **opts):
        due = [
            e
            for e in Entry.objects.select_for_update().exclude(exit_date=None)
            if e.expiry <= localdate()
        ]
        for e in due:
            print("REG", e.pk, e.expiry)
        print("Expired:", len(due))
        if not due or confirm_count != len(due):
            return
        call_command("vault", "now")
        for e in due:
            s = Student.objects.select_for_update().get(pk=e.student_id)
            e.attempt_set.all().delete()
            Event.objects.create(entry=e, action="Retention purge")
            e.delete()
            if not s.entry_set.exists():
                s.delete()
        print("Removed", len(due))
