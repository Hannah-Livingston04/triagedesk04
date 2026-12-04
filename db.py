"""
db.py - The data tier. All SQLite access lives here.

Every query uses ? placeholders (parameterized queries), so user input is
never pasted into SQL text. That is what prevents SQL injection.
"""
import sqlite3
from datetime import datetime, timezone

from flask import current_app, g

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_name  TEXT    NOT NULL,
    requester_email TEXT    NOT NULL,
    department      TEXT    NOT NULL,
    subject         TEXT    NOT NULL,
    description     TEXT    NOT NULL,
    impact          INTEGER NOT NULL,          -- 1 = whole office ... 3 = just me
    urgency         INTEGER NOT NULL,          -- 1 = can't work ... 3 = can wait
    category        TEXT    NOT NULL,
    priority        INTEGER NOT NULL,          -- 1 (critical) to 4 (low)
    summary         TEXT    NOT NULL DEFAULT '',
    suggested_steps TEXT    NOT NULL DEFAULT '',
    draft_reply     TEXT    NOT NULL DEFAULT '',
    triage_source   TEXT    NOT NULL,          -- 'ai' or 'rules'
    status          TEXT    NOT NULL DEFAULT 'Open',
    assignee        TEXT    NOT NULL DEFAULT '',
    created_at      TEXT    NOT NULL,
    due_at          TEXT    NOT NULL,
    resolved_at     TEXT
);

CREATE TABLE IF NOT EXISTS ticket_events (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id  INTEGER NOT NULL REFERENCES tickets(id),
    created_at TEXT    NOT NULL,
    actor      TEXT    NOT NULL,
    message    TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_tickets_status ON tickets(status);
CREATE INDEX IF NOT EXISTS idx_events_ticket ON ticket_events(ticket_id);
"""


def now_iso():
    """Current UTC time as an ISO string (how all times are stored)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def get_db():
    """Open one connection per request and reuse it (stored on flask.g)."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE_PATH"])
        g.db.row_factory = sqlite3.Row          # rows act like dicts
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def create_tables(app):
    """Create the tables if they don't exist yet (safe to run every startup)."""
    with sqlite3.connect(app.config["DATABASE_PATH"]) as conn:
        conn.executescript(SCHEMA)


def init_db(app):
    """Called once when the app starts."""
    create_tables(app)
    app.teardown_appcontext(close_db)   # close the connection after each request


# ---------- CREATE ----------

def create_ticket(data):
    """Insert a new ticket and return its id."""
    db = get_db()
    cur = db.execute(
        """INSERT INTO tickets (requester_name, requester_email, department,
               subject, description, impact, urgency, category, priority,
               summary, suggested_steps, draft_reply, triage_source,
               status, created_at, due_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Open', ?, ?)""",
        (
            data["requester_name"], data["requester_email"], data["department"],
            data["subject"], data["description"], data["impact"], data["urgency"],
            data["category"], data["priority"], data["summary"],
            data["suggested_steps"], data["draft_reply"], data["triage_source"],
            data["created_at"], data["due_at"],
        ),
    )
    db.commit()
    return cur.lastrowid


def add_event(ticket_id, actor, message):
    """Write one line to a ticket's activity log."""
    db = get_db()
    db.execute(
        "INSERT INTO ticket_events (ticket_id, created_at, actor, message) VALUES (?, ?, ?, ?)",
        (ticket_id, now_iso(), actor, message),
    )
    db.commit()


# ---------- READ ----------

def get_ticket(ticket_id):
    return get_db().execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()


def get_events(ticket_id):
    return get_db().execute(
        "SELECT * FROM ticket_events WHERE ticket_id = ? ORDER BY id DESC", (ticket_id,)
    ).fetchall()


def list_tickets(status=None, priority=None, search=None):
    """Filtered ticket list. Filters are added as placeholders, never as raw text."""
    sql = "SELECT * FROM tickets WHERE 1 = 1"
    params = []
    if status == "active":
        sql += " AND status != 'Resolved'"
    elif status:
        sql += " AND status = ?"
        params.append(status)
    if priority:
        sql += " AND priority = ?"
        params.append(priority)
    if search:
        sql += " AND (subject LIKE ? OR description LIKE ? OR requester_name LIKE ?)"
        like = f"%{search}%"
        params += [like, like, like]
    sql += " ORDER BY (status = 'Resolved'), priority, due_at"
    return get_db().execute(sql, params).fetchall()


def all_tickets():
    return get_db().execute("SELECT * FROM tickets ORDER BY id").fetchall()


# ---------- UPDATE ----------

def update_ticket(ticket_id, **fields):
    """Update only the allowed columns that were passed in."""
    allowed = {"status", "assignee", "priority", "draft_reply", "resolved_at",
               "due_at", "category", "summary", "suggested_steps", "triage_source",
               "urgency"}
    cols = [c for c in fields if c in allowed]   # column names come from our whitelist only
    if not cols:
        return
    sql = "UPDATE tickets SET " + ", ".join(f"{c} = ?" for c in cols) + " WHERE id = ?"
    get_db().execute(sql, [fields[c] for c in cols] + [ticket_id])
    get_db().commit()
