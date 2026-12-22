# RC6.2.4 · Verification and release checklist

**Ready for a supervised pilot. Office use still requires the checks below.** No live student data was used.

## Completed in a Linux test environment

- All 95 Django tests passed with PostgreSQL 16.2. The same 95 passed with SQLite.
- Django configuration and migration consistency passed. A new PostgreSQL database completed all migrations.
- An RC6.2.3 database upgraded with its fictional student, registration and history event intact.
- The test database grew to 7,500 registrations. Ten concurrent Django clients checked assigned and unassigned records. Each could access its own record and was denied another teacher's record.
- Chromium exercised the Register filter, comparison at 390 and 1280 pixels, archiving, merging, undoing a merge and importing only ready records. This UI run simulated backup approval.
- A separate PostgreSQL test used the running vault scheduler to generate and verify a new encrypted archive before archiving a duplicate. A failed backup was simulated separately to confirm the action stays blocked.
- The new tests include normalized phones and names, protected payments and scores, conflicts, stale reviews, wrong passwords, review expiry, two administrators, permissions, individual and bulk removal, recovery, merge reversal, retention cleanup, import summaries, IndiaAI batch selection and Excel reports.
- Sixteen administrator requests succeeded, including Register, Courses, Help, System, Import and Excel export.
- An encrypted archive restored into a separate empty database. The test checked the registration count, a sample history event and absence of pending duplicate reviews.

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
- [ ] Follow [Duplicate management](Duplicate-Management.md) with two fictional registrations. Check the backup, Recycle Bin and undo steps.
- [ ] Check the scheduled backup, restore a test copy and confirm a separate protected archive and recovery key are available.
- [ ] Restart the Z2 and repeat both local and faculty login. Check for repeated worker exits before starting real work.
- [ ] If using K3s, verify scaling, the migration job, service readiness and the restart procedure with IT.

Windows command execution, Docker Desktop, Caddy networking, office Wi-Fi, the physical workstation and a live Kubernetes cluster were unavailable during this review.
