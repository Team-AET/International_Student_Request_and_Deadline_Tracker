"""International Student Request & Deadline Tracker.

A small web portal for the School of International Education (SIE). Students submit
requests and follow their status, staff manage all requests from one dashboard, and
both see a warning when a residence permit is close to expiry.
"""
import calendar
import os
import re
import secrets
import sqlite3
import tempfile
from datetime import date, datetime, timedelta
from functools import lru_cache, wraps
from io import BytesIO
from pathlib import Path
from threading import Lock

import click
from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for
from markupsafe import Markup, escape
from werkzeug.security import check_password_hash, generate_password_hash

from reports import REPORTS, export
from services import queue_reminders, register_commands, valid_document
from word_preview import word_text

BASE_DIR = Path(__file__).resolve().parent
REQUEST_TYPES = ["Residence permit renewal", "Study certificate", "Leave or travel approval"]
REQUEST_TYPES += ["Transcript", "Visa support letter", "Scholarship certificate", "Dormitory request",
                  "Passport update", "Internship approval", "Graduation certificate", "Other"]
STATUSES = ["Submitted", "In review", "Approved", "Rejected", "Ready for pickup"]
# A request moves forward one step at a time; Rejected and Ready for pickup are final.
# Saving a comment without changing the status is always allowed.
NEXT_STATUSES = {"Submitted": ["In review"], "In review": ["Approved", "Rejected"],
                 "Approved": ["Ready for pickup"], "Rejected": [], "Ready for pickup": []}
STATUSES += ["Documents required", "Cancelled", "Completed"]
NEXT_STATUSES["In review"].append("Documents required")
NEXT_STATUSES["Ready for pickup"] = ["Completed"]
NEXT_STATUSES.update({"Documents required": [], "Cancelled": [], "Completed": []})
STATUS_ICONS = {"Submitted": "paper-plane-tilt", "In review": "hourglass-medium", "Approved": "check-circle",
                "Rejected": "x-circle", "Ready for pickup": "package"}
STUDENT_GROUPS = {"current": "u.graduated_on IS NULL", "graduated": "u.graduated_on IS NOT NULL", "all": "1 = 1"}
REMINDER_DAYS = 60       # warn early enough to meet the legal deadline below
APPLY_BEFORE_DAYS = 30   # Exit and Entry Administration Law, Article 32
MAX_TEXT = 1000
DOCUMENT_MB = 30
PERMIT_MAX_PAST_DAYS = 365
PERMIT_MAX_FUTURE_DAYS = 5 * 365
MIN_PASSWORD, MAX_PASSWORD = 8, 128
USERNAME_PATTERN = re.compile(r"[a-z0-9._-]{3,30}")
DEMO_PASSWORD = "demo1234"  # sample accounts only, see README
CLOSED_ACCOUNT = "This account is closed because the student has graduated. Please contact the SIE office."

HOSTED_DEMO = os.getenv("VERCEL") == "1" and os.getenv("TRACKER_MODE") != "production"


def signing_key():
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    # All workers of a public demo share a build-specific key outside the CDN.
    keyfile = BASE_DIR / "_demo_session.key"
    if HOSTED_DEMO and keyfile.exists():
        return keyfile.read_bytes()
    return secrets.token_bytes(32)


app = Flask(__name__)
app.config.update(
    HOSTED_DEMO=HOSTED_DEMO,
    PRODUCTION=os.getenv("TRACKER_MODE") == "production",
    SESSION_COOKIE_SECURE=HOSTED_DEMO or os.getenv("TRACKER_MODE") == "production",
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=timedelta(minutes=30),
    MAX_CONTENT_LENGTH=(4 if HOSTED_DEMO else 21) * 1024 * 1024,
    DATABASE=os.environ.get("TRACKER_DB", str(BASE_DIR / "tracker.db")),
    # shortcut: a random key logs everyone out when the server restarts; set SECRET_KEY before real use
    SECRET_KEY=signing_key(),
)
if app.config["PRODUCTION"] and (not os.getenv("SECRET_KEY") or not os.getenv("TRACKER_DB")):
    raise RuntimeError("Production requires a separate TRACKER_DB and SECRET_KEY")
app.jinja_env.globals.update(reminder_days=REMINDER_DAYS, apply_before_days=APPLY_BEFORE_DAYS,
                             min_password=MIN_PASSWORD, max_password=MAX_PASSWORD, max_text=MAX_TEXT)


# ---------- page helpers ----------

@app.template_global()
def icon(name):
    """Icon from templates/_icons.html; decorative, so screen readers skip it."""
    return Markup(f'<svg class="icon" aria-hidden="true" focusable="false"><use href="#i-{name}"></use></svg>')


@app.template_global()
def status_pill(status):
    css = escape(status.lower().replace(" ", "-"))
    return Markup(f'<span class="pill pill-{css}">{icon(STATUS_ICONS.get(status, "clock"))}{escape(status)}</span>')


# ---------- database ----------

@lru_cache(maxsize=1)
def demo_seed():
    """Create the sample database once per worker without reading a local tracker.db."""
    with app.app_context():
        g.db = sqlite3.connect(":memory:")
        g.db.row_factory = sqlite3.Row
        init_db()
        g.db.execute("INSERT INTO users(username,password_hash,full_name,role,is_admin) "
                     "SELECT 'admin',password_hash,'Demo Administrator','staff',1 FROM users WHERE username='staff'")
        g.db.commit()
        return g.db.serialize()


_seed_lock = Lock()


def demo_path():
    folder = Path(tempfile.gettempdir()) / "sie-portal-demo"
    folder.mkdir(exist_ok=True, mode=0o700)
    key = session.get("sandbox")
    if key and re.fullmatch("[0-9a-f]{32}", key):
        existing = folder / (key + ".db")
        if existing.is_file():
            existing.touch()
            return existing
        # On a cold worker only the fixed demo accounts can resume a session.
        # A newly created account could refer to another record in a fresh database.
        if session.get("user_id", 0) > 5:
            session.clear()
            key = None
    cutoff = (datetime.now() - timedelta(minutes=45)).timestamp()
    for old in folder.glob("*.db"):
        try:
            if old.stat().st_mtime < cutoff:
                old.unlink()
        except OSError:
            continue
    if sum(p.stat().st_size for p in folder.glob("*.db") if p.exists()) > 300 * 1024 * 1024:
        abort(503)
    key = key if key and re.fullmatch("[0-9a-f]{32}", key) else secrets.token_hex(16)
    path = folder / (key + ".db")
    with _seed_lock:
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=folder, delete=False) as seed:
                seed.write(demo_seed())
            os.replace(seed.name, path)
    session["sandbox"] = key
    return path


