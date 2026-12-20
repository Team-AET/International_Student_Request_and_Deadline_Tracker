import re
import sqlite3
from datetime import date, timedelta
from io import BytesIO
from zipfile import ZipFile

import pytest
from PIL import Image
from pypdf import PdfWriter

import app as tracker


def sample_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    stream = BytesIO()
    writer.write(stream)
    return stream.getvalue()


@pytest.fixture
def client(tmp_path):
    tracker.app.config.update(DATABASE=str(tmp_path / "test.db"), TESTING=True)
    with tracker.app.app_context():
        tracker.init_db()
    with tracker.app.test_client() as test_client:
        yield test_client


def csrf_token(client, path):
    page = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)


def login(client, username, password=tracker.DEMO_PASSWORD):
    data = {"username": username, "password": password, "csrf_token": csrf_token(client, "/login")}
    return client.post("/login", data=data, follow_redirects=True)


def request_row(request_id):
    with tracker.app.app_context():
        return tracker.get_db().execute(
            "SELECT status, staff_comment FROM requests WHERE id = ?", (request_id,)).fetchone()


def test_reminder_text_follows_the_60_and_30_day_rules():
    today = date(2026, 10, 24)
    assert tracker.reminder_text(None, today) is None
    assert tracker.reminder_text("2027-03-01", today) is None                   # more than 60 days left
    assert "Apply for an extension by 2026-11-23" in tracker.reminder_text("2026-12-23", today)  # exactly 60
    assert "by 2026-10-24" in tracker.reminder_text("2026-11-23", today)        # 30 days left: deadline is today
    assert "has passed" in tracker.reminder_text("2026-11-22", today)           # 29 days left
    assert "expired on 2026-10-01" in tracker.reminder_text("2026-10-01", today)


@pytest.mark.parametrize(
    ("days_left", "expected"),
    [
        pytest.param(61, None, id="61-days"),
        pytest.param(60, "Apply for an extension by", id="60-days"),
        pytest.param(31, "Apply for an extension by", id="31-days"),
        pytest.param(30, "Apply for an extension by", id="30-days"),
        pytest.param(29, "has passed", id="29-days"),
        pytest.param(1, "has passed", id="1-day"),
        pytest.param(0, "has passed", id="0-days"),
        pytest.param(-1, "expired on", id="-1-day"),
    ],
)
def test_fr5_ac4_reminder_text_at_each_boundary(days_left, expected):
    today = date(2026, 10, 24)
    text = tracker.reminder_text((today + timedelta(days=days_left)).isoformat(), today)
    if expected is None:
        assert text is None
    else:
        assert expected in text


def test_fr5_ac4_day_30_deadline_is_today():
    today = date(2026, 10, 24)
    text = tracker.reminder_text((today + timedelta(days=30)).isoformat(), today)
    assert f"by {today.isoformat()}" in text
    assert "has passed" not in text


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        pytest.param((date(2026, 10, 24) - timedelta(days=365)).isoformat(), None, id="past-boundary"),
        pytest.param(date(2026, 10, 24).isoformat(), None, id="today"),
        pytest.param((date(2026, 10, 24) + timedelta(days=5 * 365)).isoformat(), None, id="future-boundary"),
        pytest.param((date(2026, 10, 24) - timedelta(days=366)).isoformat(), "looks wrong", id="too-far-past"),
        pytest.param((date(2026, 10, 24) + timedelta(days=5 * 365 + 1)).isoformat(), "looks wrong",
                     id="too-far-future"),
        pytest.param("not-a-date", "valid date", id="invalid-format"),
        pytest.param("2026-02-30", "valid date", id="invalid-calendar-date"),
    ],
)
def test_fr4_ac2_permit_date_limits(value, expected):
    error = tracker.permit_date_error(value, date(2026, 10, 24))
    if expected is None:
        assert error is None
    else:
        assert expected in error


def test_fr4_ac2_student_permit_update_refuses_bad_dates(client):
    login(client, "carlos")
    carlos_id = student_id("carlos")
    with tracker.app.app_context():
        original_expiry = tracker.get_db().execute(
            "SELECT permit_expiry FROM users WHERE id = ?", (carlos_id,)
        ).fetchone()["permit_expiry"]
    token = csrf_token(client, "/student")

    for value in ("1999-01-01", "2099-01-01"):
        page = client.post("/student/permit", data={"permit_expiry": value, "csrf_token": token},
                           follow_redirects=True).get_data(as_text=True)
        assert "looks wrong" in page
        with tracker.app.app_context():
            saved_expiry = tracker.get_db().execute(
                "SELECT permit_expiry FROM users WHERE id = ?", (carlos_id,)
            ).fetchone()["permit_expiry"]
        assert saved_expiry == original_expiry


