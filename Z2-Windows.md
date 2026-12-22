# Windows 11 HP Z2 · Administrator guide

Use this on the computer that will stay on during office hours. The main screen is [http://127.0.0.1:8790](http://127.0.0.1:8790). This address only works on the server.

**Choose section 1 or section 2. Do not run both.** If you need existing records from another PC, stop and arrange a tested backup transfer with IT first.

## 1. Install on a new, empty Z2

1. Ask IT to check [Docker Desktop licensing](https://docs.docker.com/subscription-billing/desktop-license/). Government entities require a paid subscription. If the office cannot use Desktop, review the Ubuntu option in [Operations](OPERATIONS.md) with IT.
2. Have IT install Docker Desktop for Windows with Linux containers. Open it and wait for the engine to start. Keep internet connected for the first download.
3. Right-click the full ZIP and choose **Extract All**. Use a permanent folder such as C:\Office-RC622. Open **CollegeOffice** inside it. Keep all files together.
4. Double-click **Office-Menu.cmd**. Press **1**. Wait for all six steps.
5. Create the first administrator username and password when asked. The password stays invisible as you type. Repeat it and press Enter.
6. Sign in. Check that the top of the page shows **RC6.2.4**. A new installation starts with an empty register.
7. Open **Settings**. Enter the college name, certificate signer and backup hour in Indian time. Choose an hour when the Z2 is running. Save. To rename the portal or change the logo, open Settings → Portal name & logo. Check the preview and select Save appearance.
8. Follow [Staff practice](TRAINING.md) with fictional data on your test PC. On the new Z2, check backup and network access before you start office work.

**Next go to section 3.** Do not copy the test PC's entire project, Docker volumes or passwords to the Z2.

## 2. Update an existing running installation on this PC

1. Use the original Windows account and Docker engine. Start the existing app and verify the register opens. Ask staff to finish saving and sign out.
2. In **System** choose **Pause changes** if available. Use the old menu option **5** to make a backup. Keep the old folder, backup and matching office.env.
3. Extract the new ZIP into a different folder. Open the new **CollegeOffice** folder, double-click **Office-Menu.cmd** and press **4**.
4. The updater counts registrations, backs up the database, builds the app and checks the count again. Wait for **Registration counts match**. A mismatch stops the launcher after updating. It does not undo the update.
5. Check the version, old students, course list and Activity history. In **System** choose **Resume changes** if paused.

If the update fails, keep staff signed out. Save the first error without passwords. Never remove the volume named collegeoffice1_data.

## 3. Check backup and recovery

1. Open **Office-Menu.cmd** each time you choose an option. Press **5** to make an encrypted backup. Check the time in **Register**.
2. Press **6** to test a restore. Enter just the encrypted filename shown, ending in .enc. Wait for the isolated copy message. This makes a separate database on the same machine. Record its name for IT.
3. Keep a copy of the encrypted archive on approved storage outside this PC. Keep the matching office.env in a separate protected location. See [Operations](OPERATIONS.md) for paths and recovery limits.

## 4. Connect one faculty computer

1. Connect both PCs to the approved staff network. On the **faculty PC**, open Command Prompt and type `ipconfig`. Write down the IPv4 address under the connected Wi-Fi or Ethernet adapter.
2. Have IT reserve both PCs' addresses and confirm the network allows them to communicate. Use a Private or Domain staff network. Do not use guest Wi-Fi.
3. On the **Z2**, right-click **Share-Windows.cmd** and choose **Run as administrator** with the original account. Check that the title says **Network Fix 2**. Press **5** to see addresses without changing settings.
4. Find the Z2 Wi-Fi or Ethernet address. Ignore virtual, hotspot, Docker and VPN connections. Run the same file again and choose **1**. Select the number for the Z2 connection.
5. Enter the **faculty PC address** without a slash or port. For several PCs, enter the full list separated by commas. This replaces the previous list.
6. Review both addresses. Type **ENABLE** to confirm. The app makes a backup, downloads the gateway if needed, restarts briefly and adds a Windows Firewall rule for the selected connection and approved addresses on TCP 8443.
7. Wait for **Sharing configured**. Keep the window open to compare the address and certificate fingerprint. Give the teacher only the new **Faculty-Setup-...** folder on the desktop. The [faculty guide](Faculty/Faculty-Windows.md) is included in it.
8. On the Z2 sign in as Admin. In **System → Connect a faculty device**, enter a label and choose **Create one-time code**. Give it privately to the teacher. It works once for 10 minutes. The teacher also needs an assigned faculty account.

## 5. Check before live use

- Confirm the teacher sees only assigned students. Try **Remove access** and reload the teacher's page. A fresh code should be required.
- Ask IT to verify an unapproved computer cannot connect. Other firewall rules can affect access. Never forward the app, database or gateway ports on the router.
- Restart the Z2 while staff are signed out. Confirm Docker starts, the local register opens, staff can reconnect and backups run. Keep the Z2 awake during work and backup hours.
- If the Z2 IP changes, repeat section 4 and distribute a new folder. If only the faculty IP changes, enter the updated full list again.

## 6. Quick fixes

| What you see | What to do |
|---|---|
| Web is not running | Start the existing project in Docker Desktop. Wait until web and db are healthy. Check the local page before choosing update. |
| Old init.sh mount error on a stopped database | Use menu **8** only for this specific old installation problem. Read the confirmation before replacing the stopped container. |
| A script is not digitally signed | Ask IT to verify the script using the SHA256SUMS.txt file from a trusted package and approve it under office policy. Do not disable policy or firewall protection. |
| No network addresses or a public profile | Check the office connection with IT. Use sharing option **5** to check again. |
| Faculty connection times out | Sharing option **4** checks the Z2 port. Verify both IPs, the firewall and Wi-Fi device isolation with IT. |
| Lost the faculty folder | Sharing option **3** makes another folder. Option **2** turns sharing off. Saved browser approvals remain until removed or expired. |

For normal use, the main menu has **2** to start, **3** to stop and **7** to check the app. The sharing menu has its own numbers.

## 7. Check the duplicate review feature

Sign in as administrator. Look for **Duplicates** and the **Student review** filter on Register. Use the [duplicate guide](Duplicate-Management.md). Both web and vault must run this release for the automatic review backup. Faculty computers only need to refresh the page.
