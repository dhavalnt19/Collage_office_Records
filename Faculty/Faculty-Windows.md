# Faculty computer · Open Collage Office Records

Use the Windows setup folder supplied by your administrator once. After that, use your browser. The database stays on the Z2. Do not install Docker or the server app here.

## First time

1. Connect to the staff Wi-Fi. Tell the administrator your computer's Wi-Fi IPv4 address. Find it by typing `ipconfig` in Command Prompt.
2. Ask for the **Faculty-Setup** folder made on the Z2. Copy the whole folder to your computer. It must include Address.txt and Office-Root.cer.
3. Double-click **Install-Faculty.cmd**. It checks whether the Z2 can be reached.
4. Compare the server address and the whole SHA-256 fingerprint with the administrator's Z2 screen. Stop if they differ or if the folder came from an unknown source.
5. Only with IT approval, type **TRUST** and press Enter. This adds the office certificate to your Windows account's trusted roots. It allows that office authority to certify websites for your account. If your office manages certificates centrally, ask IT to do this step.
6. The installer checks HTTPS and creates a desktop shortcut. Ask the administrator for a 12-character code. Enter it in the open browser within 10 minutes.
7. Sign in with your own faculty username and password. Check your assigned classes. Sign out when finished.

## Every day

1. Connect to staff Wi-Fi.
2. Double-click **Collage Office Records** on your desktop.
3. Sign in. Open Register, choose the correct active registration, enter a score from 0 to 100 and select Save attempt. Check the result and sign out.

## If the page does not open

- Check that the Z2 is on. Use the address in Address.txt. Never use 127.0.0.1 on your faculty computer.
- If Windows blocks the script, ask IT to approve the installer. Do not change your security policy.
- If the connection times out, give the administrator your current IPv4 address. Ask them to check the permitted computer list and whether staff devices can communicate.
- If the certificate is not trusted, stop. Ask for the current setup folder. Do not skip browser warnings.
- Use the same browser profile each time. Clearing cookies, changing browsers or reaching 90 days requires a new code.
- If you can sign in but see no students, ask the administrator to check your course assignment.
