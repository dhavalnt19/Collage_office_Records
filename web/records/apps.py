from django.apps import AppConfig


class RecordsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "records"

    def ready(self):
        from django.contrib.auth.signals import (
            user_logged_in,
            user_logged_out,
            user_login_failed,
        )

        from .models import Event

        def record_login(sender, user, **kwargs):
            if user:
                Event.objects.create(actor=user, action="Signed in")

        def record_logout(sender, user, **kwargs):
            if user:
                Event.objects.create(actor=user, action="Signed out")

        def failed(sender, **kwargs):
            Event.objects.create(action="Sign-in failed")

        user_login_failed.connect(failed, weak=False, dispatch_uid="office-failed")
        user_logged_in.connect(record_login, weak=False, dispatch_uid="office-login")
        user_logged_out.connect(record_logout, weak=False, dispatch_uid="office-logout")
