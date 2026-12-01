# CivicFix — Smart Public Issue Reporting & Resolution

CivicFix is a full-stack public issue reporting app built with Next.js, FastAPI, and SQLAlchemy.

## Features

- Citizen registration and sign-in with JWT authentication
- Issue reports, status tracking, staff assignment, search, and status filtering
- Optional report images (PNG, JPEG, or WebP; up to 5 images at 5 MB each)
- Interactive OpenStreetMap location picker and report map
- Similar-report warnings before submission
- Authenticated WebSocket notifications that refresh reports in real time
- Optional email (SMTP) and SMS (Twilio) updates
- Admin-only audit history at `/admin/audit`
- Alembic database migrations for SQLite and PostgreSQL
- Backend API and migration tests
- Docker Compose and Render deployment configuration

The category and priority suggestions are a transparent keyword baseline, not a trained model.
Duplicate detection compares reports visible to the signed-in user to avoid exposing other
citizens' private reports. OpenStreetMap tiles require an internet connection.

## Run locally on Windows

### Backend

```powershell
cd CivicFix\backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.seed_demo
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

For an existing CivicFix SQLite database created before Alembic was added, stamp the original
schema once before upgrading:

```powershell
.\.venv\Scripts\alembic.exe stamp 0001
.\.venv\Scripts\alembic.exe upgrade head
```

API docs: <http://127.0.0.1:8000/docs>

### Frontend (new terminal)

```powershell
cd CivicFix\frontend
npm ci
Copy-Item .env.local.example .env.local
npm run dev
```

Open <http://localhost:3000>. Configure `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `STAFF_EMAIL`, and
`STAFF_PASSWORD` in `backend/.env` before running the seed script. For an existing installation,
the seed script updates existing admin and staff accounts to those configured values while preserving
report assignments. Demo citizen account:

- Citizen: create an account on the site.

Choose a strong admin password and `JWT_SECRET` before deployment. Keep `.env` files and provider
credentials out of source control.

## Notifications and image storage

Notifications are opt-in through backend environment settings. Configure `SMTP_HOST`, `SMTP_FROM`,
and any required SMTP credentials to send email; set `SMTP_USE_SSL=true` for implicit TLS (port 465)
or leave it false for STARTTLS (commonly port 587). Configure `TWILIO_ACCOUNT_SID`,
`TWILIO_AUTH_TOKEN`, and `TWILIO_FROM_NUMBER` to send SMS. Citizens can add a phone number when
registering. Missing provider configuration is logged and notifications are skipped.

Images are stored under `UPLOAD_DIR` by default. For cloud use, either mount persistent storage at
that path or set `S3_BUCKET` and the S3-compatible storage settings in `backend/.env`. The report
image API checks ownership/assignment before returning image bytes.

## Automated tests

```powershell
cd CivicFix\backend
.\.venv\Scripts\python.exe -m pytest
cd ..\frontend
npx.cmd tsc --noEmit
npm.cmd run build
```

## Docker Compose

From the `CivicFix` directory:

```powershell
docker compose up --build
```

This starts PostgreSQL, the API, and the Next.js frontend; the API applies Alembic migrations on
startup. The local Compose secret defaults are for development only. Set `JWT_SECRET` and
`POSTGRES_PASSWORD` in the environment before using a shared or public deployment.

## Render deployment

The root `render.yaml` Blueprint defines a PostgreSQL database, API service with a persistent image
disk, and frontend. Create a new Blueprint from this repository in Render and review the plan costs.
The API automatically migrates the database and creates the admin and staff accounts at startup.
The blueprint generates their passwords; retrieve them from the API service's Environment page in
Render. Change them after the first sign-in. Set optional SMTP, Twilio, or S3 secrets in the Render
dashboard after provisioning. The API uses an in-process WebSocket connection manager, so run a
single API instance unless a shared message broker is added for multi-instance broadcasts.

For Docker Compose, set `SEED_DEMO_USERS=true` and configure `ADMIN_PASSWORD` and `STAFF_PASSWORD`
in the environment if you want the API to create admin and staff accounts.

## Database URL

SQLite is the default. PostgreSQL URLs using `postgres://`, `postgresql://`, or
`postgresql+psycopg://` are supported.
