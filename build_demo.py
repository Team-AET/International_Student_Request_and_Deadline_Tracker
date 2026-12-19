"""Vercel build step. Publish only assets under public/."""
import secrets
import shutil
from pathlib import Path

if __name__ == "__main__":
    shutil.copytree("static", "public/static", dirs_exist_ok=True)
    Path("_demo_session.key").write_bytes(secrets.token_bytes(32))
