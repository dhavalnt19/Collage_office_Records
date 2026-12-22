# Ubuntu 24.04 · Dedicated K3s server

For Windows 11 use [Z2-Windows.md](Z2-Windows.md). These instructions are for IT staff using a separate Ubuntu server. A new installation starts empty. Do not erase Windows or run both deployments on the same host.

## 1. Prepare a fresh server

1. Use a dedicated Ubuntu Server 24.04 LTS machine with internet during installation. Use wired Ethernet, a UPS and a DHCP reservation. Disable sleep and arrange power recovery in firmware. Keep an independent backup drive.
2. Ask the office network administrator for the reserved IPv4 address and staff subnet. Restrict access to the staff network. Allow staff HTTPS on TCP 443 to this host. Block access from guests, students and the internet. Keep the Kubernetes API, database, node and overlay ports away from staff and public networks. Do not forward ports on the router. Verify internal pod traffic and DNS against the [K3s requirements](https://docs.k3s.io/installation/requirements). Check that your LAN does not overlap the cluster networks. Reserve ports 80 and 443 for this installation.
3. Extract the ZIP and open a terminal inside CollegeOffice. Run the preparation program on a new host only. It installs prerequisites and offers the [K3s installer](https://docs.k3s.io/quick-start) for review before running. Type INSTALL when ready. Review the script. If a pager opens, press q to close it. Type K3S to continue. On a preconfigured single-node K3s host, check that Traefik and ServiceLB are disabled, local-path storage and the network policy controller are available and the node is Ready.

```bash
sudo bash Prepare-Z2.sh
sudo k3s kubectl get nodes
```

## 2. Install and verify

Replace both example values with the actual reserved address and staff subnet. Run install once. The program builds a local image, creates storage and credentials, waits for database initialization and migration, deploys the services and asks you to create the administrator. Use an interactive terminal.

```bash
sudo bash K3s.sh install 192.168.20.10 192.168.20.0/24
sudo bash K3s.sh status
sudo bash K3s.sh ca
```

Expect three ready web replicas at low load and one each for db, vault and gateway. Wait for the migration job to finish. Check the first backup result. If install stops, inspect status and logs first. If the namespace and office secret already exist and the cause is fixed, use update to resume. Never delete storage to fix startup.

Distribute only the public office-root.crt from /var/lib/collage-office-k3s through the approved device management process. Verify the certificate fingerprint with the server operator before installing trust. Never distribute office.env or the CA private key. Open the reserved HTTPS address on a staff device, for example https://192.168.20.10. Confirm the site loads without certificate warnings. Verify that guest devices cannot access it. The network restriction is by subnet, so devices sharing that subnet must be trusted.

## 3. Run the pilot

Use TRAINING.md with fictional records. Test two separate staff accounts, one restricted course, a closed intake, an import retry, fee reversal and recovery. Check that a teacher cannot access System or other students. Verify backups and the restore drill below. Have staff sign out. Reboot during a planned test and check that at least three web pods and HTTPS return. Keep the old system as the source of truth until the pilot succeeds. Record the operator and date of each check.

## 4. Daily operation

```bash
sudo bash K3s.sh status
sudo bash K3s.sh backup
sudo bash K3s.sh archives
sudo bash K3s.sh export REPLACE_WITH_ARCHIVE_FILENAME.enc
sudo bash K3s.sh drill REPLACE_WITH_ARCHIVE_FILENAME.enc
```

Copy exported encrypted archives from /var/lib/collage-office-k3s to separate protected storage. Keep a separate secure copy of office.env, including the original VAULT_KEY. Exports and drill databases are outside automatic rotation. Track and dispose of them under office retention rules. The drill restores into a new database on the same server. Compare the registration count, receipts and history with your source. Never treat that as an independent off-site backup.

## 5. Repair and upgrades

- Use sudo bash K3s.sh repair for a rolling web restart. Use sudo bash K3s.sh admin to finish first account setup if interrupted.
- For a later K3s release pause edits in System, wait for staff to finish, export a backup, extract the next release and run sudo bash K3s.sh update. Check status and HTTPS before resuming. A failed migration needs investigation before retrying. Check sudo k3s kubectl -n collage-office logs job/migration.
- For Compose recovery drills see OPERATIONS.md. To transfer a populated database to K3s, have the database operator restore the original encrypted archive into an isolated empty database using the matching original key and the same application version. Validate counts, history and assignments and run migrations before any switch. Changing the database requires coordinated configuration for web, migration and vault. The installer does not transfer your database. Do not use a spreadsheet export as a full database backup.
- Treat loss of the sole server, disk, database or gateway as a service outage. Use a UPS, independent backups, a spare host and a tested recovery plan. Do not promise uninterrupted service on one Z2.

## How to check automatic scaling

1. Run `bash Office-Menu.sh`, choose **9**, then **4**. Check the web row. MINPODS should show 3 and MAXPODS should show 6. CPU readings may take a few minutes.
2. Sign in as the administrator. Open **System**. If you see 3 / 3, all three requested copies of the app are ready. A higher second number means Kubernetes has asked for more copies. If the number stays low, check the server.
3. If scaling is unavailable, run `sudo k3s kubectl -n collage-office describe hpa web` and `sudo k3s kubectl top nodes`. Check Metrics Server before going live.
4. Run a pilot with fictional data while using your normal office programs. Check that typing, printing, imports and backups are responsive. The app warns when its filesystem reaches 80% usage. Check the database and backup disk separately.
5. In the pilot only, choose **9 → 6** from the main menu for a rolling restart. Watch the number ready during the restart. It should return to at least three. A failed update can leave the minimum at four for protection. Fix the error and finish the update.

### Limits selected for the pilot

| Service | Copies | CPU limit per copy | Memory limit per copy |
|---|---:|---:|---:|
| Web | 3 to 6 | 0.40 core | 512 MiB |
| PostgreSQL | 1 | 0.90 core | 1024 MiB |
| Backup | 1 | 0.30 core | 768 MiB |
| HTTPS | 1 | 0.15 core | 128 MiB |

The web CPU target is 65% of a 0.20-core request per pod. Scale-down waits five minutes before reducing by one per minute. During rolling updates the installer asks for at least four copies before replacing one at a time. The upper target is six web copies. A stopping pod can remain visible briefly. The other services, Kubernetes itself and short setup jobs are separate.

At six web copies these limits total 3.75 CPU cores and 4992 MiB before the operating system, Kubernetes and office programs. They are estimates for testing. Verify free resources on the real machine. If resources are short, pods can remain pending. A single database, gateway, network or Z2 failure can interrupt service. Use a UPS and keep separate backups.

Technical reference links are [Kubernetes scaling](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/) and [rolling updates](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/).
