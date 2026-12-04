# TriageDesk

**An IT help desk that triages itself.** Employees at a small office report a computer problem in plain English. TriageDesk instantly sorts it into a category, sets a priority (P1–P4) using the ITIL impact × urgency matrix, gives it a deadline (SLA), and emails the IT team when something urgent comes in. Technicians work from a dashboard showing what's overdue, what needs attention next, and how fast tickets are getting resolved.

**Who it's for:** small businesses (10–100 people) with one or two IT staff and no real ticketing system: law offices, clinics, accounting firms, campus departments.

**The problem it solves:** requests arrive by hallway, text, and email with no priority. A phished password sits behind a printer jam, and nobody can say how fast IT actually responds. TriageDesk removes the manual sorting step and makes response times measurable.

![Architecture](docs/architecture.svg)

## Features

- **Ticket form** for employees, with instant client-side and server-side validation
- **AI triage** (gpt-5.4-nano): category, urgency, one-line summary, troubleshooting steps, and a "while you wait" tip for the employee
- **Python business rules:** ITIL priority matrix, security incidents never below P2, AI can raise urgency but only lower it one step, and SLA deadlines by priority (4 / 8 / 24 / 72 hours)
- **Fallback triage:** if the AI is down or no key is set, keyword rules take over, so a ticket is never lost
- **Technician dashboard:** open, overdue, SLA-met %, average resolution time, and breakdowns by priority and category
- **Queue** with search and filters, plus a **ticket detail** page for status, priority, assignee, notes, and an activity log
- **"Draft with AI" replies** in three tones, emailed to the employee through the **Resend API**
- **Email alerts** to the IT team for P1/P2 tickets
- **CSV export** for reporting
- Works on phones and computers

## Tech stack

Python 3.10+, Flask, Jinja2, SQLite (`sqlite3`), custom CSS, vanilla JavaScript, the OpenAI Python SDK, and `requests` for the Resend API.

## Project structure

```
app.py               Flask routes (application tier)
config.py            Loads settings/secrets from environment variables
db.py                SQLite schema + all queries (data tier)
validation.py        Server-side input validation
security.py          Login, CSRF tokens, security headers
services/triage.py   Business logic (priority, SLA, metrics, fallback rules)
services/ai_client.py      AI integration
services/email_client.py   Resend email integration
templates/           Jinja templates (base.html is the shared layout)
static/css/style.css Custom styles
static/js/app.js     Client-side validation + fetch() for AI drafts
tests/               pytest tests (no real API keys needed)
docs/                Architecture diagram
```

## Install and run

```bash
git clone <this-repo-url>
cd triagedesk
python -m venv .venv
# Windows: .venv\Scripts\activate     Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env        # Windows: copy .env.example .env
# open .env and fill in the values (see below)

flask --app app seed        # optional: adds 7 sample tickets for a demo
flask --app app run
```

Open http://127.0.0.1:5000. Employees use the home page. Technicians click **Technician login** and enter `TECH_PASSWORD`.

Run the tests with `python -m pytest -q`.

## Environment variables

| Variable | Required | What it's for |
|---|---|---|
| `FLASK_SECRET_KEY` | Yes | Signs the session cookie. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
| `TECH_PASSWORD` | Yes | Password for the technician dashboard |
| `OPENAI_API_KEY` | No* | AI triage and reply drafts. Without it, keyword rules are used |
| `OPENAI_MODEL` | No | Defaults to `gpt-5.4-nano` |
| `OPENAI_BASE_URL` | No | Only if your class uses a custom endpoint |
| `RESEND_API_KEY` | No* | Email alerts and replies via [Resend](https://resend.com) (free tier) |
| `EMAIL_FROM` | No | Defaults to Resend's test sender `onboarding@resend.dev` |
| `ALERT_EMAIL` | No | Where P1/P2 alerts go |
| `DATABASE_PATH` | No | Defaults to `triagedesk.db` |
| `SESSION_COOKIE_SECURE` | No | Set to `1` when served over HTTPS |

\* The app runs without these, but those features are switched off and the ticket's activity log says so.

**Resend test mode:** with the free `onboarding@resend.dev` sender, Resend only delivers to the email you signed up with. Use that address for `ALERT_EMAIL` and as the requester email when you demo.

## Security

- All secrets come from environment variables. `.env` is in `.gitignore`, and `.env.example` lists only placeholders.
- The browser never talks to OpenAI or Resend. JavaScript only calls this Flask app, which makes the outside calls.
- Every form is validated on the server (and in the browser for faster feedback).
- SQL uses parameterized queries, which prevents SQL injection.
- CSRF tokens protect every POST, including `fetch()` calls.
- Technician pages require a login. The password is compared in constant time, the session is reset at login, and cookies are HttpOnly and SameSite=Lax.
- A Content-Security-Policy, X-Frame-Options, and nosniff headers are set on every response.
- AI output is validated (category whitelist, clamped numbers, length limits). The AI classifies, and Python decides the priority.
- Email bodies are HTML-escaped. CSV export blocks spreadsheet formula injection.
- Errors show friendly pages. Details go to the server log only.