def test_fr4_ac2_new_student_with_out_of_range_permit_is_refused(client):
    login(client, "staff")
    page = add_student(client, permit_expiry="1999-01-01")
    assert "looks wrong" in page
    assert student_count() == 3


def test_wrong_password_is_rejected(client):
    page = login(client, "amina", "not-the-password").get_data(as_text=True)
    assert "Wrong username or password" in page


def test_student_submits_a_request_and_sees_it(client):
    login(client, "carlos")
    data = {"type": "Study certificate", "note": "For my bank account",
            "csrf_token": csrf_token(client, "/student/requests/new")}
    client.post("/student/requests/new", data=data)
    page = client.get("/student").get_data(as_text=True)
    assert "For my bank account" in page
    assert "Submitted" in page


def test_student_cannot_open_staff_pages(client):
    login(client, "amina")
    assert client.get("/staff").status_code == 403
    assert client.get("/staff/requests/1").status_code == 403


def test_staff_updates_status_and_comment(client):
    login(client, "staff")
    data = {"status": "Approved", "staff_comment": "Approved, collect on Friday.",
            "csrf_token": csrf_token(client, "/staff/requests/1")}
    client.post("/staff/requests/1", data=data)
    row = request_row(1)
    assert (row["status"], row["staff_comment"]) == ("Approved", "Approved, collect on Friday.")


def test_invalid_status_is_not_saved(client):
    login(client, "staff")
    data = {"status": "Lost", "staff_comment": "", "csrf_token": csrf_token(client, "/staff/requests/1")}
    client.post("/staff/requests/1", data=data)
    assert request_row(1)["status"] == "In review"


def test_dashboard_lists_only_permits_within_60_days(client):
    login(client, "staff")
    page = client.get("/staff").get_data(as_text=True)
    assert "Amina Yusuf" in page and "Carlos Mendes" in page   # 25 and 50 days left
    expiring_section = page.split("All requests")[0]
    assert "Sara Ahmed" not in expiring_section                # 200 days left


def add_student(client, **fields):
    data = {"full_name": "Lina Park", "username": "lina", "password": "welcome123",
            "nationality": "Korean", "sex": "Female", "birth_date": "2002-04-01", "visa_expiry": "2027-09-01"}
    data.update(fields, csrf_token=csrf_token(client, "/staff/students"))
    return client.post("/staff/students", data=data, follow_redirects=True).get_data(as_text=True)


def student_count():
    with tracker.app.app_context():
        return tracker.get_db().execute("SELECT COUNT(*) FROM users WHERE role = 'student'").fetchone()[0]


def test_staff_adds_a_student_who_can_then_log_in(client):
    login(client, "staff")
    assert "Lina Park was added" in add_student(client)
    client.get("/logout")
    page = login(client, "lina", "welcome123").get_data(as_text=True)
    assert "Please choose your own password" in page
    assert "Welcome, Lina" in change_password_as(client, "welcome123", "newpass456", "newpass456")


def test_fr1_ac6_new_student_must_change_password_before_any_other_page(client):
    login(client, "staff")
    add_student(client)
    client.get("/logout")
    login(client, "lina", "welcome123")

    for path in ("/student", "/student/requests/new"):
        response = client.get(path)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/account/password")

    change_password_as(client, "welcome123", "newpass456", "newpass456")
    assert client.get("/student").status_code == 200


def test_invalid_new_students_are_refused(client):
    login(client, "staff")
    assert "already taken" in add_student(client, username="amina")
    assert "8 to 128 characters" in add_student(client, username="newone", password="short")
    assert "Usernames need" in add_student(client, username="Bad Name!")
    assert student_count() == 3


def test_students_cannot_open_the_students_page(client):
    login(client, "amina")
    assert client.get("/staff/students").status_code == 403


def change_password_as(client, current, new, repeat):
    data = {"current_password": current, "new_password": new, "confirm_password": repeat,
            "csrf_token": csrf_token(client, "/account/password")}
    return client.post("/account/password", data=data, follow_redirects=True).get_data(as_text=True)