@app.before_request
def prepare_demo():
    if not app.config["HOSTED_DEMO"] and request.endpoint in ("students", "profile", "new_request", "respond"):
        # Four supporting files, multipart overhead and the separate student photo.
        request.max_content_length = (4 * DOCUMENT_MB + 1 + (5 if request.endpoint == "students" else 0)) * 1024**2
    if app.config["HOSTED_DEMO"] and request.endpoint not in (None, "static"):
        g.demo_database = demo_path()


def clear_login():
    sandbox = session.get("sandbox")
    session.clear()
    if sandbox and app.config["HOSTED_DEMO"]:
        session["sandbox"] = sandbox


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(g.get("demo_database", app.config["DATABASE"]))
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
        if app.config["HOSTED_DEMO"]:
            g.db.execute("PRAGMA max_page_count=4096")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def now():
    return datetime.now().isoformat(sep=" ", timespec="minutes")


def init_db():
    """Create the tables and fill them with made-up sample data."""
    db = get_db()
    for table in ("student_photos", "mail_queue", "reminders", "audit", "alerts", "history", "notices", "deadlines", "attempts"):
        db.execute(f"DROP TABLE IF EXISTS {table}")
    db.executescript((BASE_DIR / "schema.sql").read_text(encoding="utf-8"))

    upgrade_db()
    if app.config.get("PRODUCTION"):
        return
    today = date.today()
    users = [
        # username, full name, role, days until the permit expires (None for staff)
        ("staff", "Zhang Lin", "staff", None),
        ("amina", "Amina Yusuf", "student", 25),
        ("carlos", "Carlos Mendes", "student", 50),
        ("sara", "Sara Ahmed", "student", 200),
    ]
    for username, full_name, role, days in users:
        expiry = (today + timedelta(days=days)).isoformat() if days is not None else None
        db.execute(
            "INSERT INTO users (username, password_hash, full_name, role, permit_expiry) VALUES (?, ?, ?, ?, ?)",
            (username, generate_password_hash(DEMO_PASSWORD), full_name, role, expiry),
        )

    ids = {row["username"]: row["id"] for row in db.execute("SELECT id, username FROM users")}
    samples = [
        ("amina", "Residence permit renewal", "My permit expires next month.", "In review",
         "Please bring your passport and two photos."),
        ("amina", "Study certificate", "Needed for my bank account.", "Ready for pickup",
         "Collect it from the SIE office."),
        ("carlos", "Leave or travel approval", "Travelling home from 20 to 28 December.", "Submitted", ""),
        ("sara", "Study certificate", "For a scholarship application.", "Rejected",
         "Duplicate request: your certificate was issued last week."),
    ]
    for username, req_type, note, status, comment in samples:
        db.execute(
            "INSERT INTO requests (student_id, type, note, status, staff_comment, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (ids[username], req_type, note, status, comment, now(), now()),
        )
    seed_history(db)
    db.commit()


