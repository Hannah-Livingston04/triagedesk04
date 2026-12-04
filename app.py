"""
app.py - The Flask application (application tier).

Routes
  GET        /                         Employee submits a ticket (public)
  POST       /tickets                  Create a ticket: validate -> triage -> save -> email
  GET        /submitted                Confirmation page for the employee
  GET/POST   /login, POST /logout      Technician login
  GET        /dashboard                Metrics and the most urgent tickets
  GET        /tickets                  Filterable ticket queue
  GET        /tickets/<id>             Ticket detail + activity log
  POST       /tickets/<id>/update      Change status / priority / assignee, add a note
  POST       /api/tickets/<id>/draft   (JSON, called by fetch) AI writes a reply
  POST       /tickets/<id>/reply       Email the reply to the employee
  GET        /tickets/export.csv       Download all tickets as CSV
"""
import csv
import io
import logging
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import click
from flask import (Flask, Response, abort, flash, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.exceptions import HTTPException

import db
from config import Config
from security import (add_security_headers, check_password, csrf_token, login_required,
                      safe_next, verify_csrf)
from services import ai_client, email_client, triage
from validation import (DEPARTMENTS, IMPACT_CHOICES, URGENCY_CHOICES, validate_reply,
                        validate_ticket_form, validate_update_form)

logging.basicConfig(level=logging.INFO)

app = Flask(__name__)
app.config.from_object(Config)
db.init_db(app)

DISPLAY_TZ = ZoneInfo("America/Chicago")

# Run before every request / after every response.
app.before_request(verify_csrf)
app.after_request(add_security_headers)


# ---------------- Template helpers ----------------

def ref(ticket_id):
    """Ticket number shown to people, e.g. 7 -> 'TD-0007'."""
    return f"TD-{ticket_id:04d}"


@app.context_processor
def inject_helpers():
    return {
        "csrf_token": csrf_token,
        "ref": ref,
        "is_tech": session.get("is_tech", False),
        "PRIORITY_LABELS": triage.PRIORITY_LABELS,
        "time_left": triage.time_left_label,
        "is_overdue": triage.is_overdue,
    }


@app.template_filter("localtime")
def localtime(value):
    if not value:
        return ""
    return datetime.fromisoformat(value).astimezone(DISPLAY_TZ).strftime("%b %d, %I:%M %p")


# ---------------- Public pages (employees) ----------------

@app.get("/")
def index():
    return render_template("submit.html", form={}, errors={}, departments=DEPARTMENTS,
                           impact_choices=IMPACT_CHOICES, urgency_choices=URGENCY_CHOICES)


@app.post("/tickets")
def create_ticket():
    # 1. Validate on the server (never trust the browser).
    data, errors = validate_ticket_form(request.form)
    if errors:
        flash("Please fix the highlighted fields.", "error")
        return render_template("submit.html", form=request.form, errors=errors,
                               departments=DEPARTMENTS, impact_choices=IMPACT_CHOICES,
                               urgency_choices=URGENCY_CHOICES), 400

    # 2. Triage: ask the AI, fall back to keyword rules if it fails.
    result = ai_client.ai_triage(data["subject"], data["description"], data["department"])
    source = "ai"
    if result is None:
        result = triage.rule_based_triage(data["subject"], data["description"], data["urgency"])
        source = "rules"

    # 3. Business logic in Python: urgency blend, priority matrix, SLA deadline.
    urgency = triage.combine_urgency(data["urgency"], result["urgency"])
    priority = triage.calculate_priority(data["impact"], urgency, result["category"])
    created = datetime.now(timezone.utc).replace(microsecond=0)

    record = {
        **data,
        "urgency": urgency,
        "category": result["category"],
        "priority": priority,
        "summary": result["summary"],
        "suggested_steps": "\n".join(result["steps"]),
        "draft_reply": result["draft_reply"],
        "triage_source": source,
        "created_at": created.isoformat(),
        "due_at": triage.due_time(created, priority).isoformat(),
    }

    # 4. Save to SQLite and log it.
    ticket_id = db.create_ticket(record)
    db.add_event(ticket_id, "System",
                 f"Ticket created. Triaged by {'AI' if source == 'ai' else 'keyword rules'}: "
                 f"{record['category']}, {triage.PRIORITY_LABELS[priority]}.")

    # 5. Email the IT team if it's P1 or P2.
    if priority <= 2:
        ok, detail = email_client.send_priority_alert(db.get_ticket(ticket_id), ref(ticket_id))
        db.add_event(ticket_id, "System", f"High-priority email alert: {detail}.")

    # Remember which ticket this browser just made, so /submitted can show it
    # without exposing other people's tickets through the URL.
    session["last_ticket_id"] = ticket_id
    return redirect(url_for("submitted"))


@app.get("/submitted")
def submitted():
    ticket_id = session.get("last_ticket_id")
    ticket = db.get_ticket(ticket_id) if ticket_id else None
    if ticket is None:
        return redirect(url_for("index"))
    return render_template("submitted.html", t=ticket, sla_hours=triage.SLA_HOURS[ticket["priority"]])


# ---------------- Technician login ----------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        if check_password(request.form.get("password", "")):
            session.clear()                 # new session on login (prevents session fixation)
            session["is_tech"] = True
            session.permanent = True
            flash("Welcome back.", "success")
            return redirect(safe_next(request.args.get("next")))
        flash("That password is not correct.", "error")
        return render_template("login.html"), 401
    return render_template("login.html")


@app.post("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------- Technician pages ----------------

@app.get("/dashboard")
@login_required
def dashboard():
    tickets = db.all_tickets()
    metrics = triage.dashboard_metrics(tickets)
    urgent = [t for t in db.list_tickets(status="active")][:6]
    return render_template("dashboard.html", m=metrics, urgent=urgent)


@app.get("/tickets")
@login_required
def ticket_list():
    status = request.args.get("status", "active")
    priority = request.args.get("priority", "")
    search = request.args.get("q", "").strip()[:80]
    if status not in triage.STATUSES + ["active", ""]:
        status = "active"
    priority = int(priority) if priority in {"1", "2", "3", "4"} else None
    tickets = db.list_tickets(status=status or None, priority=priority, search=search or None)
    return render_template("tickets.html", tickets=tickets, status=status,
                           priority=priority, q=search, statuses=triage.STATUSES)


def _get_ticket_or_404(ticket_id):
    ticket = db.get_ticket(ticket_id)
    if ticket is None:
        abort(404)
    return ticket


@app.get("/tickets/<int:ticket_id>")
@login_required
def ticket_detail(ticket_id):
    t = _get_ticket_or_404(ticket_id)
    return render_template("ticket_detail.html", t=t, events=db.get_events(ticket_id),
                           statuses=triage.STATUSES,
                           steps=[s for s in t["suggested_steps"].splitlines() if s.strip()])


@app.post("/tickets/<int:ticket_id>/update")
@login_required
def update_ticket(ticket_id):
    t = _get_ticket_or_404(ticket_id)
    data, errors = validate_update_form(request.form)
    if errors:
        for e in errors:
            flash(e, "error")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id))

    changes, log = {}, []
    if data["status"] != t["status"]:
        changes["status"] = data["status"]
        # Business rule: record when it was resolved (or clear it if reopened).
        changes["resolved_at"] = db.now_iso() if data["status"] == "Resolved" else None
        log.append(f"Status {t['status']} → {data['status']}")
    if data["priority"] != t["priority"]:
        changes["priority"] = data["priority"]
        # Business rule: a priority change resets the SLA clock from creation time.
        created = datetime.fromisoformat(t["created_at"])
        changes["due_at"] = triage.due_time(created, data["priority"]).isoformat()
        log.append(f"Priority P{t['priority']} → P{data['priority']}")
    if data["assignee"] != t["assignee"]:
        changes["assignee"] = data["assignee"]
        log.append(f"Assigned to {data['assignee'] or 'nobody'}")

    db.update_ticket(ticket_id, **changes)
    if log:
        db.add_event(ticket_id, "Technician", "; ".join(log) + ".")
    if data["note"]:
        db.add_event(ticket_id, "Technician", f"Note: {data['note']}")
    flash("Ticket updated." if (log or data["note"]) else "Nothing changed.", "success")
    return redirect(url_for("ticket_detail", ticket_id=ticket_id))


