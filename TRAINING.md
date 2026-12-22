# Staff practice and acceptance checks

Use fictional records on the test PC. Keep the office database clean. Open **Help & Guide → Start walkthrough** for an introduction. Search the guide for a task or choose **Show example screen** where available.

## 1. Administrator creates a batch

1. Open **Courses → New course**. Enter a course, a batch with the year, six months of teaching dates and a pass mark of 40. Set the fee to 0.
2. In **Limit admission dates**, include today. Leaving a limit blank removes that boundary. Teaching dates and admission dates are separate.
3. Open **Add new faculty**. Enter a unique username and a password twice. Select **Save course**. This creates and assigns the teacher.
4. Create a second batch with a fee of 500 and a different teacher. For two intakes each year, use distinct batch names such as 2027-A and 2027-B.
5. To add another teacher later, edit the course, select a teacher or create one and choose **Save changes**.

## 2. Administrator registers a student

1. Search **Register** by name or phone before adding a student.
2. Choose **New application**. Select the free batch and enter the student's details. The server uses today's date in India and generates the student ID when saved.
3. Choose **Save & enroll** for an active registration. **Save application** leaves it pending. Open a pending record and choose **Enroll** before entering marks.
4. Open the first student's REG number. Choose **Register for another course** and enroll the same student in the paid batch. Confirm the student ID stays the same and each course has its own REG number.
5. If a date warning appears, check the admission window. For a possible duplicate, check the register and Recycle Bin before creating another person.

## 3. Faculty checks access and enters marks

1. Sign in with the first teacher's account. Choose **Change password** and use a private password.
2. Check **Calendar** and **Register**. Only the assigned registration should appear. Report unexpected access to the administrator immediately.
3. Open the active registration. Enter 35 and choose **Save attempt**. Then save 75. The latest attempt determines whether the student passes.
4. Check **Activity history** and sign out. The administrator handles completion, fees and corrections.

## 4. Administrator checks fees and completion

1. Open the paid registration. Choose Cash, UPI or Bank and select **Record full payment**. Check the receipt. Free courses need no payment.
2. To correct an error choose **Cancel payment**, enter a reason, check the receipt number and confirm. Record the corrected payment separately.
3. Open the free registration with the passing mark. Enter the actual completion date. Choose **Complete course**. Check the certificate and **Alumni**. For a student who leaves, use **Record withdrawal** instead.
4. Check the course and batch filters. Register dates use application dates. The registration and completion charts use enrollment dates and ignore the status filter.

## 5. Practice imports

| Sample | Setup and expected result |
|---|---|
| Standard.csv | Use **Import → Other formats**. Select an empty open batch, preview and confirm. Expect three applications. |
| Sample.csv | Create Data Curator Assistant and Data Annotator Assistant with admissions covering 21 December 2026. Choose **Preview IndiaAI file** and match both batches. Two people choosing both courses produce four applications. |
| History.csv | Use a separate batch with a fee of 500 and pass mark 40. Allow 1 January 2026 as an application date. Use January through June 2026 for teaching. Under **Other formats**, tick the history box. Expect one completed registration. |

Keep additional required fields empty in Settings for this demonstration. Standard imports need code and name. Keep codes and phone numbers as text. For IndiaAI, preserve the Registration ID and the original 14 headings. Separate multiple course choices with a semicolon.

Use English UTF-8 CSV, the first XLSX worksheet or the first DOCX table. Download Google Sheets as CSV or XLSX first. Split files above 1,500 rows or 2 MB. Do not upload scans, handwritten forms, images, PDFs or ZIP files. A filename in the sample is only a text reference.

Preview before confirming. Resolve any blocked rows and try again. Repeating the same file for the same batch must not create duplicate registrations. Reverse only unchanged applications through **Import → Manage imports and saved layouts**.

## 6. Final administrator checks

- In **Faculty**, test **Reset password** and **Remove faculty** on a test login. Confirm the old login loses access. Reassign students as needed. Restoring a login requires fresh assignments.
- Use [Administrator guide](ADMIN-DELETE.md) to archive and recover a test application.
- In **System**, pause changes, verify another session cannot save, then resume. Review Activity history.
- Have IT demonstrate the backup and restore drill. Repeat the sign-in checks from a faculty PC after restarting the main computer.

## 7. Practice duplicate review

On the test PC, create two fictional pending applications with different IDs but the same name and batch. Use the manual warning to proceed only for this test. Compare both IDs under **Duplicates**. Leave the original unticked and review removal of the other. Confirm the verified backup, check the Recycle Bin and restore the application. Practice marking a pair as different. Follow the [duplicate guide](Duplicate-Management.md) for merging and undo.