def test_student_changes_password(client):
    login(client, "carlos")

    assert "not correct" in change_password_as(client, "not-the-password", "newpass123", "newpass123")
    assert "do not match" in change_password_as(client, tracker.DEMO_PASSWORD, "newpass123", "different123")
    assert "was changed" in change_password_as(client, tracker.DEMO_PASSWORD, "newpass123", "newpass123")
    client.get("/logout")
    assert "Wrong username or password" in login(client, "carlos").get_data(as_text=True)
    assert "Welcome, Carlos" in login(client, "carlos", "newpass123").get_data(as_text=True)


def test_fr1_ac4_new_password_must_differ_from_current(client):
    login(client, "carlos")
    page = change_password_as(
        client, tracker.DEMO_PASSWORD, tracker.DEMO_PASSWORD, tracker.DEMO_PASSWORD
    )
    assert "different from your current one" in page
    client.get("/logout")
    assert "Welcome, Carlos" in login(client, "carlos", tracker.DEMO_PASSWORD).get_data(as_text=True)


def test_form_without_csrf_token_is_refused(client):
    response = client.post("/login", data={"username": "amina", "password": tracker.DEMO_PASSWORD})
    assert response.status_code == 400


def student_id(username):
    with tracker.app.app_context():
        return tracker.get_db().execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()["id"]


def staff_post(client, path):
    data = {"csrf_token": csrf_token(client, "/staff/students")}
    return client.post(path, data=data, follow_redirects=True).get_data(as_text=True)


def test_graduated_student_cannot_log_in_until_restored(client):
    login(client, "staff")
    assert "marked as graduated" in staff_post(client, f"/staff/students/{student_id('carlos')}/graduate")
    client.get("/logout")
    assert "has graduated" in login(client, "carlos").get_data(as_text=True)

    login(client, "staff")
    assert "was restored" in staff_post(client, f"/staff/students/{student_id('carlos')}/restore")
    client.get("/logout")
    assert "Welcome, Carlos" in login(client, "carlos").get_data(as_text=True)


def test_graduation_ends_a_student_session_that_is_already_open(client):
    login(client, "carlos")
    with tracker.app.test_client() as staff:
        login(staff, "staff")
        staff_post(staff, f"/staff/students/{student_id('carlos')}/graduate")
    assert "has graduated" in client.get("/student", follow_redirects=True).get_data(as_text=True)


def test_graduates_leave_active_lists_but_keep_their_requests(client):
    login(client, "staff")
    staff_post(client, f"/staff/students/{student_id('amina')}/graduate")

    dashboard = client.get("/staff").get_data(as_text=True)
    assert "Amina Yusuf" not in dashboard            # no permit warning, no rows among current requests
    history = client.get("/staff?who=graduated").get_data(as_text=True)
    assert "Residence permit renewal" in history and "Graduated" in history

    students_page = client.get("/staff/students").get_data(as_text=True)
    current_part, graduated_part = students_page.split("Graduated students</h2>")
    assert "Amina Yusuf" not in current_part
    assert "Amina Yusuf" in graduated_part


def test_old_database_gets_the_new_columns(tmp_path):
    old_db = tmp_path / "old.db"
    with sqlite3.connect(old_db) as db:
        db.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, username TEXT, password_hash TEXT, "
                   "full_name TEXT, role TEXT, permit_expiry TEXT)")
    tracker.app.config.update(DATABASE=str(old_db))
    with tracker.app.app_context():
        tracker.upgrade_db()
        columns = {row["name"] for row in tracker.get_db().execute("PRAGMA table_info(users)")}
    assert "graduated_on" in columns
    assert "must_change_password" in columns


def staff_update(client, request_id, status, comment=""):
    data = {"status": status, "staff_comment": comment,
            "csrf_token": csrf_token(client, f"/staff/requests/{request_id}")}
    return client.post(f"/staff/requests/{request_id}", data=data, follow_redirects=True).get_data(as_text=True)


def test_request_moves_forward_one_step_at_a_time(client):
    login(client, "staff")                                   # request 3 starts as Submitted
    assert "cannot be changed to Approved" in staff_update(client, 3, "Approved")
    assert request_row(3)["status"] == "Submitted"
    staff_update(client, 3, "In review")
    staff_update(client, 3, "Approved", "Collect on Friday.")
    staff_update(client, 3, "Ready for pickup")
    assert request_row(3)["status"] == "Ready for pickup"


