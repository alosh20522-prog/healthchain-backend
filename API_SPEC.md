# Wasil Platform API Contract

Version: `v1`

Base URL: `/api/v1`

OpenAPI: `/docs` and `/openapi.json`
IDs are UUIDs. Timestamps are ISO-8601 with a timezone; clients should send UTC (`Z`). Request bodies reject unknown fields. Protected requests use `Authorization: Bearer <access_token>`.

This contract was derived from `ERD_Final.drawio`, the activity/state diagrams, and the Flutter–FastAPI–PostgreSQL sequence diagram in the supplied archive. **Implemented** means the route is present in this codebase. **Planned** describes entities/workflows in the diagrams and must not be assumed to exist in the running API yet.

## Shared behavior

- List endpoints use `limit`/`offset` or a bounded `limit`; default page size is 50 and maximum is 100 unless stated otherwise.
- Errors have the shape `{"error":{"code":"...","message":"رسالة بالعربية","details":[]},"request_id":"..."}`. Send `X-Request-ID` to correlate a request; otherwise the server generates one.
- `401` means authentication is missing/invalid, `403` means authenticated but unauthorized, `404` means the resource is absent, `409` means a state/uniqueness conflict, and `422` means request validation failed.
- Critical create routes use `Idempotency-Key: <UUID>`. For appointment booking the header is optional: the server generates a UUID when omitted and returns it in the response header. Repeating a key with the same account and same body returns the original resource; reusing it with a different body returns `409`.
- Public facility search only returns facilities with `approval_status=approved`. A newly submitted facility remains pending until reviewed.

## Authentication and accounts — Implemented

| Method and path | Access | Request | Success | Behavior and errors |
|---|---|---|---|---|
| `POST /auth/register` | Public | `{email, phone?, full_name, password}`; password 10–128 chars | `201 User` | Creates a `patient` account only. Role cannot be supplied. `409` if email/phone is already used. |
| `POST /auth/login` | Public | `{email, password}` | `200 {access_token, token_type, expires_in, user}` | Issues a short-lived JWT Bearer token. Invalid credentials return `401`. |
| `GET /auth/me` | Bearer | — | `200 User` | Returns the authenticated account. |
| `GET /users/me` | Bearer (patient, doctor, admin or employee) | — | `200 User` | Dedicated Users section in Swagger; includes the current role for role-aware UI. |
| `PATCH /users/me` | Bearer | `{full_name?, phone?}` | `200 User` | Updates only the caller's own profile fields; role cannot be changed here. |
| `GET /users` | Admin | `limit?, offset?, role?, status?` | `200 User[]` | Lists/filter accounts for administration. |
| `GET /users/{user_id}` | Account owner or admin | — | `200 User` | Reads a user account; other authenticated accounts receive `403`. |
| `PATCH /users/{user_id}/status` | Admin | `{status: "active" | "suspended"}` | `200 User` | Activates/suspends an account. Admin cannot suspend their own current account. |
| `POST /users/doctor` | Admin or manager assigned to the target facility | `{facility_id, email, phone?, full_name, temporary_password, department_id?, license_number, specialty, qualification}` | `201 User` | Creates a doctor profile and staff assignment together. Public users cannot self-create professional roles. Duplicate email/license returns `409`. |
| `POST /users/{user_id}/doctor-assignment` | Admin or manager assigned to the target facility | `{facility_id, department_id?, license_number, specialty, qualification}` | `201 User` | Assigns an existing active patient account as a doctor at a facility; preserves its login credentials. The account cannot assign itself. Its global role becomes `doctor`. |

`User` fields: `id, email, phone, full_name, role, status`. Public registration cannot create employee or admin roles. The initial admin is provisioned through the CLI; later staff accounts are created by a facility manager/admin.

## AI symptom guidance — Implemented (rule-based prototype)

| Method and path | Access | Request | Success | Behavior and limits |
|---|---|---|---|---|
| `POST /assistant/triage` | Public | `{symptoms: string[], age?, duration_days?}` | `200 {urgency, recommended_department, advice, emergency, disclaimer}` | Applies transparent keyword rules to suggest a department and flag selected emergency phrases. It does not diagnose, call an external AI service, or store submitted symptoms. A clinician must assess the patient; emergency symptoms should be referred to local emergency services immediately. |
| `POST /assistant/chat` | Public | `{message: string}` | `200 {answer, medical_only, disclaimer}` | Conversational medical information endpoint. Uses the configured OpenAI-compatible chat completions provider, with a system instruction to stay within medicine/health topics and surface emergency warnings. Returns `503` until `MEDICAL_AI_API_KEY` is configured. Responses are informational, not diagnoses or prescriptions. |

