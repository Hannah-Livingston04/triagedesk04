"""
security.py - Login protection, CSRF protection, and security headers.
"""
import hmac
import secrets
from functools import wraps

from flask import abort, current_app, flash, redirect, request, session, url_for


def login_required(view):
    """Decorator: only logged-in technicians can see the wrapped page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("is_tech"):
            flash("Please log in as a technician to see that page.", "info")
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def check_password(attempt):
    """Compare in constant time so the password can't be guessed by timing."""
    return hmac.compare_digest(attempt.encode(), current_app.config["TECH_PASSWORD"].encode())


# ---- CSRF: every form and fetch() must send back a secret token from the session ----

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


def verify_csrf():
    """Runs before every POST. Rejects requests that didn't come from our own pages."""
    if request.method != "POST":
        return
    sent = request.form.get("csrf_token") or request.headers.get("X-CSRF-Token", "")
    expected = session.get("csrf_token", "")
    if not expected or not hmac.compare_digest(sent, expected):
        abort(400, description="Your form expired. Please refresh the page and try again.")


def safe_next(target):
    """Only allow redirects to our own pages after login (no open redirects)."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("dashboard")


def add_security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "style-src 'self' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self'; "          # JavaScript may only call our own server
        "frame-ancestors 'none'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response