def test_rejecting_needs_a_reason(client):
    login(client, "staff")                                   # request 1 is In review
    assert "reason for rejecting" in staff_update(client, 1, "Rejected", "")
    assert request_row(1)["status"] == "In review"
    staff_update(client, 1, "Rejected", "Passport page is missing.")
    row = request_row(1)
    assert (row["status"], row["staff_comment"]) == ("Rejected", "Passport page is missing.")


def test_final_statuses_cannot_be_changed_but_comments_can(client):
    login(client, "staff")                                   # 4 is Rejected, 2 is Ready for pickup
    assert "cannot be changed" in staff_update(client, 4, "Approved")
    assert "cannot be changed" in staff_update(client, 2, "In review")
    assert request_row(4)["status"] == "Rejected" and request_row(2)["status"] == "Ready for pickup"
    staff_update(client, 2, "Ready for pickup", "Office is closed on Monday.")
    assert request_row(2)["staff_comment"] == "Office is closed on Monday."


def test_comment_only_update_keeps_the_status(client):
    login(client, "staff")
    staff_update(client, 3, "Submitted", "Please send your travel dates.")
    row = request_row(3)
    assert (row["status"], row["staff_comment"]) == ("Submitted", "Please send your travel dates.")


def test_staff_form_offers_only_allowed_statuses(client):
    login(client, "staff")                                   # request 3 is Submitted
    form = client.get("/staff/requests/3").get_data(as_text=True).split('id="status"')[1].split("</select>")[0]
    assert "In review" in form and "Submitted" in form
    assert "Approved" not in form and "Ready for pickup" not in form


def submit_request(client, username, req_type, note):
    login(client, username)
    data = {"type": req_type, "note": note, "csrf_token": csrf_token(client, "/student/requests/new")}
    client.post("/student/requests/new", data=data)
    user_id = student_id(username)
    with tracker.app.app_context():
        return tracker.get_db().execute(
            "SELECT id FROM requests WHERE student_id = ? ORDER BY id DESC LIMIT 1", (user_id,)
        ).fetchone()["id"]


def test_fr3_ac2_request_detail_shows_status_staff_comment_and_timestamps(client):
    request_id = submit_request(client, "carlos", "Study certificate", "For my bank account")
    client.get("/logout")
    login(client, "staff")
    staff_update(client, request_id, "In review", "Please bring your student card.")
    client.get("/logout")
    login(client, "carlos")
    with tracker.app.app_context():
        row = tracker.get_db().execute(
            "SELECT created_at, updated_at FROM requests WHERE id = ?", (request_id,)
        ).fetchone()

    page = client.get(f"/student/requests/{request_id}").get_data(as_text=True)
    assert "In review" in page
    assert "Please bring your student card." in page
    assert row["created_at"] in page
    assert row["updated_at"] in page
    assert "No comment yet" not in page


def test_fr3_ac2_request_detail_without_staff_comment_says_no_comment_yet(client):
    request_id = submit_request(client, "carlos", "Study certificate", "For my bank account")
    page = client.get(f"/student/requests/{request_id}").get_data(as_text=True)
    assert "Study certificate" in page
    assert "For my bank account" in page
    assert "No comment yet" in page


def test_fr3_ac3_another_students_request_returns_404(client):
    carlos_id = student_id("carlos")
    with tracker.app.app_context():
        request_id = tracker.get_db().execute(
            "SELECT id FROM requests WHERE student_id = ? ORDER BY id LIMIT 1", (carlos_id,)
        ).fetchone()["id"]

    login(client, "amina")
    assert client.get(f"/student/requests/{request_id}").status_code == 404


def test_fr3_ac3_missing_request_returns_404(client):
    login(client, "carlos")
    assert client.get("/student/requests/999999").status_code == 404


def test_fr2_ac2_note_limit_is_1000_characters(client):
    login(client, "carlos")
    carlos_id = student_id("carlos")
    with tracker.app.app_context():
        initial_count = tracker.get_db().execute(
            "SELECT COUNT(*) FROM requests WHERE student_id = ?", (carlos_id,)
        ).fetchone()[0]

    client.post("/student/requests/new", data={
        "type": "Study certificate", "note": "a" * 1000,
        "csrf_token": csrf_token(client, "/student/requests/new"),
    }, follow_redirects=True)
    with tracker.app.app_context():
        saved_count = tracker.get_db().execute(
            "SELECT COUNT(*) FROM requests WHERE student_id = ?", (carlos_id,)
        ).fetchone()[0]
    assert saved_count == initial_count + 1

    page = client.post("/student/requests/new", data={
        "type": "Study certificate", "note": "a" * 1001,
        "csrf_token": csrf_token(client, "/student/requests/new"),
    }, follow_redirects=True).get_data(as_text=True)
    assert "1000 characters or fewer" in page
    with tracker.app.app_context():
        assert tracker.get_db().execute(
            "SELECT COUNT(*) FROM requests WHERE student_id = ?", (carlos_id,)
        ).fetchone()[0] == saved_count