## Laboratory, prescriptions, and follow-up — Implemented (initial workflows)

| Method and path | Access | Request / response | Behavior |
|---|---|---|---|
| `POST /lab/orders` | Facility doctor | `{patient_account_id, facility_id, test_name, clinical_notes?}` | Creates a lab request for an assigned facility. |
| `GET /lab/orders` | Patient sees own; assigned lab/doctor staff see facility requests; admin sees all | `200 LabOrder[]` | Lists requests by role and assignment. |
| `POST /lab/orders/{order_id}/result` | Assigned lab manager/technician | `{result_text}` | Records a result and completes the request. |
| `POST /clinical/prescriptions` | Facility doctor | `{patient_account_id, facility_id, medication, instructions}` | Creates an electronic prescription record. |
| `GET /clinical/prescriptions/me` | Authenticated patient | `200 Prescription[]` | Lists the patient's prescriptions. |
| `POST /clinical/follow-ups` | Facility doctor | `{patient_account_id, appointment_id?, due_at, notes?}` | Creates a future follow-up. |
| `GET /clinical/follow-ups/me` | Authenticated user | `200 FollowUp[]` | Patient sees own follow-ups; staff see follow-ups they created. |

## Hospitals, departments, staff, and services — Implemented

| Method and path | Access | Query/body | Success | Behavior and errors |
|---|---|---|---|---|
| `GET /facilities` | Public | `q?, type?, limit?, offset?` | `200 Facility[]` | Searches approved hospitals, clinics, labs, radiology centers, or pharmacies. |
| `GET /facilities/{facility_id}` | Public | — | `200 Facility` | Details of one approved facility; otherwise `404`. |
| `GET /facilities/{facility_id}/departments` | Public | — | `200 Department[]` | Active departments. |
| `GET /facilities/{facility_id}/services` | Public | `department_id?` | `200 Service[]` | Available services and displayed price. |
| `GET /facilities/{facility_id}/slots` | Public | `service_id?, starts_after?, limit?` | `200 Slot[]` | Available future appointment slots. |
| `GET /facilities/{facility_id}/doctors` | Public | `department_id?` | `200 Doctor[]` | Active doctors assigned to the facility, with public profile fields. |
| `POST /facilities` | Bearer | `{name, type, address, phone, latitude?, longitude?}` | `201 Facility` | Submits a facility in `pending` state for review. |
| `GET /facilities/admin/review-queue` | Admin | `limit?` | `200 Facility[]` | Lists pending facility submissions. |
| `PATCH /facilities/{facility_id}/approval` | Admin | `{approval_status: "approved" | "rejected"}` | `200 Facility` | Approves or rejects a pending facility. |
| `POST /facilities/{facility_id}/departments` | Admin or that facility's manager | `{name, type?}` | `201 Department` | Creates a department. |
| `POST /facilities/{facility_id}/staff` | Admin or that facility's manager | `{email, phone?, full_name, temporary_password, role, department_id?, license_number?, specialty?, qualification?}` | `201 User` | Creates a staff account and facility assignment. For `doctor`, license, specialty and qualification are required. Existing accounts must be handled through invitations (invitation workflow is planned). |
| `POST /facilities/{facility_id}/services` | Admin or that facility's manager | `{name, type?, department_id?, description?, price}` | `201 Service` | Creates an available service with a price. |
| `POST /facilities/{facility_id}/slots` | Admin or that facility's manager | `{assignment_id, service_id, starts_at, ends_at}` | `201 Slot` | Creates a timezone-aware slot. End must be after start. |

`Facility`: `id, name, type, address, phone, latitude, longitude, approval_status`. `Department`: `id, facility_id, name, type, status`. `Service`: `id, facility_id, department_id, name, type, description, price, is_available`. `Slot`: `id, facility_id, assignment_id, service_id, starts_at, ends_at, status`.

## Appointments — Implemented

| Method and path | Access | Request | Success | Behavior and errors |
|---|---|---|---|---|
| `POST /me/appointments` | Bearer patient | `{slot_id, reason?}`; optional `Idempotency-Key` | `201 Appointment` | The UI sends the selected option's hidden `slot_id`; if no key is sent, the API generates one and returns it in the `Idempotency-Key` response header. The server locks the slot, confirms facility/service availability, reserves it and creates an invoice snapshot in one transaction. `409` if unavailable. |
| `GET /me/appointments` | Bearer | — | `200 Appointment[]` | Patient gets own bookings. Staff accounts see bookings tied to their own staff assignment. |
| `GET /me/appointments/{appointment_id}` | Owner, assigned doctor, or admin | — | `200 Appointment` | Returns booking details; unauthorized access returns `403`. |
| `PUT /me/appointments/{appointment_id}` | Owner, assigned doctor, or admin | `{slot_id, reason?}` | `200 Appointment` | Rebooks to an available slot; locks the replacement slot, updates an unpaid invoice snapshot, and releases the old slot atomically. Terminal statuses cannot be changed. |
| `PATCH /me/appointments/{appointment_id}` | Owner, assigned doctor, or admin | `{status: "cancelled" | "confirmed"}` | `200 Appointment` | Cancellation frees the slot; confirmation is limited to facility staff/admin. |
| `DELETE /me/appointments/{appointment_id}` | Owner, assigned doctor, or admin | — | `204` | Cancels the appointment and frees its slot. Repeated/terminal cancellation returns `409`. |

