# Requirements Checklist: TriageDesk

## Presentation Tier (Client Side)
- [x] **Flask/Jinja templates with a shared base layout:** `templates/base.html` is extended by every page
- [x] **Custom CSS, consistent colors and typography:** `static/css/style.css` (no framework). Navy/teal palette with CSS variables, Space Grotesk headings and Inter body text
- [x] **Meaningful JavaScript:** `static/js/app.js` handles client-side validation of the ticket form, a live character counter, a double-submit guard, and `fetch()` for "Draft with AI" with no page reload
- [x] **Usable on computer and phone:** responsive grid and media queries. The queue table turns into stacked cards on phones, and there's a mobile menu

## Application Tier (Server Side)
- [x] **At least three routes, one accepting POST:** 12 routes in `app.py`. POST routes include `/tickets`, `/login`, `/tickets/<id>/update`, `/tickets/<id>/reply`, and `/api/tickets/<id>/draft`
- [x] **Business logic in Python:** `services/triage.py` has the ITIL priority matrix, security escalation rule, urgency blending, SLA deadlines, overdue detection, and dashboard metrics (SLA met %, average resolution time)
- [x] **Input validation and friendly error handling:** `validation.py` (server side). The error handlers in `app.py` show friendly 400/404/413/500 pages, and AI or email failures fall back gracefully

## Data Tier
- [x] **Data saved between sessions:** SQLite (`db.py`), with `tickets` and `ticket_events` tables. Records are created, read, and updated

## Configuration and Security
- [x] **Secrets from environment variables:** `config.py` uses `load_dotenv()` and `os.getenv()`
- [x] **.env used locally, in .gitignore, never committed:** see `.gitignore`
- [x] **.env.example with placeholder values:** see `.env.example`
- [x] **No external calls from JavaScript:** `app.js` only `fetch`es `/api/...` on our own server, and the CSP header sets `connect-src 'self'`

## Integration
- [x] **At least one outside integration with a business purpose:** the OpenAI API (gpt-5.4-nano) triages tickets and drafts replies (`services/ai_client.py`). There's also CSV export

## GitHub Repository and Documentation
- [x] **New repository created for this project**
- [x] **Public, or instructor added as collaborator**
- [x] **README.md:** covers what the app does, install and run steps, and environment variables

## Bonus
- [x] **Database (+5):** SQLite with create (`create_ticket`, `add_event`), read (`get_ticket`, `list_tickets`), and update (`update_ticket`) in `db.py`
- [x] **Third-party non-AI API (+5):** the Resend email API (`services/email_client.py`) sends P1/P2 alerts to IT and emails replies to employees. The key is in the `RESEND_API_KEY` environment variable
