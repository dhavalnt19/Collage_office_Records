# Security policy

## Supported versions

Report security issues against the latest version on the default branch. Older releases should be upgraded after backing up and testing with **fictional data**. Check the deployment and verification guides before using an upgrade in an office.

## Report a vulnerability privately

Use GitHub's [private vulnerability reporting](https://github.com/dhavalnt19/Collage_office_Records/security/advisories/new) rather than a public issue or pull request.

Include the affected version, a concise description, prerequisites, reproducible steps using synthetic records, expected and observed behavior, and the potential impact. Never include real student information, database exports, credentials, access tokens, recovery keys, or identifiable screenshots.

Please give the maintainer a reasonable opportunity to investigate before publicly disclosing a vulnerability. There is no guaranteed response or remediation timeline.

## Protect office data

This repository is public and is intended to store source code and fictional sample files only.

- Keep real records, exports, audit logs, backups, office configuration and all secrets outside the Git working tree. Ignore rules are a safeguard, not an access control.
- Use unique administrator credentials, generated secrets and protected recovery keys. Do not use example or test passwords on an installation.
- Review dependency and code-scanning alerts, test security updates before deployment, and retain an encrypted, independently stored backup that has been verified by restoring it.
- Follow the office deployment guides and restrict access to approved devices and networks. Do not expose a live student-records installation to the public Internet without an independent deployment security review.
- If a credential is accidentally committed, revoke or rotate it immediately. Removing a file from the latest commit does not remove it from Git history.

Repository security features cannot by themselves guarantee the security of a deployed application or compliance with student-record privacy obligations.