`Appointment`: `id, account_id, slot_id, status, reason, created_at`. Booking statuses currently used: `booked`, `confirmed`, `cancelled`, `completed`, `no_show`.

## Invoices and payments — payment records implemented; provider integration is not included

| Method and path | Access | Request | Success | Behavior and errors |
|---|---|---|---|---|
| `GET /billing/me/invoices` | Bearer | — | `200 Invoice[]` | Lists invoices for the caller's appointments. |
| `GET /billing/invoices/{invoice_id}` | Owner or admin/facility manager/secretary | — | `200 Invoice` | Returns invoice snapshot. Other users receive `403`. |
| `POST /billing/invoices/{invoice_id}/payments` | Invoice owner | `{method: "cash" | "card" | "wallet" | "jaib" | "floosak" | "onecash" | "jawali", transaction_reference?}` plus `Idempotency-Key` | `201 Payment` | Opens a payment record. Wallet selection creates a `pending` record; cash is `awaiting_cashier`. The API does not contact or charge a wallet provider. |
| `PATCH /billing/payments/{payment_id}/status` | Admin, assigned facility manager, or secretary | `{status: "paid" | "failed" | "cancelled", transaction_reference?}` | `200 Payment` | Records a manually verified outcome. A wallet cannot become `paid` without a transaction reference. `method + transaction_reference` is unique. |
| `POST /billing/payments/{payment_id}/confirm` | Admin, assigned facility manager, or secretary | Optional `{status: "paid", transaction_reference?}` | `200 Payment` | Backward-compatible confirmation endpoint; wallet payments require a transaction reference. Successful confirmation marks the invoice paid. |

`Payment` fields include `id, invoice_id, amount, method, status, transaction_reference, created_at`. The supported wallet method values are API/schema options only. Real collection, provider callbacks, reversals, and automated reconciliation require a contracted and legally authorized provider integration. Do not treat a client-supplied reference as proof of payment; authorized staff must verify it against provider records before confirmation.

