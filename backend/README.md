# Backend (FastAPI + Supabase)

## Run locally

1. `cd backend`
2. Copy `.env.example` to `.env` and set `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `JWT_SECRET_KEY`, and **SMTP** (`SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM`; see below).
3. Install dependencies: `pip install -r requirements.txt` (use a Python 3.13+ venv if you prefer).
4. Start the API: `uvicorn app.main:app --reload --port 8000`

### Login OTP email (SMTP)

Passwordless login sends a 6-digit code via **SMTP** (`smtplib`). Without `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, and `EMAIL_FROM`, `POST /api/auth/request-otp` returns **503**. Typical **Gmail**: `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USE_TLS=true`, use your Gmail address for `SMTP_USER` / `EMAIL_FROM`, and an **[App Password](https://support.google.com/accounts/answer/185833)** (not your normal login password) for `SMTP_PASSWORD`. For port **465**, set `SMTP_USE_SSL=true` and usually `SMTP_USE_TLS=false`. Retries use `EMAIL_OTP_MAX_RETRIES` and `EMAIL_OTP_RETRY_BASE_SECONDS`.

Run Uvicorn from the `backend/` directory so `pydantic-settings` loads `backend/.env`. Point the Next.js app at this server with `NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000` (or `http://localhost:8000`).

## Module 02 database schema

The initial Supabase/PostgreSQL schema is in:

- `db/schema.sql` (canonical schema)
- `db/migrations/0001_init.sql` (initial migration snapshot)

## Apply schema in Supabase

1. Open your Supabase project dashboard.
2. Go to SQL Editor.
3. Paste the contents of `db/schema.sql`.
4. Run the script.

For **Module 08**, also run `db/migrations/0002_module08_discovered_leads.sql` in the SQL Editor (adds `discovered_businesses` and lead enrichment columns).

## Module 02 tables created

- `users`
- `clients`
- `verticals`
- `leads`
- `jobs`
- `email_templates`
- `email_logs`
- `otp_attempts`
- `sessions`
- `agent_logs` (required by `doc/agents.md`)

## Notes

- Multi-tenant isolation is enforced by `client_id` on all non-global tables.
- Lead dedup: unique `(client_id, email)` when email is present; legacy `(client_id, domain, email)` index retained.
- `discovered_businesses` stores raw scan rows (Module 08 Tab 1 on `/leads`).
- Job status lifecycle uses: `pending -> running -> completed | failed`.
