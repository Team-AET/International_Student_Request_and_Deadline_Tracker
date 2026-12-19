# International Student Request & Deadline Tracker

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
The language control translates common interface labels into Chinese. Some messages remain in English.

## Local data and rollback

Use sample data only. The SQLite database contains uploaded documents and is not encrypted by the app.
File signature checks do not scan for malware. No emails are sent. Never commit database files or exports.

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
https://team-aet.github.io/International_Student_Request_and_Deadline_Tracker/

## Run it on Windows

Open PowerShell in this folder and run:

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py
```

Then open http://127.0.0.1:5000 in a browser. Stop the server with Ctrl+C.

The first run creates `tracker.db` with sample data. Delete `tracker.db` to start again with fresh sample data.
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
| schema.sql | Database tables |
| templates/ | HTML pages |
| static/style.css | Page styling |
| static/fonts/ | Fonts used by the pages, with their licences |
| templates/_icons.html | Icon set used by the pages |
| tests/test_app.py | Automated tests |

## Tools

Python, Flask and SQLite. Fonts: Lexend and Source Sans 3 (SIL Open Font License). Icons: Phosphor Icons
[MIT License](LICENSE). The fonts and icons are stored in the project, so the app also works without internet.
All tools are free and open source, so the project costs 0 yuan.