@app.post("/api/tickets/<int:ticket_id>/draft")
@login_required
def api_draft_reply(ticket_id):
    """Called by JavaScript fetch(). Returns JSON, never HTML."""
    t = _get_ticket_or_404(ticket_id)
    tone = (request.get_json(silent=True) or {}).get("tone", "friendly")
    if tone not in {"friendly", "concise", "resolved"}:
        return jsonify(ok=False, error="Unknown tone."), 400
    text = ai_client.ai_draft_reply(t, tone)
    if text is None:
        return jsonify(ok=False, error="The AI assistant is unavailable right now. "
                                       "You can still type a reply yourself."), 503
    db.update_ticket(ticket_id, draft_reply=text)
    db.add_event(ticket_id, "AI", f"Drafted a {tone} reply.")
    return jsonify(ok=True, reply=text)


@app.post("/tickets/<int:ticket_id>/reply")
@login_required
def send_reply(ticket_id):
    t = _get_ticket_or_404(ticket_id)
    message, error = validate_reply(request.form.get("reply"))
    if error:
        flash(error, "error")
        return redirect(url_for("ticket_detail", ticket_id=ticket_id))
    db.update_ticket(ticket_id, draft_reply=message)
    ok, detail = email_client.send_reply_to_requester(t, ref(ticket_id), message)
    db.add_event(ticket_id, "Technician", f"Emailed reply to employee: {detail}.")
    flash("Reply emailed to the employee." if ok else f"Reply saved, but not emailed ({detail}).",
          "success" if ok else "error")
    return redirect(url_for("ticket_detail", ticket_id=ticket_id))