def test_br4_comment_limit_is_1000_characters(client):
    login(client, "staff")
    comment = "b" * 1000
    staff_update(client, 3, "Submitted", comment)
    assert request_row(3)["staff_comment"] == comment

    page = staff_update(client, 3, "Submitted", "b" * 1001)
    assert "1000 characters or fewer" in page
    assert request_row(3)["staff_comment"] == comment


def test_text_limit_reaches_both_forms(client):
    login(client, "carlos")
    assert 'maxlength="1000"' in client.get("/student/requests/new").get_data(as_text=True)
    client.get("/logout")
    login(client, "staff")
    assert 'maxlength="1000"' in client.get("/staff/requests/3").get_data(as_text=True)


def test_staff_documents_are_private(client):
    login(client, "staff")
    pdf = sample_pdf()
    files = {key: (BytesIO(pdf), "scan.pdf") for key in tracker.DOCUMENTS}
    page = add_student(client, nationality="Bangladeshi", sex="Female", passport_number="AB123",
                       phone_number="+88012345", **files)
    assert all(value in page for value in ("Bangladeshi", "Female", "••••123", "+88012345"))
    assert "AB123" not in page
    assert b"AB123" in client.get(f"/profile/{student_id('lina')}").data
    for index in range(1, 5):
        assert client.get(f"/documents/{index}").data == pdf
    login(client, "amina")
    assert client.get("/documents/1").status_code == 404


def test_request_evidence_access(client):
    login(client, "amina")
    path = "/student/requests/new"
    data = {"type": "Study certificate", "email": "amina@example.org", "csrf_token": csrf_token(client, path)}
    pdf = sample_pdf()
    assert client.post(path, data={**data, "supporting_file": (BytesIO(pdf), "proof.pdf")}).status_code == 302
    assert b"amina@example.org" in client.get("/student/requests/5").data
    assert client.get("/documents/1").data == pdf
    login(client, "sara")
    assert client.get("/documents/1").status_code == 404
    login(client, "staff")
    assert b"amina@example.org" in client.get("/staff/requests/5").data
    assert client.get("/documents/1").data == pdf


def test_invalid_document_prevents_creation(client):
    login(client, "staff")
    count = student_count()
    assert "PDF, JPG or PNG" in add_student(client, passport=(BytesIO(b"invalid"), "fake.png"))
    assert student_count() == count


def test_role_and_profile_permissions(client):
    token = csrf_token(client, "/login?role=staff")
    data = {"username": "amina", "password": tracker.DEMO_PASSWORD, "csrf_token": token, "role": "staff"}
    assert b"Wrong username" in client.post("/login?role=staff", data=data).data
    login(client, "staff")
    uid = student_id("amina")
    path = f"/profile/{uid}"
    client.post(path, data={"csrf_token": csrf_token(client, path), "student_number": "ZZ123", "major": "Physics"})
    assert b"ZZ123" in client.get("/staff/students?q=ZZ123").data
    assert b"ZZ123" in client.get("/staff/report/students").data
    assert b"Welcome, Amina" in login(client, "ZZ123").data
    client.post(path, data={"csrf_token": csrf_token(client, path), "major": "Fake", "phone_number": "12345"})
    page = client.get(path).data
    assert b"Physics" in page and b"12345" in page
    assert client.get("/staff/report/requests").status_code == 403
    assert client.get(f"/profile/{student_id('sara')}").status_code == 404


def test_document_cycle_and_alerts(client):
    login(client, "staff")
    staff_update(client, 1, "Documents required", "Attach proof")
    token = csrf_token(client, "/updates")
    client.post("/updates", data={"csrf_token": token, "action": "notice", "title": "Office hours", "body": "Open Monday"})
    login(client, "amina")
    assert b"Open Monday" in client.get("/updates").data
    path = "/student/requests/1"
    assert b"Attach proof" in client.get(path).data
    data = {"csrf_token": csrf_token(client, path), "supporting_file": (BytesIO(sample_pdf()), "proof.pdf")}
    assert client.post("/student/respond/1", data=data).status_code == 302
    assert request_row(1)["status"] == "In review"
    assert b"Attach proof" in client.get(path).data
    assert client.post("/updates", data={"csrf_token": data["csrf_token"], "action": "notice"}).status_code == 403


