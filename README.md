# Collage Office Records · RC6.2.4

**For a new Windows 11 HP Z2 with no existing records, open [Z2-Windows.md](Z2-Windows.md) and follow section 1.** The full ZIP includes both previous Windows fixes. Open any .md file with Notepad.

## Which computer are you using?

| Your task | Open this guide |
|---|---|
| Install on the Z2, update the test PC or connect staff | [Windows administrator](Z2-Windows.md) |
| Sign in on a faculty PC | [Faculty instructions](Faculty/Faculty-Windows.md) |
| Create courses, register students and test permissions | [Staff practice](TRAINING.md) |
| Remove or recover records | [Administrator guide](ADMIN-DELETE.md) |
| Back up or run Ubuntu with Docker Engine | [Operations](OPERATIONS.md) |
| Install Kubernetes on dedicated Ubuntu | [K3s installation](OFFICE-DEPLOYMENT.md) |
| Understand what three to six web pods can do | [Kubernetes limits](College_Office_Kubernetes_Plan.md) |
| See the checks performed and remaining pilot steps | [Verification](TESTS.md) |

## Before using real records

1. Choose one main server. Keep the test PC separate. Each installation has its own database.
2. Confirm software licensing with IT. [Docker Desktop licensing](https://docs.docker.com/subscription-billing/desktop-license/) lists government entities under paid subscriptions. Ubuntu with Docker Engine avoids the Desktop requirement.
3. Use fictional data for the checks in the staff guide. Confirm an encrypted backup can be restored. Keep a copy off the Z2 and store the matching recovery key separately.
4. Test a faculty login from a second PC and repeat after restarting the Z2. Have IT confirm that guest devices cannot reach the staff service.
5. Get office approval before entering student data. Store real exports, backups, configuration and passwords outside this project. Never put them in Git.

Windows uses Docker Compose. Ubuntu K3s is a separate choice. Neither installation automatically copies or synchronizes records from another PC.

## Change the portal name or logo

Sign in as administrator. Open **Settings → Portal name & logo**. Enter a name and choose a PNG or JPEG up to 500 KB and 4 megapixels. Check the preview and choose **Save appearance**. The sign-in page, staff header and browser title update on refresh. This option also appears in **System**.

Leave the name blank to use the institute name. Without a new file the existing logo stays in place. Tick **Remove current logo** to clear it. The institute name used for certificates is separate. Existing Windows shortcut names stay unchanged. Changes appear in Activity history.

## Review duplicate applications

Open **Duplicates** as administrator or use the **Student review** filter in Register. Read the [duplicate management guide](Duplicate-Management.md) before removing or merging records. Update the web and vault services together. Reviews require a new encrypted backup before application removal, merging or undo.
