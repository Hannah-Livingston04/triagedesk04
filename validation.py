"""
validation.py - Server-side validation. The JavaScript checks the same rules
in the browser for convenience, but the server never trusts the browser:
anyone can skip JavaScript and send a request directly.
"""
import re

from services.triage import CATEGORIES, STATUSES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
DEPARTMENTS = ["Front Office", "Accounting", "Sales", "Operations", "Management", "Other"]
IMPACT_CHOICES = {"1": "The whole office or our customers", "2": "My team", "3": "Just me"}
URGENCY_CHOICES = {"1": "I can't work at all", "2": "I can work, but slowly", "3": "It can wait"}


def validate_ticket_form(form):
    """Return (clean_data, errors). errors maps field name -> friendly message."""
    errors = {}
    name = form.get("requester_name", "").strip()
    email = form.get("requester_email", "").strip().lower()
    department = form.get("department", "")
    subject = form.get("subject", "").strip()
    description = form.get("description", "").strip()
    impact = form.get("impact", "")
    urgency = form.get("urgency", "")

    if not 2 <= len(name) <= 80:
        errors["requester_name"] = "Please enter your name (2 to 80 characters)."
    if not EMAIL_RE.match(email) or len(email) > 120:
        errors["requester_email"] = "Please enter a valid email address."
    if department not in DEPARTMENTS:
        errors["department"] = "Please choose your department."
    if not 5 <= len(subject) <= 120:
        errors["subject"] = "The subject should be 5 to 120 characters."
    if not 20 <= len(description) <= 2000:
        errors["description"] = "Please describe the problem in 20 to 2,000 characters."
    if impact not in IMPACT_CHOICES:
        errors["impact"] = "Please tell us who is affected."
    if urgency not in URGENCY_CHOICES:
        errors["urgency"] = "Please tell us how much this is blocking you."

    clean = {
        "requester_name": name, "requester_email": email, "department": department,
        "subject": subject, "description": description,
        "impact": int(impact) if impact in IMPACT_CHOICES else None,
        "urgency": int(urgency) if urgency in URGENCY_CHOICES else None,
    }
    return clean, errors


def validate_update_form(form):
    errors = []
    status = form.get("status", "")
    assignee = form.get("assignee", "").strip()
    priority = form.get("priority", "")
    note = form.get("note", "").strip()
    if status not in STATUSES:
        errors.append("Choose a valid status.")
    if len(assignee) > 60:
        errors.append("Assignee name is too long.")
    if priority not in {"1", "2", "3", "4"}:
        errors.append("Choose a valid priority.")
    if len(note) > 1000:
        errors.append("Notes must be under 1,000 characters.")
    return {"status": status, "assignee": assignee,
            "priority": int(priority) if priority.isdigit() else None, "note": note}, errors


def validate_reply(text):
    text = (text or "").strip()
    if not 10 <= len(text) <= 2000:
        return None, "The reply should be 10 to 2,000 characters."
    return text, None


__all__ = ["validate_ticket_form", "validate_update_form", "validate_reply",
           "DEPARTMENTS", "IMPACT_CHOICES", "URGENCY_CHOICES", "CATEGORIES"]