def upgrade_db():
    """Add columns that newer versions need, so an older tracker.db keeps its data."""
    db = get_db()
    columns = {row["name"] for row in db.execute("PRAGMA table_info(users)")}
    if "graduated_on" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN graduated_on TEXT")
    if "must_change_password" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")
    if "session_version" not in columns:
        db.execute("ALTER TABLE users ADD COLUMN session_version INTEGER NOT NULL DEFAULT 0")
    for field in ("is_admin", "suspended", "email_enabled"):
        if field not in columns:
            db.execute(f"ALTER TABLE users ADD COLUMN {field} INTEGER NOT NULL DEFAULT 0")
    for field in PROFILE:
        if field not in columns:
            db.execute(f"ALTER TABLE users ADD COLUMN {field} TEXT")
    request_columns = {row["name"] for row in db.execute("PRAGMA table_info(requests)")}
    if request_columns and "email" not in request_columns:
        db.execute("ALTER TABLE requests ADD COLUMN email TEXT")
    db.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY,
            student_id INTEGER REFERENCES users(id),
            request_id INTEGER REFERENCES requests(id),
            category TEXT NOT NULL,
            extension TEXT NOT NULL,
            content BLOB NOT NULL,
            CHECK ((student_id IS NULL) != (request_id IS NULL))
        )
    """)
    db.execute("""CREATE TABLE IF NOT EXISTS student_photos (
        student_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
        extension TEXT NOT NULL, content BLOB NOT NULL
    )""")
    doc_columns = {row["name"] for row in db.execute("PRAGMA table_info(documents)")}
    for key in ("decision", "reason", "uploaded"):
        if key not in doc_columns:
            db.execute(f"ALTER TABLE documents ADD COLUMN {key} TEXT")
    db.execute("""UPDATE documents SET decision='Verified' WHERE decision IS NULL
                  AND (student_id IS NOT NULL OR category='Issued document')""")
    db.executescript((BASE_DIR / "portal.sql").read_text(encoding="utf-8"))
    if request_columns:
        seed_history(db)
    db.commit()


def seed_history(db):
    db.execute("""
        INSERT INTO history(request_id, status, note, actor, created)
        SELECT id, status, staff_comment, 'Previous record', updated_at FROM requests r
        WHERE NOT EXISTS (SELECT 1 FROM history WHERE request_id=r.id)
    """)


PROFILE = {"nationality": "Nationality", "sex": "Sex", "passport_number": "Passport number",
           "phone_number": "Phone number"}
PROFILE.update(student_number="Student ID", email="Email address", birth_date="Date of birth",
               department="Department", major="Major", degree="Degree level", admission_year="Admission year",
               graduation_date="Expected graduation", dormitory="Dormitory / room", passport_expiry="Passport expiry",
               visa_expiry="Visa expiry", insurance_expiry="Insurance expiry")
DOCUMENTS = {"passport": "Passport", "residence_permit": "Residence permit",
             "certificate": "Certificate", "other": "Other file"}
app.jinja_env.globals.update(profile_fields=PROFILE, document_fields=DOCUMENTS,
                             admission_years=lambda: range(date.today().year + 10, 1899, -1))


def read_uploads(categories):
    uploads = []
    for key, label in categories.items():
        files = request.files.getlist(key)
        limit = 4 if key == "supporting_file" else 1
        if len(files) > limit:
            return [], f"Select up to {limit} files for {label}."
        for file in files:
            if not file:
                continue
            ext = Path(file.filename).suffix.lower()
            max_mb = 5 if key in ("photo", "issued") else DOCUMENT_MB
            data = file.read(max_mb * 1024**2 + 1)
            if len(data) > max_mb * 1024**2:
                return [], f"{label} exceeds {max_mb} MB. Choose a smaller file and reselect your attachments."
            valid = (
                (ext in (".doc", ".docx") and key not in ("issued", "photo"))
                or (ext == ".pdf" and data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:])
                or (ext in (".jpg", ".jpeg") and data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"))
                or (ext == ".png" and data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB\x60\x82"))
            )
            if key == "photo" and ext not in (".png", ".jpg", ".jpeg"):
                return [], "Choose a JPG or PNG student photo."
            if not valid or not valid_document(data, ext):
                formats = "PDF, JPG or PNG"
                if key == "photo":
                    formats = "JPG or PNG"
                elif key != "issued":
                    formats += ", or a valid DOC or DOCX"
                return [], f"{label} must be a {formats}. Please reselect your attachments."
            uploads.append((label, ext, data))
    if uploads and app.config["HOSTED_DEMO"]:
        used = get_db().execute("SELECT coalesce(sum(length(content)),0) FROM documents").fetchone()[0]
        used += get_db().execute("SELECT coalesce(sum(length(content)),0) FROM student_photos").fetchone()[0]
        if used + sum(len(data) for _, _, data in uploads) > 12 * 1024 * 1024:
            return [], "This demo has reached its upload limit."
    return uploads, None


def save_uploads(db, uploads, *, student_id=None, request_id=None):
    for label, ext, content in uploads:
        if label == "Student photo":
            save_photo(db, student_id, ext, content)
        else:
            db.execute(
                "INSERT INTO documents (student_id, request_id, category, extension, content, uploaded, decision) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (student_id, request_id, label, ext, content, now(), "Verified" if session["role"] == "staff" else None),
            )


def request_documents(request_id):
    return get_db().execute("SELECT id, category, extension, uploaded, decision, reason FROM documents WHERE request_id = ? ORDER BY id DESC", (request_id,)).fetchall()


# ---------- permit reminders ----------

@app.template_global()
def days_left(expiry, today=None):
    """Days until a permit expires (negative once expired), or None if no date is saved."""
    if not expiry:
        return None
    return (date.fromisoformat(expiry) - (today or date.today())).days


def reminder_text(expiry, today=None):
    """Warning for the student, or None while the permit is not close to expiry."""
    days = days_left(expiry, today)
    if days is None or days > REMINDER_DAYS:
        return None
    if days < 0:
        return f"Your residence permit expired on {expiry}. Contact the SIE office today."
    deadline = date.fromisoformat(expiry) - timedelta(days=APPLY_BEFORE_DAYS)
    if days < APPLY_BEFORE_DAYS:
        return (f"Your residence permit expires on {expiry}. The extension deadline ({deadline}) "
                "has passed, so contact the SIE office today.")
    return f"Your residence permit expires on {expiry}. Apply for an extension by {deadline}."


def permit_date_error(value, today=None):
    try:
        expiry = date.fromisoformat(value)
    except ValueError:
        return "Please enter a valid date."
    today = today or date.today()
    if expiry < today - timedelta(days=PERMIT_MAX_PAST_DAYS) or expiry > today + timedelta(days=PERMIT_MAX_FUTURE_DAYS):
        return "That date looks wrong. Check it against your residence permit."
    return None


# ---------- login and security ----------

def login_required(role=None):
    """Only logged-in users (with this role, if one is given) may open the page."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            user = get_db().execute(
                "SELECT role, is_admin, suspended, graduated_on, must_change_password, session_version FROM users WHERE id = ?", (session["user_id"],)
            ).fetchone()
            if user is None or user["graduated_on"]:  # graduated while logged in: end the session
                session.clear()
                flash(CLOSED_ACCOUNT, "error")
                return redirect(url_for("login"))
            if user["suspended"] or session.get("version", 0) != user["session_version"]:
                session.clear()
                return redirect(url_for("login"))
            if user["must_change_password"] and request.endpoint != "change_password":
                return redirect(url_for("change_password"))
            session["admin"] = bool(user["is_admin"]) and user["role"] == "staff"
            session["role"] = user["role"]
            if role and session["role"] != role:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.before_request
def check_csrf_token():
    """Every form carries a secret token, so other websites cannot submit forms for the user."""
    if request.method == "POST":
        expected = session.get("csrf_token")
        if not expected or not secrets.compare_digest(request.form.get("csrf_token", ""), expected):
            abort(400)


@app.context_processor
def add_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return {"csrf_token": session["csrf_token"]}


@app.route("/login", methods=["GET", "POST"])
def login():
    chosen = request.args.get("role", request.form.get("role"))
    if chosen and chosen not in ("staff", "student"):
        abort(400)
    if request.method == "POST":
        db = get_db()
        db.execute("DELETE FROM attempts WHERE stamp < unixepoch()-300")
        if db.execute("SELECT count(*) FROM attempts WHERE ip=?", (request.remote_addr,)).fetchone()[0] >= 15:
            abort(429)
        identifier = request.form.get("username", "").strip().lower()
        user = db.execute(
            "SELECT * FROM users WHERE username=? OR "
            "(email=? COLLATE NOCASE AND email!='' AND "
            "(SELECT count(*) FROM users WHERE email=? COLLATE NOCASE)=1) OR "
            "(student_number=? COLLATE NOCASE AND student_number!='' AND instr(?, '@')=0) "
            "ORDER BY username=? DESC LIMIT 1", (identifier,) * 6
        ).fetchone()
        if (not user or user["suspended"] or not check_password_hash(user["password_hash"], request.form.get("password", ""))
                or (chosen and chosen != user["role"])):
            db.execute("INSERT INTO attempts VALUES (?,unixepoch())", (request.remote_addr,))
            db.commit()
            flash("Wrong username or password.", "error")
        elif user["graduated_on"]:
            flash(CLOSED_ACCOUNT, "error")
        else:
            clear_login()  # start a fresh session after login
            db.commit()
            session.permanent = True
            session["admin"] = bool(user["is_admin"]) and user["role"] == "staff"
            session.update(version=user["session_version"], user_id=user["id"], role=user["role"], name=user["full_name"])
            return redirect(url_for("home"))
    return render_template("login.html", chosen=chosen)


