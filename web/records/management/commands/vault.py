"""Encrypted PostgreSQL snapshots. Restoration always requires an empty destination."""

import logging
import os
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connections
from django.utils.timezone import localtime

from records.models import Event, Maintenance, Version
from records.views import cutoff, policy


def scheduled_backup_due(vault, now, hour):
    """An earlier manual backup should not replace the scheduled snapshot."""
    if now.hour < hour:
        return False
    prefix = now.strftime("college-%Y%m%d-")
    for path in vault.glob(prefix + "??????-??????.enc"):
        try:
            stamp = datetime.strptime(path.name, "college-%Y%m%d-%H%M%S-%f.enc")
        except ValueError:
            continue
        if stamp.hour >= hour and path.is_file() and path.stat().st_size:
            return False
    return True


class Command(BaseCommand):
    def add_arguments(self, p):
        p.add_argument("mode", choices=["now", "schedule", "restore", "check"])
        p.add_argument("file", nargs="?")
        p.add_argument("--target")

    def handle(self, mode, file, target, **options):
        cfg = settings.DATABASES["default"]
        env = dict(
            os.environ,
            PGHOST=cfg["HOST"],
            PGPORT=str(cfg["PORT"]),
            PGUSER=cfg["USER"],
            PGPASSWORD=cfg["PASSWORD"],
        )
        vault = Path(os.getenv("VAULT_DIR", "/vault"))
        key = Fernet(os.environ["VAULT_KEY"].encode())

        def run(*args, **kw):
            return subprocess.run(args, env=env, check=True, **kw)

        def verify(path, target=None):
            plain = key.decrypt(Path(path).read_bytes())
            run("pg_restore", "--list", input=plain, stdout=subprocess.DEVNULL)
            if target:
                import psycopg

                if (
                    target
                    in (cfg["NAME"], "college", "postgres", "template0", "template1")
                    or not target.isidentifier()
                ):
                    raise CommandError("Use a new empty database.")
                with psycopg.connect(
                    host=cfg["HOST"],
                    port=cfg["PORT"],
                    user=cfg["USER"],
                    password=cfg["PASSWORD"],
                    dbname=target,
                ) as c:
                    if c.execute(
                        "select count(*) from pg_tables where schemaname='public'"
                    ).fetchone()[0]:
                        raise CommandError("Destination has tables.")
                run(
                    "pg_restore",
                    "--no-owner",
                    "--no-privileges",
                    "--single-transaction",
                    "--exit-on-error",
                    "--dbname",
                    target,
                    input=plain,
                )
                with psycopg.connect(
                    host=cfg["HOST"],
                    port=cfg["PORT"],
                    user=cfg["USER"],
                    password=cfg["PASSWORD"],
                    dbname=target,
                ) as c:
                    c.execute("DELETE FROM django_session")
                    # Older RC6.2 archives can contain approvals revoked after the snapshot.
                    if c.execute(
                        "SELECT to_regclass('public.records_staffbrowser')"
                    ).fetchone()[0]:
                        c.execute("DELETE FROM public.records_staffbrowser")
            print("Archive verified", path, flush=True)

        if mode in ["restore", "check"]:
            if not file or (mode == "restore" and not target):
                raise CommandError("Provide an archive and a new restore target.")
            verify(file, target if mode == "restore" else None)
            Event.objects.create(action="Backup " + mode + " succeeded")
            return

        def backup():
            vault.mkdir(exist_ok=True)
            path = vault / localtime().strftime("college-%Y%m%d-%H%M%S-%f.enc")
            data = run(
                "pg_dump",
                "--format=custom",
                "--no-owner",
                "--exclude-table-data=django_session",
                "--exclude-table-data=records_staffbrowser",
                cfg["NAME"],
                stdout=subprocess.PIPE,
            ).stdout
            with tempfile.NamedTemporaryFile(dir=vault, delete=False) as tmp:
                temp_path = Path(tmp.name)
            try:
                with temp_path.open("wb") as stream:
                    stream.write(key.encrypt(data))
                    stream.flush()
                    os.fsync(stream.fileno())
                verify(temp_path)
                os.replace(temp_path, path)
            finally:
                temp_path.unlink(missing_ok=True)
            print(path, flush=True)
            Event.objects.create(action="Encrypted backup verified", detail=path.name)
            Maintenance.objects.update_or_create(
                pk=1, defaults={"last_backup": localtime(), "last_error": None}
            )
            for old in vault.glob("college-????????-??????-??????.enc"):
                try:
                    stamp = datetime.strptime(old.name[8:16], "%Y%m%d").date()
                except ValueError:
                    continue
                if stamp < cutoff(policy().backup_months):
                    old.unlink()

        if mode == "now":
            return backup()
        while True:
            try:
                connections.close_all()
                p = policy()
                if scheduled_backup_due(vault, localtime(), p.backup_hour):
                    Version.objects.filter(
                        at__date__lt=cutoff(p.recovery_months)
                    ).delete()
                    call_command("clearsessions")
                    backup()
            except Exception:
                logging.getLogger(__name__).exception(
                    "Backup failed. Retrying in five minutes."
                )
                try:
                    Event.objects.create(action="Scheduled backup failed")
                    Maintenance.objects.update_or_create(
                        pk=1, defaults={"last_error": localtime()}
                    )
                except Exception:
                    logging.getLogger(__name__).exception(
                        "Could not record backup failure."
                    )
            time.sleep(300)
