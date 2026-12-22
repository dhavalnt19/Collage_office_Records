# Removing old records in Collage Office Records

Sign in as the administrator. Faculty cannot open the deletion pages. Practice with fictional records before changing real data.

## Remove one registration

1. Open **Register** or **Alumni**. Filter by student, course and batch. Check the REG number.
2. Choose **Delete** on the correct row. For an active student, first open the record and enter the actual completion or withdrawal. Do not invent an exit date.
3. Review the effect on screen. Enter a short reason without personal details and your administrator password. Tick the confirmation box and select **Move to the Recycle Bin**. Cancel leaves the record unchanged.
4. To undo, open **Recycle Bin**, select the archived registration, enter a reason and choose **Restore record**. Recovery lasts up to 24 months after removal. For completed or withdrawn records it ends earlier if the course retention period expires.
5. For permanent removal, open **Recycle Bin → Review permanent deletion**. Check the name and batch again. The app explains any hold. Confirm only if office policy allows removal.

## When permanent deletion is allowed

The minimum retention period is three years after the actual completion or withdrawal date. For never-enrolled applications the hold starts on the application date.

Settings can extend the period for new registrations. The app checks for a successful backup recorded in the last 24 hours with no outstanding backup error. For a fresh backup, choose menu 5 on Compose or 9 then 5 on Ubuntu K3s. Keep the backup and matching office.env secure.

Permanent deletion removes the registration, exam attempts, fee details, certificate data and previous versions. A student profile stays until its last registration is deleted. A shared profile or copies in earlier backups, printed records, exports and audit logs may still contain information. There is no in-app undo after permanent deletion.

## Other sections

| Section | Administrator action |
|---|---|
| Courses | Use **Delete batch** for an empty course batch. For linked registrations or imports use **Edit course → Close this course to new students** to close admissions. |
| Faculty | Use **Remove faculty** to disable access and clear assignments. Reassign affected students. The account remains for audit history and possible restoration. |
| Import | Choose **Manage imports and saved layouts**. Delete obsolete column layouts or empty import summaries. For unchanged applications choose **Move batch to recovery** with a reason. Recycle Bin keeps the import linked. |
| Examination | Open an active registration and choose **Delete attempt** beside an incorrect score. The previous version is saved. Closed results are protected. |
| Fees | Use **Cancel payment**, enter a reason and select the receipt to reverse. The audit trail remains. |
| Certificates | Use **Edit, assign or restore → Create certificate again** for corrections. Printed copies cannot be recalled. |
| History and Settings | History is read-only even for administrators. Settings apply across the office and cannot be deleted as individual records. |

A normal update keeps student records. The existing server retention command is a separate bulk operation for authorized machine operators. Do not run it for individual deletions.

## Repeated student applications

For a suspected duplicate, use **Duplicates** and check the [duplicate guide](Duplicate-Management.md) first. This workflow keeps at least one original and checks an encrypted backup before archiving. Undo a profile merge before restoring an archived application on a reserved ID.