@app.route("/logout")
def logout():
    clear_login()
    return redirect(url_for("login"))


@app.route("/")
def home():
    if "user_id" not in session:
        return redirect(url_for("login"))
    if session.get("admin"):
        return redirect(url_for("admin"))
    return redirect(url_for("staff_dashboard" if session["role"] == "staff" else "student_home"))


@app.route("/account/password", methods=["GET", "POST"])
@login_required()
def change_password():
    db = get_db()
    user = db.execute(
        "SELECT password_hash, must_change_password FROM users WHERE id = ?", (session["user_id"],)
    ).fetchone()
    if request.method == "POST":
        new_password = request.form.get("new_password", "")
        if not check_password_hash(user["password_hash"], request.form.get("current_password", "")):
            flash("Your current password is not correct.", "error")
        elif not MIN_PASSWORD <= len(new_password) <= MAX_PASSWORD:
            flash(f"The new password needs {MIN_PASSWORD} to {MAX_PASSWORD} characters.", "error")
        elif new_password == request.form.get("current_password", ""):
            flash("Choose a password that is different from your current one.", "error")
        elif new_password != request.form.get("confirm_password", ""):
            flash("The two new passwords do not match.", "error")
        else:
            db.execute("UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
                       (generate_password_hash(new_password), session["user_id"]))
            db.commit()
            flash("Your password was changed.", "success")
            return redirect(url_for("home"))
    return render_template("change_password.html", forced=bool(user["must_change_password"]))


# ---------- student pages ----------

@app.route("/student")
@login_required("student")
def student_home():
    db = get_db()
    me = db.execute("SELECT * FROM users WHERE id = ?", (session["user_id"],)).fetchone()
    my_requests = db.execute(
        "SELECT * FROM requests WHERE student_id = ? ORDER BY created_at DESC, id DESC", (me["id"],)
    ).fetchall()
    expiry = me["permit_expiry"]
    deadline = (date.fromisoformat(expiry) - timedelta(days=APPLY_BEFORE_DAYS)).isoformat() if expiry else None
    return render_template("student_home.html", me=me, requests=my_requests, alert=reminder_text(expiry),
                           days=days_left(expiry), deadline=deadline)


@app.post("/student/permit")
@login_required("student")
def update_permit():
    value = request.form.get("permit_expiry", "")
    error = permit_date_error(value)
    if error:
        flash(error, "error")
    else:
        db = get_db()
        db.execute("UPDATE users SET permit_expiry = ? WHERE id = ?", (value, session["user_id"]))
        db.commit()
        flash("Permit expiry date saved.", "success")
    return redirect(url_for("student_home"))


@app.get("/documents/<int:document_id>")
@login_required()
def download_document(document_id):
    row = get_db().execute(
        "SELECT d.* FROM documents d LEFT JOIN requests r ON r.id = d.request_id "
        "WHERE d.id = ? AND (? = 'staff' OR r.student_id = ?)",
        (document_id, session["role"], session["user_id"]),
    ).fetchone()
    if row is None:
        abort(404)
    ext = row["extension"]
    preview = request.args.get("preview") == "1"
    if preview and ext in (".doc", ".docx"):
        text = word_text(row["content"], ext)
        return render_template("word_preview.html", document=row, text=text)
    types = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    inline = preview and ext in types
    response = send_file(BytesIO(row["content"]), as_attachment=not inline,
                         download_name=row["category"] + ext,
                         mimetype=types[ext] if inline else "application/octet-stream")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.route("/student/requests/new", methods=["GET", "POST"])
@login_required("student")
def new_request():
    if request.method == "POST":
        req_type = request.form.get("type")
        note = request.form.get("note", "").strip()
        email = request.form.get("email", "").strip()
        uploads, error = read_uploads({"supporting_file": "Additional supporting file"})
        if error:
            flash(error, "error")
        elif email and (len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s.]+(?:\.[^@\s.]+)+", email)):
            flash("Enter a valid email address.", "error")
        elif req_type not in REQUEST_TYPES or len(note) > MAX_TEXT:
            flash(f"Please choose a request type and keep the note to {MAX_TEXT} characters or fewer.", "error")
        else:
            db = get_db()
            result = db.execute(
                "INSERT INTO requests (student_id, type, note, status, created_at, updated_at, email) "
                "VALUES (?, ?, ?, 'Submitted', ?, ?, ?)",
                (session["user_id"], req_type, note, now(), now(), email),
            )
            save_uploads(db, uploads, request_id=result.lastrowid)
            record(result.lastrowid, "Submitted", note)
            db.commit()
            flash("Request submitted.", "success")
            return redirect(url_for("student_home"))
    return render_template("new_request.html", types=REQUEST_TYPES)


@app.route("/student/requests/<int:request_id>")
@login_required("student")
def request_detail(request_id):
    row = get_db().execute(
        "SELECT * FROM requests WHERE id = ? AND student_id = ?", (request_id, session["user_id"])
    ).fetchone()
    if row is None:
        abort(404)
    return render_template("request_detail.html", r=row, attachments=request_documents(request_id))


# ---------- staff pages ----------

@app.route("/staff")
@login_required("staff")
def staff_dashboard():
    db = get_db()
    type_filter = request.args.get("type", "")
    status_filter = request.args.get("status", "")
    who = request.args.get("who", "current")
    if who not in STUDENT_GROUPS:
        who = "current"

    sql = ("SELECT r.*, u.full_name, u.graduated_on FROM requests r JOIN users u ON u.id = r.student_id "
           "WHERE " + STUDENT_GROUPS[who])
    params = []
    if type_filter in REQUEST_TYPES:
        sql += " AND r.type = ?"
        params.append(type_filter)
    if status_filter in STATUSES:
        sql += " AND r.status = ?"
        params.append(status_filter)
    all_requests = db.execute(sql + " ORDER BY r.created_at DESC, r.id DESC", params).fetchall()

    counts = {row[0]: row[1] for row in db.execute(
        "SELECT r.status, COUNT(*) FROM requests r JOIN users u ON u.id = r.student_id "
        "WHERE u.graduated_on IS NULL GROUP BY r.status")}

    expiring = []
    students = db.execute(
        "SELECT full_name, permit_expiry FROM users "
        "WHERE role = 'student' AND graduated_on IS NULL AND permit_expiry IS NOT NULL ORDER BY permit_expiry"
    )
    for student in students:
        days = days_left(student["permit_expiry"])
        if days <= REMINDER_DAYS:
            expiring.append({"name": student["full_name"], "expiry": student["permit_expiry"], "days": days})

    return render_template("staff_dashboard.html", requests=all_requests, expiring=expiring, counts=counts,
                           total=sum(counts.values()), types=REQUEST_TYPES, statuses=STATUSES,
                           type_filter=type_filter, status_filter=status_filter, who=who)


