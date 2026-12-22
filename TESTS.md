# RC6.2.3 · Verification and release checklist

**Ready for a supervised pilot. Office use still requires the checks below.** No live student data was used.

## Completed in a Linux test environment

- All 74 Django tests passed with PostgreSQL 16.2. The same 74 passed with SQLite.
- Django configuration and migration consistency passed. A new PostgreSQL database opened with zero registrations.
- An RC6.2.2 database upgraded with its fictional student, registration and history event intact.
- The test database grew to 7,500 registrations. Ten concurrent Django clients checked assigned and unassigned records. Each could access its own record and was denied another teacher's record.
- Chromium checked the live portal preview at 390 and 1280 pixels, saving a name and logo, sign-in branding and logo removal. Automated tests checked administrator permissions and invalid uploads.
- Twelve administrator requests succeeded, including Register, Courses, Help, System, Import and Excel export.
- An encrypted archive restored into a separate empty database. The test checked the registration count, sample history, exam score and ten teacher accounts.

These checks exercised application code directly. They do not measure workstation speed, live browser concurrency or Wi-Fi performance.

## Script checks

The archive includes the revised Windows count check and Network Fix 2. PowerShell syntax parsing, Bash syntax, internal guide links, Windows menu targets and archive integrity were checked separately. These checks do not run Windows.

## Complete on the actual office equipment

Record the date, operator and result of each item. Use fictional records for the pilot.

- [ ] Confirm Windows software licensing or select an approved Ubuntu deployment.
- [ ] Install and open the register. Check the six setup steps and administrator login.
- [ ] On Windows, confirm sharing option 5 lists the correct address. Test option 1, certificate approval and one-time pairing on one staff PC.
- [ ] Confirm an unapproved device cannot connect. Revoke the test browser and confirm the next request asks for a code.
- [ ] Complete [staff practice](TRAINING.md). Check a real printer, exports, responsiveness and the assigned faculty view.
- [ ] Check the scheduled backup, restore a test copy and confirm a separate protected archive and recovery key are available.
- [ ] Restart the Z2 and repeat both local and faculty login. Check for repeated worker exits before starting real work.
- [ ] If using K3s, verify scaling, the migration job, service readiness and the restart procedure with IT.

Windows command execution, Docker Desktop, Caddy networking, office Wi-Fi, the physical workstation and a live Kubernetes cluster were unavailable during this review.
