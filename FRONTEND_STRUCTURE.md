# Flutter application structure — Wasil Platform

The supplied sequence diagram explicitly shows Flutter as the client. Organize the app by feature, with shared networking/authentication and role-based navigation rather than one large screen tree.

```text
lib/
  app/
    app.dart
    router.dart
    theme/
    localization/
  core/
    api/                 # Dio client, DTO serialization, request IDs, error mapping
    auth/                # token store, session provider, role/permission guards
    widgets/             # shared buttons, forms, loading/error/empty states
    location/
  features/
    landing/
    auth/
    facilities/
    appointments/
    billing/
    medical_records/
    laboratory/
    radiology/
    prescriptions/
    referrals/
    emergency/
    assistant/
    education/
    notifications/
    contact/
    facility_admin/
    system_admin/
```

## Screen names and routes

| App route | Page | Who can use it |
|---|---|---|
| `/` | Home and service categories | Visitor and signed-in users |
| `/facilities` | Hospital/clinic search and filters | Public |
| `/facilities/:id` | Facility overview | Public |
| `/facilities/:id/departments` | Departments and clinic list | Public |
| `/facilities/:id/services` | Services, labs, radiology, prices | Public |
| `/doctors` and `/doctors/:id` | Doctor directory/profile | Public (directory API planned) |
| `/auth/login` | Sign in | Public |
| `/auth/register` | Patient registration | Public |
| `/appointments/book` | Choose service, doctor/slot, reason, confirm | Signed-in patient |
| `/appointments` and `/appointments/:id` | My bookings, details, reschedule/cancel | Patient; clinician sees assigned schedule |
| `/billing/invoices` and `/billing/invoices/:id` | Invoice and payment status | Invoice owner |
| `/medical-record` | My profile, allergies, blood type, records | Patient |
| `/medical-record/consents` | Grant/revoke doctor access | Patient |
| `/medical-record/patients/:id` | Authorized patient's records | Granted clinician |
| `/emergency/request` | Emergency request form with location | Visitor or signed-in user |
| `/emergency/track/:id` | Request status and dispatch updates | Requester/authorized operations |
| `/staff/today` | Today's schedule and patient queue | Doctor/secretary |
| `/staff/encounters/:id` | Encounter, diagnosis, orders, prescription | Assigned clinician (API planned) |
| `/staff/lab/requests` | Lab work queue and result entry | Lab technicians (API planned) |
| `/staff/radiology/orders` | Imaging queue and reporting | Radiology staff (API planned) |
| `/staff/pharmacy/dispensing` | Prescription verification and dispensing | Pharmacist (API planned) |
| `/facility/dashboard` | Facility metrics and operations | Facility manager |
| `/facility/departments` | Department management | Facility manager |
| `/facility/services` | Service and pricing management | Facility manager |
| `/facility/schedule` | Staff availability and slot management | Facility manager |
| `/facility/staff` | Staff assignments and invitations | Facility manager |
| `/emergency/operations` | Incoming requests, ambulance and crew dispatch | Emergency role |
| `/admin/facilities/review` | Facility approval queue | System admin |
| `/admin/accounts` | Accounts, roles, access management | System admin |
| `/admin/audit` | Audit logs and reports | System admin (API planned) |
| `/assistant/chat` | Medical information chat with clear safety boundaries | Signed-in user (API planned) |
| `/education/articles` and `/education/first-aid` | Health articles and offline first-aid guide | Public |
| `/contact` | Contact/support form | Public |
| `/notifications` | User notifications | Signed-in user |

The app should show only public browsing and emergency request to guests. Any booking, medical record, prescription, payment, or other personal operation must pass the login/consent guard. Hide unsupported staff pages until their API module is implemented; avoid hard-coded mock success states.

## Booking interaction (Flutter)

No Flutter source project is present in this backend workspace. In the client, keep the slot UUID inside the selected model and render only its localized date/time. Generate one UUID per booking action and reuse it for retries of that same action; never show the key or slot ID as a text field.

```dart
// Dependencies: dio, uuid, intl
class AppointmentSlotOption {
  const AppointmentSlotOption({required this.id, required this.startsAt, required this.endsAt});
  final String id; // Internal value; do not render this string.
  final DateTime startsAt;
  final DateTime endsAt;
}

DropdownButtonFormField<AppointmentSlotOption>(
  value: selectedSlot,
  decoration: const InputDecoration(labelText: 'اختر التاريخ والوقت'),
  items: slots.map((slot) => DropdownMenuItem(
    value: slot,
    child: Text(DateFormat('EEEE، d MMMM، hh:mm a', 'ar').format(slot.startsAt.toLocal())),
  )).toList(),
  onChanged: (slot) => setState(() => selectedSlot = slot),
)

class BookingAttempt {
  BookingAttempt(this.slot, this.reason) : idempotencyKey = const Uuid().v4();
  final AppointmentSlotOption slot;
  final String? reason;
  final String idempotencyKey;
}

Future<void> submitBooking(BookingAttempt attempt) async {
  await dio.post('/api/v1/me/appointments',
    data: {'slot_id': attempt.slot.id, 'reason': attempt.reason},
    options: Options(headers: {'Idempotency-Key': attempt.idempotencyKey}),
  );
}
```

Create one `BookingAttempt` when the user confirms a booking and reuse that same object for network retries. Create a fresh attempt only after changing the selection or starting another booking. Disable the submit button while the request is in flight. On `409`, refresh the available slots and show: «الموعد لم يعد متاحاً. اختر موعداً آخر من القائمة.» For invalid/missing slot selection, show «يرجى اختيار موعد متاح من القائمة.» The API can generate the key when the header is omitted, but client-generated keys let it safely replay the same booking after a timeout.