def test_verification_and_migration(client):
    login(client, "staff")
    add_student(client, passport=(BytesIO(sample_pdf()), "a.pdf"))
    path = f"/profile/{student_id('lina')}"
    data = {"csrf_token": csrf_token(client, path), "decision": "Verified"}
    page = client.get(path).data
    assert b"Verified" in page and b"Pending verification" not in page
    assert b'type="password"' not in page and b'password_hash' not in page
    assert client.post("/verify/1", data=data).status_code == 400
    with tracker.app.app_context():
        tracker.upgrade_db()
        tracker.upgrade_db()
        assert tracker.get_db().execute("SELECT COUNT(*) FROM history").fetchone()[0] == 4


def test_staff_reset_forces_new_password(client):
    login(client, "staff")
    uid = student_id("amina")
    data = {"csrf_token": csrf_token(client, f"/profile/{uid}"), "temporary": "anotherpass"}
    assert client.post(f"/staff/reset/{uid}", data=data).status_code == 302
    assert b"Please choose your own password" in login(client, "amina", "anotherpass").data


def test_multiple_files_and_issued_document(client):
    login(client, "amina")
    path = "/student/requests/new"
    files = [(BytesIO(sample_pdf()), "proof.pdf") for _ in range(2)]
    data = {"type": "Transcript", "csrf_token": csrf_token(client, path), "supporting_file": files}
    assert client.post(path, data=data).status_code == 302
    page = client.get("/student/requests/5").data
    assert page.count(b"Download PDF") == page.count(b"Pending verification") == 2
    login(client, "staff")
    review = {"csrf_token": csrf_token(client, "/staff/requests/5"), "decision": "Verified"}
    page = client.post("/verify/1", data=review, follow_redirects=True).data
    assert page.count(b"Pending verification") == 1 and b"Verified" in page
    path = "/staff/requests/1"
    data = {"csrf_token": csrf_token(client, path), "status": "Approved",
            "issued": (BytesIO(sample_pdf()), "issued.pdf")}
    assert client.post(path, data=data).status_code == 302
    login(client, "amina")
    page = client.get("/student/requests/1").data
    assert b"Issued document" in page and b"Pending verification" not in page


def test_administration_and_suspension(client):
    login(client, "staff")
    assert client.get("/admin").status_code == 403
    runner = tracker.app.test_cli_runner()
    result = runner.invoke(args=["create-admin", "rootadmin"], input="staff-pass123\nstaff-pass123\n")
    assert result.exit_code == 0, result.output
    assert b"Activity log" in login(client, "rootadmin", "staff-pass123").data
    admin_page = client.get("/admin").data
    assert b'id="lang"' not in admin_page and b'id="theme"' not in admin_page
    token = csrf_token(client, "/admin")
    data = {"csrf_token": token, "action": "create", "name": "New Staff", "username": "newstaff",
            "password": "staff-pass123"}
    assert b"New Staff" in client.post("/admin", data=data, follow_redirects=True).data
    data.update(action="suspend", uid=student_id("amina"))
    assert client.post("/admin", data=data).status_code == 302
    client.get("/logout")
    assert b"Wrong username" in login(client, "amina").data
    login(client, "sara")
    assert client.get("/admin").status_code == 403


def test_calendar_scope_and_headers(client):
    login(client, "amina")
    month = (date.today()+timedelta(days=50)).strftime("%Y-%m")
    page = client.get("/calendar?month="+month)
    assert page.status_code == 200 and b"Carlos Mendes" not in page.data
    assert "no-store" in page.headers["Cache-Control"]
    assert "frame-ancestors" in page.headers["Content-Security-Policy"]
    assert client.get("/calendar?month=bad").status_code == 400
    login(client, "staff")
    assert b"Carlos Mendes" in client.get("/calendar?month="+month).data


def test_report_formats(client):
    from openpyxl import load_workbook
    from pypdf import PdfReader

    login(client, "staff")
    for kind in tracker.REPORTS:
        path = "/staff/report/" + kind
        assert client.get(path).data.startswith(b"\xef\xbb\xbf")
        assert load_workbook(BytesIO(client.get(path+"?format=xlsx").data)).active.max_row >= 1
        assert len(PdfReader(BytesIO(client.get(path+"?format=pdf").data)).pages) >= 1
    assert client.get("/staff/report/students?format=html").status_code == 404


