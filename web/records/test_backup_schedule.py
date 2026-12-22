from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from django.test import SimpleTestCase

from .management.commands.vault import scheduled_backup_due


class ScheduleTest(SimpleTestCase):
    def test_evening_backup_after_early_manual_snapshot(self):
        with TemporaryDirectory() as folder:
            vault = Path(folder)
            now = datetime(2026, 12, 22, 20, 30)
            (vault / "college-20261222-090000-000010.enc").write_bytes(b"early")
            self.assertFalse(scheduled_backup_due(vault, now, 21))
            self.assertTrue(scheduled_backup_due(vault, now, 20))
            (vault / "college-20261222-201500-000010.enc").write_bytes(b"evening")
            self.assertFalse(scheduled_backup_due(vault, now, 20))

    def test_ignore_invalid_or_empty_archives(self):
        with TemporaryDirectory() as folder:
            vault = Path(folder)
            (vault / "college-20261222-220000-000000.enc").touch()
            (vault / "college-20261222-999999-000000.enc").write_bytes(b"invalid")
            self.assertTrue(scheduled_backup_due(vault, datetime(2026, 12, 22, 23), 20))
