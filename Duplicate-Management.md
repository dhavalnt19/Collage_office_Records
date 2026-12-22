# Collage Office Records · Duplicate management

Sign in as **Admin**. Faculty cannot open the Duplicates page, download these reports or approve changes. Use fictional records for your first test.

## 1. Find possible duplicates

Open **Register → Student review**. Choose a filter and press **Filter**. You can combine it with course, batch, date, status or search. Use **Reset** to see everything again.

| Filter | What it shows |
|---|---|
| Possible duplicate students | Two student IDs share a name, phone number or both. |
| Duplicate applications | The matching profiles have applications in the same course and batch. Both the original and extra application appear. |
| Multiple courses | One student ID is used for more than one course. This is allowed. |
| Same course, different batches | One ID appears in several intakes of the same course. Check the dates before deciding. |
| Verified different students | An administrator marked a pair as separate people. |
| One row per student | One representative application per student ID for the current filters. Reset before comparing totals. |

The two duplicate counts cover the whole current register. They count profiles or applications involved, including the originals. They do not tell you how many records to remove. Archived registrations are excluded from these counts.

The app ignores differences in capital letters and repeated spaces. It compares phone digits, treating +91 or 0091 followed by ten digits as the local phone number. Blank phones never match. A different spelling with a different phone may go undetected.

## 2. Decide what to do

Open **Duplicates** and choose **Compare**. Review highlighted differences, student IDs, REG numbers, batches, dates, results and fee status. Check your source records. A shared family phone or a common name is only a clue.

| Situation | Action |
|---|---|
| Two different people | Choose **Mark as different students**. To reconsider, open **Verified different students**, compare the pair and choose **Return to duplicate review**. |
| Same person, different courses under one ID | Keep both. |
| Same person, two IDs, same batch | Archive only the extra application in section 3. |
| Same person, two IDs, different valid batches | Review the merge in section 4. |
| Both records have payments, marks or enrollment | Keep both and ask the registrar to reconcile the records. Do not invent a withdrawal or reverse a valid payment to remove a warning. |

## 3. Remove an extra application

1. Open **Duplicates → Same-batch applications** or compare a specific pair.
2. Tick only the extra registration. Leave the original unticked. For example, if REG-12 is correct and REG-27 repeats it, tick REG-27 only.
3. Choose **Review selected duplicates** or **Review duplicate removal**. You can select up to 50 at a time. Keep at least one original for each match.
4. Wait for the encrypted backup. The page refreshes automatically. If the backup service is unavailable, no removal is allowed.
5. Verify every **Remove** and **Keep** REG number. Cancel if unsure. Enter a short reason without private details, your administrator password and the confirmation tick. Choose **Move duplicates to Recycle Bin**.
6. Check the register and Activity history.

Only pending or declined applications without enrollment, payment, exam or certificate activity are eligible. The duplicate screen never permanently deletes records.

**Restore** an archived application from **Recycle Bin**. Open the record, enter a reason and choose **Restore record**. The configured recovery period is up to 24 months. Existing retention rules still apply. If that ID was merged, undo the merge first.

## 4. Merge two profiles and undo a merge

1. Open **Compare**. If both profiles have the same active batch, resolve the extra application first. Archived registrations can still reserve a batch.
2. Select **Keep** beside the correct student ID. Check the name, phone and additional fields. The selected profile supplies these details after merging. Missing fields are not automatically copied from the second profile.
3. Select **Review merge**. Resolve conflicting phone numbers, additional fields and import IDs first. Keep the IndiaAI ID when only one profile has one.
4. Wait for the backup. Review the list of registrations to move. Enter the reason and administrator password, tick the box and choose **Merge profiles**.
5. Open the retained student's registrations. Payments, marks, assignments, REG numbers and certificate numbers stay with their registrations. Reprints use the retained name. Archived applications remain with the previous ID.
6. To reverse, open **Duplicates → Undo a merge → Review undo**. Check the records, wait for backup and confirm. Registrations transferred by the merge return to their previous ID. Later registrations stay with the retained ID. Archived records remain archived. Undo cannot restore records permanently purged under retention rules.

The old profile is reserved for reversal. Use the retained ID for future registration. A review expires after ten minutes. If data changes during review, start again.

## 5. Registration and imports

- For manual registration, check the warning and open the matching REG number. For a returning student use **Register for another course**. Confirm a different person only after checking their identity.
- For Excel, Word or standard CSV, open **Import → Other formats**. Upload the file and preview it.
- For IndiaAI CSV, select the batches and choose **Review batch selection** after changing a mapping. Counts cover course choices, so one student can have several applications.
- Check **Ready**, **Duplicates**, **Possible profiles** and **Invalid**. Download the Excel review before confirming. Keep reports in protected office storage.
- Choose **Import valid records only** to save Ready items and skip flagged rows. Correct or reconcile the other rows before uploading again. For a file with no Ready items, review the report instead. A damaged file or incorrect headers can prevent the whole preview.
- For a report on existing students, open **Duplicates → Download Excel report**. It follows the current duplicate view and search.

## 6. Troubleshooting

Keep the updated web, database and vault services running. If backup verification fails, check free disk space and the backup directory. A manual backup does not replace the automatic check for this review. Open a new review after correcting the problem. Never share office.env or the admin password.
