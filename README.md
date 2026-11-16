# منصة وصل | Wasil Platform

FastAPI modular monolith for the graduation project, backed by PostgreSQL, SQLAlchemy async, Alembic migrations, UUID identifiers, UTC timestamps, and HTTP Bearer authentication.

## Run with Docker Compose

1. Copy `.env.example` to `.env` and set a unique `POSTGRES_PASSWORD` and long random `JWT_SECRET`.
2. Run `docker compose up --build`.
3. Create the first system admin: `docker compose exec api python -m app.cli create-admin --email admin@example.com --name "System Admin"`.
   If the admin exists but its password is unknown, reset it with `docker compose exec api python -m app.cli reset-admin-password --email admin@example.com`.
4. Open Swagger at `http://localhost:8000/docs`.

The API applies Alembic migrations before starting. PostgreSQL data is stored in the `postgres_data` volume. Never use the example secrets outside local development.

When running Uvicorn directly on your computer, `DATABASE_URL` defaults to `127.0.0.1:5432`. When running through Compose, Compose overrides it to use the internal PostgreSQL service hostname `db`.

## API and project guide

- [API_SPEC.md](API_SPEC.md) describes every implemented endpoint and records the diagram-driven endpoint groups still planned.
- [FRONTEND_STRUCTURE.md](FRONTEND_STRUCTURE.md) proposes Flutter feature folders, page names, and role access.
- Register patients at `POST /api/v1/auth/register`; authenticate at `/api/v1/auth/login`. Swagger's Authorize uses `Bearer <access_token>`. Admin/facility managers add doctors through `/api/v1/users/doctor`.
- All roles sign in through the same login route. `GET /api/v1/users/me` returns the authenticated account and its role; user-management routes are role-protected, and login does not grant every role's permissions. An authorized admin/facility manager assigns an existing account as a doctor through `POST /api/v1/users/{user_id}/doctor-assignment`.
- Public users can browse approved facilities/services/slots and submit an emergency request. Booking, records, billing and staff operations require authentication and role/ownership checks.

## Current implementation boundary

The first runnable backend iteration implements authentication, public facility/service/slot browsing, facility staff/service/slot management, appointment create/list/read/update/cancel with transactional invoices and idempotency, consent-scoped medical profiles/records, billing records, and public emergency requests/dispatch/status. Laboratory, radiology, prescriptions/dispensing, referrals/follow-ups, AI conversations, content moderation, contact inbox, notifications, audit/reporting, facility approval and staff invitation workflows are described in the API contract but remain follow-up modules.