def test_opt_in_email_and_reminder_deduplication(client):
    from unittest.mock import patch

    import services

    login(client, "amina")
    data = {"csrf_token": csrf_token(client, "/preferences"), "email": "student@example.org", "enabled": "on"}
    assert client.post("/preferences", data=data).status_code == 302
    with tracker.app.app_context():
        db = tracker.get_db()
        assert services.queue_reminders(db) == 0
        tracker.notify("Private update", student_id("amina"))
        db.commit()
        assert services.send_pending(db, {}) == 0
        with patch("services.smtplib.SMTP") as smtp:
            config = {"SMTP_FROM": "office@example.org", "SMTP_HOST": "example.org"}
            assert services.send_pending(db, config) == 1
            assert services.send_pending(db, config) == 0
            server = smtp.return_value.__enter__.return_value
            server.starttls.assert_called_once()
            message = server.send_message.call_args.args[0]
            assert message["To"] == "student@example.org" and "Private update" not in message.get_content()


def test_backup_and_restore(client, tmp_path):
    runner = tracker.app.test_cli_runner()
    backup = str(tmp_path / "backup.db")
    restored = str(tmp_path / "restored.db")
    assert runner.invoke(args=["backup", backup]).exit_code == 0
    assert runner.invoke(args=["restore", backup, restored]).exit_code == 0
    assert runner.invoke(args=["restore", backup, restored]).exit_code != 0
    with sqlite3.connect(restored) as db:
        assert db.execute("SELECT COUNT(*) FROM requests").fetchone()[0] == 4


def test_invalid_file_with_matching_signature(client):
    login(client, "staff")
    page = add_student(client, passport=(BytesIO(b"%PDF-1.4\n%%EOF"), "fake.pdf"))
    assert "PDF, JPG or PNG" in page
    assert student_count() == 3


def test_hosted_demo_isolates_sessions_and_keeps_role_switches(monkeypatch, tmp_path):
    monkeypatch.setitem(tracker.app.config, "HOSTED_DEMO", True)
    monkeypatch.setattr(tracker.tempfile, "gettempdir", lambda: str(tmp_path))
    first = tracker.app.test_client()
    second = tracker.app.test_client()
    assert b"Temporary demo" in first.get("/login").data
    assert b"Administration" in login(first, "admin").data
    assert "Lina Park was added" in add_student(first)
    first.get("/logout")
    login(first, "staff")
    assert b"Lina Park" in first.get("/staff/students").data
    login(second, "staff")
    assert b"Lina Park" not in second.get("/staff/students").data


def test_demo_login_survives_worker_change(tmp_path, monkeypatch):
    for worker in ("first", "second", "third"):
        (tmp_path / worker).mkdir()
    monkeypatch.setitem(tracker.app.config, "HOSTED_DEMO", True)
    monkeypatch.setattr(tracker.tempfile, "gettempdir", lambda: str(tmp_path / "first"))
    browser = tracker.app.test_client()
    token = csrf_token(browser, "/login?role=student")
    monkeypatch.setattr(tracker.tempfile, "gettempdir", lambda: str(tmp_path / "second"))
    payload = {"username": "amina", "password": tracker.DEMO_PASSWORD, "csrf_token": token}
    assert browser.post("/login?role=student", data=payload).status_code == 302
    monkeypatch.setattr(tracker.tempfile, "gettempdir", lambda: str(tmp_path / "third"))
    assert b"Welcome, Amina" in browser.get("/student").data


def test_email_login_and_student_fields(client):
    login(client, "staff")
    page = client.get("/staff/students").data
    assert b'id="lang"' not in page and b'id="theme"' not in page
    assert b'name="visa_expiry"' in page and b'name="permit_expiry"' not in page
    assert "Nationality and date of birth are required" in add_student(client, nationality=" ")
    assert "Nationality and date of birth are required" in add_student(client, birth_date="")
    assert "Select Male or Female" in add_student(client, sex="")
    assert "Select Male or Female" in add_student(client, sex="invalid")
    assert "Visa expiry is required" in add_student(client, visa_expiry="")
    assert b'<select id="sex" name="sex" required>' in page
    assert b"Software Project Management prototype" not in page
    assert student_count() == 3
    client.post("/preferences", data={"email": "office@example.org", "csrf_token": csrf_token(client, "/preferences")})
    assert b"Dashboard" in login(client, "Office@example.org").data
    assert "already in use" in add_student(client, email="OFFICE@example.org")
    assert "Lina Park was added" in add_student(client, email="lina@example.org")
    assert b"Please choose your own password" in login(client, "LINA@example.org", "welcome123").data


