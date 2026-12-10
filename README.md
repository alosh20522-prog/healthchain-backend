# منصة وصل | Wasil Platform

FastAPI modular monolith for the graduation project, backed by PostgreSQL, SQLAlchemy async, Alembic migrations, UUID identifiers, UTC timestamps, and HTTP Bearer authentication.

## Run with Docker Compose

1. Copy `.env.example` to `.env` and set a unique `POSTGRES_PASSWORD` and long random `JWT_SECRET`.
2. Run `docker compose up --build`.
3. Create the first system admin: `docker compose exec api python -m app.cli create-admin --email admin@example.com --name "System Admin"`.
   If the admin exists but its password is unknown, reset it with `docker compose exec api python -m app.cli reset-admin-password --email admin@example.com`.
4. Open Swagger at `http://localhost:8000/docs`.

### Seed the facility directory

Start/recreate the API so Alembic applies schema upgrades. The catalog seed can add departments without a password; to also create demo doctor logins, copy `.env.example` to `.env` and set `SEED_DEMO_DOCTOR_PASSWORD` to a unique local-only password of at least 12 characters, then recreate the API so it receives the value:

```powershell
docker compose up -d --build api
```

To add the sample Sana'a facilities (review their contact details before public use), run:

```powershell
docker compose exec api python scripts/seed_sanaa_hospitals.py
```

Then seed departments for existing facilities and demo doctor accounts assigned to those departments:

```powershell
docker compose exec api python scripts/seed_core_catalog.py
```

The catalog seed is idempotent. Without `SEED_DEMO_DOCTOR_PASSWORD`, it only adds departments. Its doctor names and `DEMO-...` license numbers are fictional test data, not credentials or real professional records. For production, import facility-verified staff and license information instead. The demo password is shared across the generated seed accounts, so use this only in local development and rotate it before any deployment.

To exercise the e-wallet request, reference validation, and manual confirmation without contacting a provider or transferring money, run the disposable smoke check. It removes its temporary users, appointment, invoice, and payment records when complete:

```powershell
docker compose exec api python scripts/smoke_test_wallet_flow.py
```

The API applies Alembic migrations before starting. PostgreSQL data is stored in the `postgres_data` volume. Never use the example secrets outside local development.

When running Uvicorn directly on your computer, `DATABASE_URL` defaults to `127.0.0.1:5432`. When running through Compose, Compose overrides it to use the internal PostgreSQL service hostname `db`.

## API and project guide

- [API_SPEC.md](API_SPEC.md) describes every implemented endpoint and records the diagram-driven endpoint groups still planned.
- [FRONTEND_STRUCTURE.md](FRONTEND_STRUCTURE.md) proposes Flutter feature folders, page names, and role access.
- Register patients at `POST /api/v1/auth/register`; authenticate at `/api/v1/auth/login`. Swagger's Authorize uses `Bearer <access_token>`. Admin/facility managers add doctors through `/api/v1/users/doctor`.
- All roles sign in through the same login route. `GET /api/v1/users/me` returns the authenticated account and its role; user-management routes are role-protected, and login does not grant every role's permissions. An authorized admin/facility manager assigns an existing account as a doctor through `POST /api/v1/users/{user_id}/doctor-assignment`.
- Public users can browse approved facilities/services/slots and submit an emergency request. Booking, records, billing and staff operations require authentication and role/ownership checks.

## Current implementation boundary

The backend implements authentication, facility/service/slot browsing, facility staff management, appointments and invoices, consent-scoped medical records, payment records with manual wallet reference/status tracking, emergency dispatch, rule-based symptom triage (`POST /api/v1/assistant/triage`), and an optional medical-only chat endpoint (`POST /api/v1/assistant/chat`). Configure `MEDICAL_AI_API_KEY`, `MEDICAL_AI_BASE_URL`, and `MEDICAL_AI_MODEL` in `.env` to activate chat; the configured provider receives the user's message. Chat and triage provide general information, not diagnosis or treatment. Laboratory workflows, automated e-wallet/provider transactions and callbacks, referrals/follow-ups, notifications, audit/reporting, and staff invitation workflows remain follow-up modules.
