from getpass import getpass

from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from records.models import Event


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("--faculty", action="store_true")

    def handle(self, faculty, **options):
        if not faculty and User.objects.filter(is_superuser=True).exists():
            print("Administrator already configured.")
            return
        print("Create faculty login" if faculty else "Create the first administrator")
        name = input("Username: ").strip()
        u = User(username=name, is_staff=not faculty, is_superuser=not faculty)
        u.set_unusable_password()
        try:
            u.full_clean()
        except ValidationError as exc:
            raise CommandError(str(exc))
        while True:
            pw = getpass("Password: ")
            if pw != getpass("Repeat password: "):
                print("Passwords differ.")
                continue
            try:
                validate_password(pw, u)
            except ValidationError as exc:
                print(exc.messages)
                continue
            u.set_password(pw)
            with transaction.atomic():
                u.save()
                Event.objects.create(
                    action="Console account created", detail=u.username
                )
            break