def new_student_error(db, form, password):
    """Why the new student cannot be saved, or None when the form is valid."""
    if not form["full_name"] or len(form["full_name"]) > 100:
        return "Please enter the student's full name (up to 100 characters)."
    if not USERNAME_PATTERN.fullmatch(form["username"]):
        return "Usernames need 3 to 30 characters: lowercase letters, numbers, dots, dashes or underscores."
    if db.execute("SELECT 1 FROM users WHERE username = ?", (form["username"],)).fetchone():
        return f"The username {form['username']} is already taken."
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        return f"The starting password needs {MIN_PASSWORD} to {MAX_PASSWORD} characters."
    if form["permit_expiry"]:
        error = permit_date_error(form["permit_expiry"])
        if error is not None:
            return error
    return None


@app.route("/staff/students", methods=["GET", "POST"])
@login_required("staff")
def students():
    db = get_db()
    form = {}
    if request.method == "POST":
        form = {
            "full_name": request.form.get("full_name", "").strip(),
            "username": request.form.get("username", "").strip().lower(),
            "permit_expiry": request.form.get("permit_expiry", "").strip(),
        }
        password = request.form.get("password", "")
        form.update({key: request.form.get(key, "").strip() for key in PROFILE})
        uploads, error = read_uploads({**DOCUMENTS, "photo": "Student photo"})
        error = new_student_error(db, form, password) or error or profile_error(form)
        if any(len(form[key]) > 100 for key in PROFILE):
            error = "Keep each student detail to 100 characters or fewer."
        if error:
            flash(error, "error")
        else:
            result = db.execute(
                "INSERT INTO users (username, password_hash, full_name, role, permit_expiry, must_change_password, "
                "nationality, sex, passport_number, phone_number) "
                "VALUES (?, ?, ?, 'student', ?, 1, ?, ?, ?, ?)",
                (form["username"], generate_password_hash(password), form["full_name"], form["permit_expiry"] or None,
                 form["nationality"], form["sex"], form["passport_number"], form["phone_number"]),
            )
            update_fields(result.lastrowid, form)
            save_uploads(db, uploads, student_id=result.lastrowid)
            db.commit()
            flash(f"{form['full_name']} was added and can now log in as {form['username']}.", "success")
            return redirect(url_for("students"))

    all_students = db.execute(
        "SELECT u.student_number, u.department, u.nationality, u.sex, u.passport_number, u.phone_number, "
        "u.id, u.full_name, u.username, u.permit_expiry, u.graduated_on, COUNT(r.id) AS request_count "
        "FROM users u LEFT JOIN requests r ON r.student_id = u.id "
        "WHERE u.role = 'student' GROUP BY u.id ORDER BY u.full_name"
    ).fetchall()
    query = request.args.get("q", "").strip().casefold()
    if query:
        all_students = [row for row in all_students if any(query in (row[k] or "").casefold()
                        for k in ("full_name", "username", "student_number", "department", "nationality", "passport_number"))]
    documents = {}
    for doc in db.execute("SELECT id, student_id, category, extension FROM documents WHERE student_id IS NOT NULL"):
        documents.setdefault(doc["student_id"], []).append(doc)
    return render_template("students.html", form=form, documents=documents,
                           current=[s for s in all_students if not s["graduated_on"]],
                           graduated=[s for s in all_students if s["graduated_on"]])


def set_graduated(student_id, graduated_on):
    """Close (graduated_on = a date) or reopen (None) a student's account; their requests are kept."""
    db = get_db()
    student = db.execute("SELECT full_name FROM users WHERE id = ? AND role = 'student'", (student_id,)).fetchone()
    if student is None:
        abort(404)
    db.execute("UPDATE users SET graduated_on = ?, session_version=session_version+1 WHERE id = ?", (graduated_on, student_id))
    db.commit()
    if graduated_on:
        flash(f"{student['full_name']} was marked as graduated and can no longer log in.", "success")
    else:
        flash(f"{student['full_name']} was restored and can log in again.", "success")
    return redirect(url_for("students"))


@app.post("/staff/students/<int:student_id>/graduate")
@login_required("staff")
def graduate_student(student_id):
    return set_graduated(student_id, date.today().isoformat())


@app.post("/staff/students/<int:student_id>/restore")
@login_required("staff")
def restore_student(student_id):
    return set_graduated(student_id, None)


@app.route("/staff/requests/<int:request_id>", methods=["GET", "POST"])
@login_required("staff")
def manage_request(request_id):
    db = get_db()
    row = db.execute(
        "SELECT r.*, u.full_name, u.permit_expiry, u.graduated_on FROM requests r "
        "JOIN users u ON u.id = r.student_id WHERE r.id = ?", (request_id,)
    ).fetchone()
    if row is None:
        abort(404)
    if request.method == "POST":
        status = request.form.get("status")
        comment = request.form.get("staff_comment", "").strip()
        current = row["status"]
        files, error = read_uploads({"issued": "Issued document"})
        if error:
            flash(error, "error")
        elif files and status not in ("Approved", "Ready for pickup", "Completed"):
            flash("Approve this request before issuing a document.", "error")
        elif status not in STATUSES or len(comment) > MAX_TEXT:
            flash(f"Please choose a valid status and keep the comment to {MAX_TEXT} characters or fewer.", "error")
        elif status != current and status not in NEXT_STATUSES[current]:
            flash(f"A request that is {current} cannot be changed to {status}.", "error")
        elif status == "Documents required" and not comment:
            flash("Specify the missing documents.", "error")
        elif status == "Rejected" and not comment:
            flash("Please write the reason for rejecting this request in the comment.", "error")
        else:
            changed = db.execute(
                "UPDATE requests SET status = ?, staff_comment = ?, updated_at = ? WHERE id = ? AND status = ?",
                (status, comment, now(), request_id, current),
            )
            if not changed.rowcount:
                abort(409)
            save_uploads(db, files, request_id=request_id)
            record(request_id, status, comment)
            db.commit()
            flash(f"Request #{request_id} updated.", "success")
            return redirect(url_for("staff_dashboard"))
    choices = [row["status"]] + NEXT_STATUSES[row["status"]]  # the current status, then the allowed next steps
    return render_template("manage_request.html", r=row, statuses=choices, attachments=request_documents(request_id))