def test_photo_permissions_and_replacement(client):
    def image(color):
        data = BytesIO()
        Image.new("RGB", (5, 5), color).save(data, "PNG")
        return data.getvalue()

    login(client, "staff")
    add_student(client, photo=(BytesIO(image("red")), "photo.png"))
    path = f"/profile/{student_id('lina')}"
    photo = path + "/photo"
    assert client.get(photo).data == image("red")
    token = csrf_token(client, path)
    client.post(photo, data={"photo": (BytesIO(image("blue")), "new.png"), "csrf_token": token})
    assert client.get(photo).data == image("blue")
    client.post(photo, data={"action": "delete", "csrf_token": token})
    assert client.get(photo).status_code == 404
    login(client, "amina")
    assert client.get(photo).status_code == 404
    own = f"/profile/{student_id('amina')}"
    assert client.post(own + "/photo", data={"action": "delete", "csrf_token": csrf_token(client, own)}).status_code == 403


def test_word_and_pdf_preview(client):
    login(client, "amina")
    path = "/student/requests/new"
    doc = BytesIO()
    with ZipFile(doc, "w") as archive:
        archive.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                         '<w:body><w:p><w:r><w:t>Proof &amp; details</w:t></w:r></w:p></w:body></w:document>')
    data = {"type": "Study certificate", "csrf_token": csrf_token(client, path),
            "supporting_file": [(BytesIO(doc.getvalue()), "proof.docx"), (BytesIO(sample_pdf()), "proof.pdf")]}
    assert client.post(path, data=data).status_code == 302
    assert b"Proof &amp; details" in client.get("/documents/1?preview=1").data
    assert client.get("/documents/1").data == doc.getvalue()
    assert client.get("/documents/2?preview=1").headers["Content-Disposition"].startswith("inline")
    login(client, "sara")
    assert client.get("/documents/1?preview=1").status_code == 404
    login(client, "staff")
    assert b"Proof &amp; details" in client.get("/documents/1?preview=1").data
    assert not tracker.valid_document(b"fake", ".doc")
    assert not tracker.valid_document(b"fake", ".docx")


def test_supporting_document_size_boundary(client):
    login(client, "amina")
    path = "/student/requests/new"
    data = {"type": "Transcript", "csrf_token": csrf_token(client, path)}
    pdf = sample_pdf()
    limit = 30 * 1024**2
    for size in (limit + 1, limit):
        padded = pdf.replace(b"%%EOF", b" " * (size - len(pdf)) + b"%%EOF")
        result = client.post(path, data={**data, "supporting_file": (BytesIO(padded), "proof.pdf")})
        if size > limit:
            assert b"exceeds 30 MB" in result.data
        else:
            assert result.status_code == 302


def test_student_profile_keeps_password_link_without_credentials(client):
    login(client, "staff")
    path = f"/profile/{student_id('amina')}"
    client.post(path, data={"csrf_token": csrf_token(client, path), "student_number": "ZZ123"})
    assert b'Username <span translate="no">amina</span></p>' in client.get(path).data
    assert b"/account/password" in login(client, "amina").data
    page = client.get(path).data
    assert b"amina" in page and page.count(b"ZZ123") == 1
    assert b'href="/account/password"' in page
    assert b'type="password"' not in page and b"password_hash" not in page
    assert tracker.DEMO_PASSWORD.encode() not in page
    assert b'Username <span translate="no">amina</span></p>' in page


def test_admin_date_controls(client):
    with tracker.app.app_context():
        db = tracker.get_db()
        db.execute("UPDATE users SET is_admin=1 WHERE username='staff'")
        db.commit()
    login(client, "staff")
    path = f"/profile/{student_id('amina')}"
    for url in ("/staff/students", path, "/updates", "/calendar"):
        page = client.get(url).data
        assert b"data-date-pickers" in page
        if url == "/calendar":
            assert b'type="month"' in page
        elif url == "/updates":
            assert page.count(b'type="date"') == 2
        else:
            assert page.count(b'type="date"') == 5
            assert b'<select name="admission_year"' in page
    client.post(path, data={"csrf_token": csrf_token(client, path), "admission_year": "2024"})
    assert b'<option value="2024" selected>' in client.get(path).data
