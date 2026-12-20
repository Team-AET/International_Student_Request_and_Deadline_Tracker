"""Document checks, reminders and local portal maintenance."""
import os
import smtplib
import sqlite3
import ssl
from datetime import date
from email.message import EmailMessage
from io import BytesIO
from pathlib import Path

import click
from PIL import Image
from pypdf import PdfReader

from word_preview import word_text


def valid_document(data, ext):
    try:
        if ext in (".doc", ".docx"):
            word_text(data, ext)
            return True
        if ext == ".pdf":
            pdf = PdfReader(BytesIO(data), strict=True)
            if pdf.is_encrypted or not pdf.pages:
                return False
            root = pdf.root_object
            names = root.get("/Names", {})
            return (not any(k in root for k in ("/OpenAction", "/AA"))
                    and not any(k in names for k in ("/JavaScript", "/EmbeddedFiles")))
        with Image.open(BytesIO(data), formats=["PNG", "JPEG"]) as image:
            if image.format != ("PNG" if ext == ".png" else "JPEG") or image.width * image.height > 20000000:
                return False
            image.verify()
        with Image.open(BytesIO(data)) as image:
            image.load()
        return True
    except Exception:  # noqa: BLE001
        # Both parsers raise a variety of errors for malformed user input.
        return False


def queue_reminders(db, today=None):
    today = today or date.today()
    count = 0
    for user in db.execute("SELECT * FROM users WHERE role='student' AND suspended=0 AND graduated_on IS NULL"):
        for field in ("permit_expiry", "passport_expiry", "visa_expiry", "insurance_expiry"):
            due = user[field]
            if not due:
                continue
            days = (date.fromisoformat(due) - today).days
            if days > 60:
                continue
            milestone = next(n for n in (-1, 0, 7, 30, 60) if days <= n)
            if db.execute("INSERT OR IGNORE INTO reminders VALUES (?,?,?,?)",
                          (user["id"], field, due, milestone)).rowcount:
                db.execute("INSERT INTO alerts(recipient,message,created) VALUES(?,?,datetime('now','localtime'))",
                           (user["id"], f"{field.replace('_', ' ').capitalize()} · {due}"))
                count += 1
    db.commit()
    return count


def send_pending(db, config):
    host, sender = config.get("SMTP_HOST"), config.get("SMTP_FROM")
    if not host or not sender:
        return 0
    count = 0
    jobs = db.execute("""SELECT q.alert_id,u.email FROM mail_queue q JOIN alerts a ON a.id=q.alert_id
        JOIN users u ON u.id=a.recipient WHERE q.state='pending' AND u.email_enabled=1 AND u.email!=''
        AND u.suspended=0 AND u.graduated_on IS NULL ORDER BY q.alert_id LIMIT 100""").fetchall()
    for job in jobs:
        key = (job["alert_id"],)
        if not db.execute("UPDATE mail_queue SET state='sending',updated=datetime('now'),attempts=attempts+1 "
                          "WHERE alert_id=? AND state='pending'", key).rowcount:
            db.commit()
            continue
        db.commit()
        try:
            msg = EmailMessage()
            msg["From"], msg["To"] = sender, job["email"]
            msg["Subject"] = "SIE portal update / 国际学生服务通知"
            msg.set_content("You have an update. Sign in to the SIE portal to review it.\n请登录国际学生服务平台查看新通知。")
            with smtplib.SMTP(host, int(config.get("SMTP_PORT", 587)), timeout=10) as client:
                client.starttls(context=ssl.create_default_context())
                if config.get("SMTP_USER"):
                    client.login(config["SMTP_USER"], config.get("SMTP_PASSWORD", ""))
                client.send_message(msg)
            state = "sent"
            count += 1
        except (OSError, ValueError, smtplib.SMTPException):
            state = "pending"
        db.execute("UPDATE mail_queue SET state=?,updated=datetime('now') WHERE alert_id=?", (state, *key))
        db.commit()
    return count


def copy_database(source, destination):
    if not source.is_file() or destination.exists():
        raise click.ClickException("Use an existing source and a new destination.")
    destination.touch(exist_ok=False)
    src = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(destination)
    try:
        if src.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise click.ClickException("Integrity check failed.")
        src.execute("SELECT id FROM users LIMIT 1")
        src.backup(dst)
        if dst.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise click.ClickException("Copy failed verification.")
    finally:
        src.close()
        dst.close()


def register_commands(app, get_db):
    @app.cli.command("deliver")
    def deliver():
        """Run daily to create reminders and deliver opted-in notifications."""
        db = get_db()
        click.echo(f"New reminders: {queue_reminders(db)}")
        if not os.getenv("SMTP_HOST") or not os.getenv("SMTP_FROM"):
            click.echo("SMTP disabled. Notifications remain local.")
            return
        click.echo(f"Delivered: {send_pending(db, os.environ)}")

    @app.cli.command("backup")
    @click.argument("destination", type=click.Path(path_type=Path))
    def backup(destination):
        copy_database(Path(app.config["DATABASE"]).resolve(), destination.resolve())

    @app.cli.command("restore")
    @click.argument("source", type=click.Path(path_type=Path))
    @click.argument("destination", type=click.Path(path_type=Path))
    def restore(source, destination):
        """Restore into a new file. Set TRACKER_DB to this file before starting."""
        copy_database(source.resolve(), destination.resolve())