def profile_error(form, uid=-1):
    if any(len(v) > 100 for v in form.values()):
        return "Keep each field to 100 characters or fewer."
    for key, value in form.items():
        if value and key.endswith(("_expiry", "_date")):
            try:
                date.fromisoformat(value)
            except ValueError:
                return "Enter valid dates."
    if any(key in form and not form[key] for key in ("nationality", "birth_date")):
        return "Nationality and date of birth are required."
    if "sex" in form and form["sex"] not in ("Male", "Female"):
        return "Select Male or Female."
    if "visa_expiry" in form and not form["visa_expiry"]:
        return "Visa expiry is required."
    if form.get("birth_date") and date.fromisoformat(form["birth_date"]) >= date.today():
        return "Date of birth must be in the past."
    email = form.get("email")
    if email and not re.fullmatch(r"[A-Za-z0-9_.+%-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", email):
        return "Enter a valid email address."
    if email and get_db().execute(
        "SELECT 1 FROM users WHERE id!=? AND email=? COLLATE NOCASE", (uid, email)
    ).fetchone():
        return "Email address already in use."
    number = form.get("student_number")
    if number and get_db().execute(
        "SELECT 1 FROM users WHERE id!=? AND (student_number=? COLLATE NOCASE OR username=? COLLATE NOCASE)",
        (uid, number, number),
    ).fetchone():
        return "Student ID already in use."
    if form.get("username") and get_db().execute(
        "SELECT 1 FROM users WHERE student_number=? COLLATE NOCASE", (form["username"],)
    ).fetchone():
        return "Username already taken."


def update_fields(uid, values):
    fields = [key for key in PROFILE if key in values]
    assignments = ", ".join(key + "=?" for key in fields)
    get_db().execute(f"UPDATE users SET {assignments} WHERE id=?", [values[k] for k in fields] + [uid])


def notify(message, uid=None):
    get_db().execute(
        "INSERT INTO alerts(recipient,message,created) SELECT id,?,? FROM users "
        "WHERE id=? OR (? IS NULL AND role='staff')", (message, now(), uid, uid))


def record(rid, status, note):
    db = get_db()
    db.execute("INSERT INTO history(request_id,status,note,actor,created) VALUES(?,?,?,?,?)",
               (rid, status, note, session["name"], now()))
    owner = db.execute("SELECT student_id FROM requests WHERE id=?", (rid,)).fetchone()[0]
    notify(f"REQ-{rid:05} · {status}", owner if session["role"] == "staff" else None)


@app.context_processor
def portal_context():
    uid = session.get("user_id")
    if not uid:
        return {}
    db = get_db()
    if request.endpoint in ("student_home", "staff_dashboard", "updates"):
        queue_reminders(db)
    context = {"unread": db.execute("SELECT count(*) FROM alerts WHERE recipient=? AND seen=0", (uid,)).fetchone()[0]}
    if request.endpoint in ("student_home", "staff_dashboard", "updates"):
        scope = None if session["role"] == "staff" else uid
        context["news"] = db.execute("SELECT * FROM notices WHERE expires>=? OR expires IS NULL ORDER BY id DESC",
                                     (date.today().isoformat(),)).fetchall()
        context["chart"] = db.execute(
            "SELECT status,count(*) AS n FROM requests JOIN users ON users.id=requests.student_id "
            "WHERE graduated_on IS NULL AND (? IS NULL OR student_id=?) GROUP BY status ORDER BY n DESC",
            (scope, scope)).fetchall()
        context["due"] = [item for item in upcoming(scope) if request.endpoint == "updates" or item[2] <= REMINDER_DAYS]
    return context


def upcoming(scope):
    db = get_db()
    items = [(r["due"], r["title"]) for r in db.execute("SELECT * FROM deadlines")]
    for u in db.execute("SELECT * FROM users WHERE role='student' AND graduated_on IS NULL AND (? IS NULL OR id=?)",
                        (scope, scope)):
        for k in ("permit_expiry", "passport_expiry", "visa_expiry", "insurance_expiry"):
            if u[k]:
                items.append((u[k], u["full_name"] + " · " + PROFILE.get(k, "Residence permit")))
    return [(day, label, days_left(day)) for day, label in sorted(items)]


@app.route("/updates", methods=["GET", "POST"])
@login_required()
def updates():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        action = request.form.get("action")
        if action == "read":
            db.execute("UPDATE alerts SET seen=1 WHERE recipient=?", (uid,))
        elif session["role"] == "staff" and action in ("notice", "deadline"):
            title = request.form.get("title", "").strip()
            body = request.form.get("body", "").strip()
            day = request.form.get("day") or None
            if not title or len(title) > 120 or len(body) > 2000:
                abort(400)
            if day and profile_error({"due_date": day}):
                abort(400)
            if action == "deadline":
                if not day:
                    abort(400)
                db.execute("INSERT INTO deadlines(title,due) VALUES(?,?)", (title, day))
            else:
                if not body:
                    abort(400)
                db.execute("INSERT INTO notices(title,body,expires,author,created) VALUES(?,?,?,?,?)",
                           (title, body, day, session["name"], now()))
            db.execute("INSERT INTO alerts(recipient,message,created) SELECT id,?,? FROM users "
                       "WHERE role='student' AND graduated_on IS NULL", (title, now()))
        else:
            abort(403)
        db.commit()
        return redirect(url_for("updates"))
    alerts = db.execute("SELECT * FROM alerts WHERE recipient=? ORDER BY id DESC LIMIT 100", (uid,)).fetchall()
    return render_template("updates.html", alerts=alerts)


