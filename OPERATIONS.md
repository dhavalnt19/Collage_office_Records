# Backups, recovery and Ubuntu Compose

For Windows installation open [Z2-Windows.md](Z2-Windows.md). For Ubuntu Kubernetes use [OFFICE-DEPLOYMENT.md](OFFICE-DEPLOYMENT.md). The Linux commands here apply to Ubuntu Compose only.

## Back up the office

| Task | Windows | Ubuntu Compose |
|---|---|---|
| Open menu | Office-Menu.cmd | bash Office-Menu.sh |
| Make an encrypted backup | 5 | 5 |
| Test a restore | 6 | 6 |
| Check services | 7 | 7 |
| Default settings folder | %LOCALAPPDATA%\\CollegeOfficeV1 | /var/lib/college-office-v1 |

1. Check the last verified backup in **Register**. Open the settings folder above. The default backup folder is **backups**. If IT changed BACKUP_DIR, use that location.
2. Copy an encrypted .enc file to separate approved storage. Store **office.env** separately under restricted access. It contains passwords and the recovery key. Losing the original key makes the archive unusable.
3. Choose the backup hour in Settings using Indian time. The backup service checks every five minutes after that hour while running. A morning backup does not cancel an evening backup. The default rotation is three months.
4. Test after any major update and regularly thereafter. Option **6** lists backups. Type only the exact .enc filename. It creates a separate database with a name starting with drill_. Record the name. IT must manage its retention separately.
5. Have IT compare student counts, history, sample payments and results in the restored copy. Keep an independent backup off the PC. The drill alone cannot protect against disk failure.

## If the main computer fails

Stop writes and contact the designated operator. Keep the original disk, release, archive and keys. Do not reinstall over a failed database.

On an isolated replacement server, IT should use the matching application release and recovery key. Restore into a new empty database using the drill. Validate the copy before switching. A spreadsheet export cannot recreate the database.

For Compose, an operator can select the validated database on the isolated replacement by setting DB_NAME to its exact name in office.env and starting the services again. Keep a protected copy of the previous configuration. Never switch a live system while staff are editing. Restored sessions and browser approvals are cleared. Recheck accounts, assignments and retention dates before reconnecting users. Issue new Windows pairing codes.

## Ubuntu 24.04 Compose installation

Use a separate approved Ubuntu host. This route uses Docker Engine and Compose. It does not require Docker Desktop. Leave the Windows machine intact.

1. Extract the ZIP. Open Terminal in CollegeOffice. Run `bash Office-Menu.sh` and choose **1**. Internet and sudo access are required. The installer can install Ubuntu's Docker Engine and Compose packages.
2. Create the first administrator. On a computer with a local browser, visit [the local app](http://127.0.0.1:8790/). Check the register and make a backup.
3. For daily work use **2** to start and **3** to stop. To update, leave the old services running, stop staff edits, make a backup and choose **4** from the new release.
4. For staff access, have IT reserve the host address and a staff-only subnet. Separate student and guest devices. Do not forward ports to the internet.
5. Run `sudo bash Enable-Office-Linux.sh`. Enter the reserved private address and staff subnet. Confirm with ENABLE only after IT checks the network.
6. Have IT verify and distribute only the public staff-root.crt. Open the HTTPS address using the reserved IP on port 443. Test an approved and a disallowed device. Use `sudo bash Local-Only-Linux.sh` to return to local use.

The Ubuntu gateway uses a staff subnet. The Windows faculty folder and browser pairing steps are for the Windows deployment only.
