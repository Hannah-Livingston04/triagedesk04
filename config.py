"""
config.py - Loads every setting and secret from environment variables.

Locally, python-dotenv reads them from a .env file (which is in .gitignore
and never committed). In production you would set real environment
variables on the server instead. No secret is ever written in the code.
"""
import os

from dotenv import load_dotenv

# Read .env (if it exists) into os.environ. Real environment variables win.
load_dotenv()


def _required(name):
    """Return an environment variable or stop the app with a clear message."""
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Missing required environment variable {name}. "
            "Copy .env.example to .env and fill it in."
        )
    return value


class Config:
    # Signs the session cookie so users can't forge a login. Required.
    SECRET_KEY = _required("FLASK_SECRET_KEY")

    # Password the IT technicians use to reach the dashboard. Required.
    TECH_PASSWORD = _required("TECH_PASSWORD")

    # AI integration (OpenAI-compatible API). Optional: if missing, the app
    # falls back to its built-in keyword triage rules.
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-5.4-nano")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or None

    # Email integration (Resend API). Optional: if missing, emails are skipped
    # and the ticket's activity log says so.
    RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")
    EMAIL_FROM = os.getenv("EMAIL_FROM", "TriageDesk <onboarding@resend.dev>")
    ALERT_EMAIL = os.getenv("ALERT_EMAIL", "")

    # Where the SQLite database file lives.
    DATABASE_PATH = os.getenv("DATABASE_PATH", "triagedesk.db")

    # Cookie hardening.
    SESSION_COOKIE_HTTPONLY = True          # JavaScript can't read the cookie
    SESSION_COOKIE_SAMESITE = "Lax"         # blocks most cross-site requests
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 8  # techs are logged out after 8 hours

    # Reject request bodies bigger than 64 KB (stops giant uploads).
    MAX_CONTENT_LENGTH = 64 * 1024