def save_photo(db, uid, ext, data):
    db.execute("INSERT OR REPLACE INTO student_photos(student_id,extension,content) VALUES(?,?,?)",
               (uid, ext, data))


@app.route("/profile/<int:uid>/photo", methods=["GET", "POST"])
@login_required()
def student_photo(uid):
    staff = session["role"] == "staff"
    if not staff and uid != session["user_id"]:
        abort(404)
    db = get_db()
    if request.method == "GET":
        photo = db.execute("SELECT * FROM student_photos WHERE student_id=?", (uid,)).fetchone()
        if not photo:
            abort(404)
        mime = "image/png" if photo["extension"] == ".png" else "image/jpeg"
        return send_file(BytesIO(photo["content"]), mimetype=mime)
    if not staff:
        abort(403)
    if not db.execute("SELECT 1 FROM users WHERE id=? AND role='student'", (uid,)).fetchone():
        abort(404)
    if request.form.get("action") == "delete":
        db.execute("DELETE FROM student_photos WHERE student_id=?", (uid,))
    else:
        photos, error = read_uploads({"photo": "Student photo"})
        if error or not photos:
            flash(error or "Choose a student photo.", "error")
            return redirect(url_for("profile", uid=uid))
        save_photo(db, uid, *photos[0][1:])
    db.commit()
    flash("Student photo updated.", "success")
    return redirect(url_for("profile", uid=uid))


@app.route("/profile/<int:uid>", methods=["GET", "POST"])
@login_required()
def profile(uid):
    staff = session["role"] == "staff"
    if not staff and uid != session["user_id"]:
        abort(404)
    db = get_db()
    fields = ", ".join(PROFILE)
    user = db.execute(f"SELECT id,full_name,username,graduated_on,{fields} FROM users WHERE id=? AND role='student'",
                      (uid,)).fetchone()
    if not user:
        abort(404)
    editable = list(PROFILE) if staff else ["phone_number", "email"]
    if request.method == "POST":
        values = {k: request.form[k].strip() for k in editable if k in request.form}
        uploads, error = read_uploads(DOCUMENTS) if staff else ([], None)
        error = error or profile_error(values, uid)
        name = request.form.get("full_name", user["full_name"]).strip() if staff else user["full_name"]
        if not name or len(name) > 100:
            error = "Check the student's name."
        if error:
            flash(error, "error")
        else:
            if staff:
                db.execute("UPDATE users SET full_name=? WHERE id=?", (name, uid))
            if "email" in values and values["email"] != user["email"]:
                db.execute("UPDATE users SET email_enabled=0 WHERE id=?", (uid,))
                cancel_pending(db, uid)
            if values:
                update_fields(uid, values)
            save_uploads(db, uploads, student_id=uid)
            notify("Student profile updated", uid if staff else None)
            db.commit()
            flash("Profile saved.", "success")
            return redirect(url_for("profile", uid=uid))
    docs = db.execute("SELECT id,category,extension,uploaded,decision,reason FROM documents "
                      "WHERE student_id=? ORDER BY id DESC", (uid,)).fetchall()
    rows = db.execute("SELECT id,type,status FROM requests WHERE student_id=? ORDER BY id DESC", (uid,))
    photo = db.execute("SELECT 1 FROM student_photos WHERE student_id=?", (uid,)).fetchone()
    return render_template("profile.html", has_photo=bool(photo), student=user, docs=docs, editable=editable, staff=staff, rows=rows)


@app.route("/staff/reset/<int:uid>", methods=["GET", "POST"])
@login_required("staff")
def reset_student_password(uid):
    db = get_db()
    if request.method == "GET":
        student = db.execute("SELECT id,full_name FROM users WHERE id=? AND role='student' AND graduated_on IS NULL",
                             (uid,)).fetchone()
        if not student:
            abort(404)
        return render_template("reset_student.html", student=student)
    password = request.form.get("temporary", "")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        flash("Temporary password must have 8 to 128 characters.", "error")
    else:
        if not db.execute("UPDATE users SET password_hash=?,must_change_password=1,session_version=session_version+1 "
                          "WHERE id=? AND role='student' AND graduated_on IS NULL",
                          (generate_password_hash(password), uid)).rowcount:
            abort(404)
        db.commit()
        flash("Password reset. The student must change it at next login.", "success")
    return redirect(url_for("profile", uid=uid))


@app.post("/verify/<int:doc>")
@login_required("staff")
def verify(doc):
    db = get_db()
    row = db.execute("""SELECT r.student_id, d.category, d.request_id FROM documents d
                        JOIN requests r ON r.id=d.request_id
                        WHERE d.id=? AND d.category='Additional supporting file'""", (doc,)).fetchone()
    decision = request.form.get("decision")
    reason = request.form.get("reason", "").strip()
    if not row or decision not in ("Verified", "Rejected") or len(reason) > 500:
        abort(400)
    if decision == "Rejected" and not reason:
        flash("Explain why the document was rejected.", "error")
    else:
        db.execute("UPDATE documents SET decision=?,reason=? WHERE id=?", (decision, reason, doc))
        notify(f"{row['category']} · {decision}", row["student_id"])
        db.commit()
    return redirect(url_for("manage_request", request_id=row["request_id"]))


@app.post("/student/respond/<int:rid>")
@login_required("student")
def respond(rid):
    db = get_db()
    row = db.execute("SELECT status FROM requests WHERE id=? AND student_id=?", (rid, session["user_id"])).fetchone()
    if not row:
        abort(404)
    status = row["status"]
    note = request.form.get("note", "").strip()
    if len(note) > MAX_TEXT:
        abort(400)
    uploads = []
    if request.form.get("action") == "cancel" and status in ("Submitted", "Documents required"):
        target = "Cancelled"
    elif status == "Documents required":
        uploads, error = read_uploads({"supporting_file": "Additional supporting file"})
        if error or not uploads:
            flash(error or "Attach the requested file.", "error")
            return redirect(url_for("request_detail", request_id=rid))
        target = "In review"
    else:
        abort(409)
    if not db.execute("UPDATE requests SET status=?,updated_at=? WHERE id=? AND status=?",
                      (target, now(), rid, status)).rowcount:
        abort(409)
    save_uploads(db, uploads, request_id=rid)
    record(rid, target, note)
    db.commit()
    return redirect(url_for("request_detail", request_id=rid))