Before enabling any listed wallet in a live service, verify current authorization and requirements with the relevant regulator and provider. A Central Bank of Yemen (Aden head office) notice dated 2024-06-26 directed banks and exchange companies not to deal with named unlicensed wallets, including Jaib, Jawali, and Floosak; the notice is [here](https://cby-ye.com/files/667c32dabd223.pdf). This project does not determine current licensing status and does not activate a live integration.

## Medical profiles, records, and consent — Implemented

| Method and path | Access | Request | Success | Behavior and errors |
|---|---|---|---|---|
| `GET /medical-records/me/profile` | Bearer patient | — | `200 MedicalProfile` | Returns the caller's profile; `404` if not created. |
| `PUT /medical-records/me/profile` | Bearer patient | `{blood_type?, allergies?}` | `200 MedicalProfile` | Creates or replaces the caller's profile. |
| `POST /medical-records/me/grants` | Bearer patient | `{doctor_account_id, expires_at?}` | `201 Grant` | Grants the named doctor access; expiry must include timezone. |
| `DELETE /medical-records/me/grants/{doctor_account_id}` | Bearer patient | — | `204` | Revokes that doctor's access. |
| `GET /medical-records/patients/{patient_id}` | Patient themself, granted doctor, or admin | — | `200 MedicalRecord[]` | Checks the current grant and expiry before returning records. |
| `POST /medical-records` | Granted doctor or admin | `{patient_account_id, facility_id, title, notes}` | `201 MedicalRecord` | Creates a clinical note only if the grant is active and the doctor has an active assignment to the facility. |

The permission check uses explicit patient consent for clinician access. The audit trail for each read/write and the full encounter/diagnosis model from the ERD are planned follow-up work.

## Emergency and ambulance dispatch — Implemented

| Method and path | Access | Request | Success | Behavior and errors |
|---|---|---|---|---|
| `POST /emergency/requests` | Public; Bearer optional | `{location_description, latitude?, longitude?, requester_name?, requester_phone?}` plus `Idempotency-Key` | `201 EmergencyRequest` | Allows a visitor to request an ambulance without an account; records initial status. |
| `GET /emergency/requests/{request_id}` | Public tracking by unguessable UUID | — | `200 EmergencyRequest` | Returns request location and current status for tracking. |
| `POST /emergency/requests/{request_id}/dispatch` | Emergency role or admin | `{facility_id, ambulance_id, crew_id}` plus `Idempotency-Key` | `201 Assignment` | Locks request, ambulance and crew; assigns only available resources from the selected facility. |
| `PATCH /emergency/requests/{request_id}/status` | Emergency, crew, or admin | `{status: dispatched | on_scene | transporting | completed | cancelled}` | `200 EmergencyRequest` | Updates status and appends a history row. |

## Health — Implemented

| Method and path | Access | Success | Behavior |
|---|---|---|---|
| `GET /` | Public | `200 {name, version, docs}` | Service identity and docs link. |
| `GET /health/live` | Public | `200 {status: "alive"}` | Process liveness check; does not test PostgreSQL. |

## Seed data and production data quality

- `scripts/seed_core_catalog.py` idempotently adds department rows to existing facilities and links clearly fictional demo doctor accounts to the relevant facility and department. It only creates doctor accounts when `SEED_DEMO_DOCTOR_PASSWORD` is configured; it uses `example.test` emails and `DEMO-...` license values.
- These are test fixtures, not real clinicians, license numbers, or facility-verified directory data. Replace/curate them from authorized facility records before production use. Seeded hospital contact information also needs facility verification.
- Run migrations first, optionally seed the hospital directory, then run `python scripts/seed_core_catalog.py` inside the API container. See README for commands.

## Diagram-driven endpoint groups — Planned, not exposed yet

These requirements are visible in the ERD/workflow diagrams. They are the next modules to implement; no route is claimed live until it appears in `/openapi.json`.

| Module | Proposed endpoints and purpose |
|---|---|
| Facility registration requests and staff invitations | `POST /facility-registration-requests`, `GET /admin/facility-registration-requests`, `POST /facilities/{id}/staff-invitations`, `POST /staff-invitations/{token}/accept`. Invitation tokens are single-use and stored hashed. |
| Doctor directory | `GET /doctors`, `GET /doctors/{doctor_id}`; global public search by specialty/facility. Facility-scoped doctor listings are implemented. |
| Appointment operations | `POST /appointments/{id}/check-in`, `POST /appointments/{id}/no-show`; facility staff only. |
| Encounters and diagnosis | `POST /encounters`, `GET /encounters/{id}`, `PATCH /encounters/{id}`, `POST /encounters/{id}/diagnoses`, `GET /medical-records/patients/{id}/encounters`; assigned clinician and consent policies apply. |
| Laboratory | `GET /lab-tests`, `POST /encounters/{id}/lab-requests`, `GET /lab-requests/{id}`, `PATCH /lab-requests/{id}/items/{item_id}`, `POST /lab-items/{id}/results`, `POST /lab-results/{id}/verify`; request by treating clinician, result entry by lab technician, verification by lab manager. |
| Radiology | `POST /encounters/{id}/radiology-orders`, `GET /radiology-orders/{id}`, `POST /radiology-orders/{id}/reports`, `POST /radiology-reports/{id}/verify`; clinician ordering, radiology staff reporting, authorized result access. |
| Prescriptions and pharmacy | `POST /encounters/{id}/prescriptions`, `GET /prescriptions/{id}`, `POST /prescriptions/{id}/items`, `POST /prescription-items/{id}/dispensations`, `GET /me/prescriptions`; treating doctor issues and pharmacy staff records dispensing. |
| Referrals and follow-ups | `POST /encounters/{id}/referrals`, `GET /me/referrals`, `PATCH /referrals/{id}`, `POST /encounters/{id}/follow-ups`, `GET /me/follow-ups`, `PATCH /follow-ups/{id}`. |
| AI assistant | `POST /ai/conversations`, `GET /ai/conversations`, `POST /ai/conversations/{id}/messages`, `GET /ai/conversations/{id}/messages`, `POST /ai/conversations/{id}/close`; informational triage only, never a definitive diagnosis or emergency substitute. |
| Health education and contact | `GET /health-articles`, `GET /first-aid-guides`, `POST /admin/health-articles`, `POST /admin/first-aid-guides`, `POST /contact-messages`, `GET /admin/contact-messages`, `POST /admin/contact-messages/{id}/reply`. Publishing requires moderation. |
| Notifications and administration | `GET /me/notifications`, `PATCH /me/notifications/{id}/read`, `GET /admin/audit-logs`, `GET /admin/reports/*`; access scoped to the owner or explicitly authorized administrators. |
