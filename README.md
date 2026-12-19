# International Student Request & Deadline Tracker

[**Open the live student portal**](https://aet-student-portal.vercel.app/) · [Demo accounts](#live-demo)

Prototype for the Software Project Management semester project, Zhengzhou University.


## Team

| Member | Role | Responsibilities |
| --- | --- | --- |
| MD Eaftekhirul Islam [![GitHub](https://shields.io)](https://github.com/eafte) | Project Manager | Schedule, WBS, weekly meetings, progress and risks |
| MD Tariq Uz Zaman [![GitHub](https://shields.io)](https://github.com/TARIQ8099) | Business Analyst and Developer | Requirements and the code of this app |
| MD Abir Ahmmed [![GitHub](https://shields.io)](https://github.com/devbyabir) | Design and Documentation Lead | UML diagrams, mock-ups, report and slides |

## Portal features

Choose Student or Staff on the login page. A student can sign in with a username or assigned student ID.
Staff can search for a student by name, username, ID, passport, department or nationality. Select the
username to edit the profile, verify documents, reset a password or review that student's requests.
Students can edit their own email and phone and see document decisions. Profile attachments are staff-only.

A request accepts up to four PDF, PNG or JPEG files, each up to 5 MB. The requesting student and staff can
download request attachments. Staff can request corrections during review, issue a document after approval,
and mark a collected request complete. Students can cancel submitted requests or respond to a request for
documents. The history starts with the last known state for records created before the portal upgrade.

The bell opens notifications. Staff can publish announcements and shared deadlines there. The dashboard
highlights deadlines within 60 days and overdue items. Reports include CSV downloads and browser printing.
Use the language switch for Simplified Chinese and English. Names, uploaded files, messages and free text
stay in their original language. The calendar separates each student's schedule from the staff overview.
Staff can download eight reports in CSV, Excel and PDF. Expiry reports include overdue documents.

## Administration

After running the app once to initialize the database, create a local administrator from the project folder.
The command prompts for the password twice. Admins use Staff login. There is no default admin password.

```powershell
.\.venv\Scripts\python -m flask --app app create-admin admin
```

Administrators can create staff accounts, grant or revoke admin access, suspend and reactivate users,
review activity and inspect delivery counts. A change of privileges invalidates the affected sessions.
The audit log includes account IDs, route names, resource identifiers and HTTP results. An HTTP success
means the page was served. Validation messages may still have been shown.

## Email delivery

Users opt in under Email preferences. Notifications contain a generic sign-in prompt. The portal does
not send attachments or personal details by email. When SMTP is absent messages remain queued.
Set SMTP_HOST and SMTP_FROM in the delivery process environment. SMTP_PORT defaults to 587 with
mandatory STARTTLS. Set SMTP_USER and SMTP_PASSWORD if required. Keep credentials out of Git.

```powershell
.\.venv\Scripts\python -m flask --app app deliver
```

Run the command periodically on the host for unattended delivery. It generates outstanding reminders
and sends up to 100 queued messages per run. Failed connections leave messages pending for retry.
Reminder thresholds are 60, 30, 7, 0 days and overdue. Opening a dashboard also generates reminders.
Opting out cancels pending mail. No external scheduler is installed automatically.

## Database management

Use unique local paths. Restore always writes a new verified copy. Stop the web server before switching
databases. Keep copies protected because they include uploaded documents.

```powershell
.\.venv\Scripts\python -m flask --app app backup local-backup.db
.\.venv\Scripts\python -m flask --app app restore local-backup.db restored.db
$env:TRACKER_DB = (Resolve-Path restored.db).Path
.\.venv\Scripts\python app.py
```

TRACKER_MODE=production requires an explicit TRACKER_DB and SECRET_KEY, enables Secure cookies and
skips demo seeding on a new database. Use HTTPS and a production application server for deployment.
The local Flask server is for development. The portal has no antivirus service or automatic data deletion.
Before real deployment, establish access, retention, encryption and backup procedures for identity documents.

## Local data and rollback

Use sample data only. The SQLite database contains uploaded documents and is not encrypted by the app.
PDF and image parsing does not replace malware scanning. Never commit database files or exports.

Starting the portal with Python upgrades the configured database automatically. Back up the database
before upgrading. To revisit the earlier version locally, stop the server and switch to the saved branch
with a clean working tree. Use a separate copy of your pre-upgrade database to keep newer data intact.

```powershell
git switch feature/student-documents
# Set TRACKER_DB to a working copy of the backup, or use a new demo database.
$env:TRACKER_DB = "previous-demo.db"
.\.venv\Scripts\python.exe app.py
```

Stop the server, switch back to feature/university-portal and remove the temporary TRACKER_DB override
before restarting to use tracker.db again.

## Live Demo

[Launch the Vercel demo](https://aet-student-portal.vercel.app/)

| Portal | Username | Demo password |
| --- | --- | --- |
| Student | `amina` | `demo1234` |
| Staff member | `staff` | `demo1234` |
| Staff member (administrator) | `admin` | `demo1234` |

To try a review, submit a request as Amina, then sign out and use the staff account in the same browser.

On Vercel the Flask entry point uses temporary sample databases isolated by a signed browser cookie.
Data can disappear on idle cleanup, restarts, redeployment or a change of worker. Use fictional data only.
The hosted demo accepts submissions under 4 MB total and up to 12 MB of attachments per demo session.
The sample admin is available only in hosted demo mode. A public demo must never use a real database.

The [GitHub Pages overview](https://team-aet.github.io/International_Student_Request_and_Deadline_Tracker/)
links to the running app. Vercel builds from a separate private deployment copy. After merging future
changes into Team-AET, sync that copy to publish the new version. The Vercel build copies static assets
to the CDN and generates a private signing key for each demo deployment.

## Run it on Windows

Open PowerShell in this folder and run:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

Then open http://127.0.0.1:5000 in a browser. Stop the server with Ctrl+C.

The first run creates `tracker.db` with sample data. Choose a new TRACKER_DB path to start another demo.
An older `tracker.db` is upgraded automatically when the app starts, so its data is kept.

## Sample accounts

All sample accounts use the password `demo1234`.

| Username | Role | Residence permit |
| --- | --- | --- |
| staff | SIE office staff | - |
| amina | Student | expires in 25 days (extension deadline already passed) |
| carlos | Student | expires in 50 days (warning shown) |
| sara | Student | expires in 200 days (no warning) |

## Tests

```
.venv\Scripts\python -m pytest
```

## Files

| File | Purpose |
| --- | --- |
| app.py | Pages, login, database and permit reminder logic |
| schema.sql and portal.sql | Core tables, indexes and notifications |
| services.py | Upload checks, delivery, backup and restore |
| reports.py | Staff exports |
| templates/ | HTML pages |
| static/style.css | Page styling |
| static/fonts/ | Fonts used by the pages, with their licences |
| templates/_icons.html | Icon set used by the pages |
| tests/test_app.py | Automated tests |

## Tools

Python, Flask and SQLite. Fonts: Lexend and Source Sans 3 (SIL Open Font License). Icons: Phosphor Icons
[MIT License](LICENSE). The fonts and icons are stored in the project, so the app also works without internet.
All tools are free and open source, so the project costs 0 yuan.