@app.template_global()
def timeline(rid):
    return get_db().execute("SELECT * FROM history WHERE request_id=? ORDER BY id DESC", (rid,))


@app.get("/staff/report/<kind>")
@login_required("staff")
def report(kind):
    return export(get_db(), kind, request.args.get("format", "csv"))


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(429)
def page_error(error):
    messages = {400: "Check your input and reload the form.",
                403: "Your account cannot access this page.",
                404: "This record is unavailable.",
                409: "The record has changed. Refresh before trying again.",
                413: "Demo limit: 4 MB total." if app.config["HOSTED_DEMO"] else "Submission too large. Supporting documents are limited to 30 MB each.",
                429: "Too many attempts. Try again in five minutes."}
    return render_template("error.html", code=error.code, message=messages[error.code]), error.code


register_commands(app, get_db)
app.jinja_env.globals.update(report_types=REPORTS)


@app.after_request
def protect_and_log(response):
    response.headers.update({
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "same-origin",
        "X-Frame-Options": "DENY",
        "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    })
    if request.endpoint != "static":
        response.headers["Cache-Control"] = "private, no-store"
    if request.method == "POST" or request.endpoint in ("download_document", "report", "profile", "admin"):
        db = get_db()
        # Never commit uncompleted work from the view when writing the audit log.
        db.rollback()
        resource = str(request.view_args or {})[:160]
        db.execute("INSERT INTO audit(created,actor,action,resource,result) VALUES(?,?,?,?,?)",
                   (now(), session.get("user_id"), request.endpoint or "unknown", resource, response.status_code))
        db.commit()
    return response


@app.route("/admin", methods=["GET", "POST"])
@login_required("staff")
def admin():
    if not session["admin"]:
        abort(403)
    db = get_db()
    if request.method == "POST":
        action = request.form.get("action")
        uid = request.form.get("uid", type=int)
        if action == "create":
            name = request.form.get("name", "").strip()
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            error = new_student_error(db, {"full_name": name, "username": username, "permit_expiry": ""}, password)
            email = request.form.get("email", "").strip()
            if error or profile_error({"username": username, "email": email}):
                flash("Check the name, username, email and temporary password.", "error")
            else:
                db.execute("INSERT INTO users(full_name,username,password_hash,role,must_change_password,email) "
                           "VALUES(?,?,?,'staff',1,?)", (name, username, generate_password_hash(password), email))
                flash("Staff account created.", "success")
        else:
            target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not target or uid == session["user_id"]:
                abort(403)
            if action in ("grant", "revoke") and target["role"] == "staff":
                db.execute("UPDATE users SET is_admin=?,session_version=session_version+1 WHERE id=?",
                           (int(action == "grant"), uid))
            elif action in ("suspend", "activate"):
                db.execute("UPDATE users SET suspended=?,session_version=session_version+1 WHERE id=?",
                           (int(action == "suspend"), uid))
            else:
                abort(400)
            db.execute("INSERT INTO audit(created,actor,action,resource,result) VALUES(?,?,?,?,200)",
                       (now(), session["user_id"], action, str(uid)))
        db.commit()
        return redirect(url_for("admin"))
    accounts = db.execute("SELECT id,full_name,username,role,is_admin,suspended FROM users ORDER BY role,full_name")
    logs = db.execute("SELECT a.*,u.username FROM audit a LEFT JOIN users u ON u.id=a.actor ORDER BY a.id DESC LIMIT 200")
    counts = dict(db.execute("SELECT state,count(*) FROM mail_queue GROUP BY state"))
    return render_template("admin.html", accounts=accounts, logs=logs, counts=counts,
                           smtp=bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM")))


def cancel_pending(db, uid):
    db.execute("UPDATE mail_queue SET state='cancelled' WHERE state='pending' AND alert_id IN "
               "(SELECT id FROM alerts WHERE recipient=?)", (uid,))


@app.route("/preferences", methods=["GET", "POST"])
@login_required()
def preferences():
    db = get_db()
    uid = session["user_id"]
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        enabled = int(request.form.get("enabled") == "on")
        error = profile_error({"email": email}, uid)
        if (enabled and not email) or error:
            flash(error or "Enter a valid email address.", "error")
        else:
            old = db.execute("SELECT email FROM users WHERE id=?", (uid,)).fetchone()
            if not enabled or old["email"] != email:
                cancel_pending(db, uid)
            db.execute("UPDATE users SET email=?,email_enabled=? WHERE id=?", (email, enabled, uid))
            db.commit()
            flash("Preferences saved.", "success")
        return redirect(url_for("preferences"))
    me = db.execute("SELECT email,email_enabled FROM users WHERE id=?", (uid,)).fetchone()
    return render_template("preferences.html", me=me)


@app.get("/calendar")
@login_required()
def calendar_view():
    today = date.today()
    try:
        first = date.fromisoformat(request.args.get("month", today.strftime("%Y-%m")) + "-01")
        if not 2 <= first.year <= 9998:
            abort(400)
    except ValueError:
        abort(400)
    scope = session["user_id"] if session["role"] == "student" else None
    events = {}
    for day, title, days in upcoming(scope):
        events.setdefault(day, []).append((title, days))
    weeks = calendar.Calendar().monthdatescalendar(first.year, first.month)
    return render_template("calendar.html", weeks=weeks, first=first, events=events, today=today,
                           prev=(first-timedelta(days=1)).strftime("%Y-%m"),
                           following=(first+timedelta(days=32)).strftime("%Y-%m"))


@app.cli.command("create-admin")
@click.argument("username")
@click.password_option()
def create_admin(username, password):
    """Bootstrap a new, separate administrator locally."""
    db = get_db()
    username = username.lower()
    if not USERNAME_PATTERN.fullmatch(username) or not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise click.ClickException("Invalid username or password length.")
    if db.execute("SELECT 1 FROM users WHERE username=? OR student_number=? COLLATE NOCASE",
                  (username, username)).fetchone():
        raise click.ClickException("Account already exists.")
    db.execute("INSERT INTO users(username,password_hash,full_name,role,is_admin) VALUES(?,?,?,'staff',1)",
               (username, generate_password_hash(password), "Portal Administrator"))
    db.commit()



if __name__ == "__main__":
    with app.app_context():
        if Path(app.config["DATABASE"]).exists():
            upgrade_db()
        else:
            init_db()
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")))