@app.get("/tickets/export.csv")
@login_required
def export_csv():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Ticket", "Created", "Requester", "Department", "Subject", "Category",
                     "Priority", "Status", "Assignee", "Due", "Resolved", "Met SLA"])
    for t in db.all_tickets():
        met = ""
        if t["resolved_at"]:
            met = "Yes" if t["resolved_at"] <= t["due_at"] else "No"
        row = [ref(t["id"]), t["created_at"], t["requester_name"], t["department"], t["subject"],
               t["category"], f"P{t['priority']}", t["status"], t["assignee"], t["due_at"],
               t["resolved_at"] or "", met]
        # Stop spreadsheet formula injection: cells starting with = + - @ are prefixed with '.
        writer.writerow([f"'{c}" if isinstance(c, str) and c[:1] in "=+-@" else c for c in row])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=triagedesk_tickets.csv"})


# ---------------- Friendly error pages ----------------

@app.errorhandler(HTTPException)
def handle_http_error(err):
    messages = {
        400: err.description if err.code == 400 else "Bad request.",
        404: "We couldn't find that page or ticket.",
        405: "That action isn't allowed here.",
        413: "That submission is too large.",
    }
    msg = messages.get(err.code, err.description)
    if request.path.startswith("/api/"):
        return jsonify(ok=False, error=msg), err.code
    return render_template("error.html", code=err.code, message=msg), err.code


@app.errorhandler(Exception)
def handle_unexpected(err):
    app.logger.exception("Unexpected error")   # full details go to the server log only
    if request.path.startswith("/api/"):
        return jsonify(ok=False, error="Something went wrong on our side."), 500
    return render_template("error.html", code=500,
                           message="Something went wrong on our side. Please try again."), 500


# ---------------- Demo data command ----------------

@app.cli.command("seed")
def seed():
    """Add realistic sample tickets for the demo:  flask --app app seed"""
    samples = [
        ("Dana Lee", "Accounting", "Got an email asking me to verify my bank login",
         "I clicked a link in an email that looked like it was from our bank and typed my password before I noticed the address was weird.", 3, 2, 30, None),
        ("Marcus Hill", "Front Office", "Receipt printer at front desk jammed",
         "The front desk receipt printer keeps jamming and printing half receipts. Customers are waiting in line.", 2, 1, 200, None),
        ("Priya Shah", "Sales", "VPN disconnects every few minutes",
         "Working from home today and the VPN drops every five minutes, so my CRM keeps logging me out.", 3, 2, 600, None),
        ("Tom Baker", "Operations", "Need Excel installed on new laptop",
         "My replacement laptop arrived but it doesn't have Excel. I need it for the inventory sheets by Friday.", 3, 3, 1500, None),
        ("Alicia Gomez", "Management", "Wi-Fi down in the conference room",
         "Nobody in the conference room can get on the Wi-Fi and we have a client meeting there this afternoon.", 1, 1, 2000, 150),
        ("Kevin Ortiz", "Accounting", "Locked out of my account after password reset",
         "I reset my password this morning and now it says my account is locked. I can't get into anything.", 3, 1, 2900, 95),
        ("Sara Kim", "Sales", "Second monitor flickers",
         "My second monitor flickers every few seconds. It's annoying but I can still work on my laptop screen.", 3, 3, 4300, 5200),
    ]
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for name, dept, subject, desc, impact, urg, mins_ago, resolved_after in samples:
        r = triage.rule_based_triage(subject, desc, urg)
        urgency = triage.combine_urgency(urg, r["urgency"])
        priority = triage.calculate_priority(impact, urgency, r["category"])
        created = now - timedelta(minutes=mins_ago)
        tid = db.create_ticket({
            "requester_name": name,
            "requester_email": name.split()[0].lower() + "@example.com",
            "department": dept, "subject": subject, "description": desc,
            "impact": impact, "urgency": urgency, "category": r["category"],
            "priority": priority, "summary": subject, "suggested_steps": "",
            "draft_reply": "", "triage_source": "rules",
            "created_at": created.isoformat(),
            "due_at": triage.due_time(created, priority).isoformat(),
        })
        db.add_event(tid, "System", "Sample ticket created for the demo.")
        if resolved_after:   # minutes it took IT to fix it
            db.update_ticket(tid, status="Resolved", assignee="Alex (IT)",
                             resolved_at=(created + timedelta(minutes=resolved_after)).isoformat())
            db.add_event(tid, "Technician", "Status Open → Resolved.")
    click.echo(f"Added {len(samples)} sample tickets.")


if __name__ == "__main__":
    app.run(debug=False)
