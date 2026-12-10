"""Exercise the manual e-wallet payment flow using disposable local fixtures.

Run with the API and PostgreSQL containers up:
    docker compose exec api python scripts/smoke_test_wallet_flow.py

No wallet provider is contacted and no money is transferred. All created
accounts, appointments, invoices, payments, slots, and idempotency records are
removed in a finally block.
"""

import asyncio
import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import delete, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.core.security import create_access_token, hash_password
from app.models import (
    Appointment,
    AppointmentSlot,
    Facility,
    IdempotencyRecord,
    Invoice,
    Payment,
    Service,
    StaffAssignment,
    User,
)

BASE_URL = "http://127.0.0.1:8000/api/v1"


async def create_fixture():
    marker = uuid4().hex
    patient = User(
        email=f"wallet-smoke-patient-{marker}@example.test",
        full_name="مريض دفع تجريبي",
        password_hash=hash_password(uuid4().hex + uuid4().hex),
        role="patient",
        status="active",
    )
    secretary = User(
        email=f"wallet-smoke-secretary-{marker}@example.test",
        full_name="موظف دفع تجريبي",
        password_hash=hash_password(uuid4().hex + uuid4().hex),
        role="secretary",
        status="active",
    )

    async with SessionLocal() as db:
        facility = await db.scalar(select(Facility).where(Facility.approval_status == "approved").order_by(Facility.name))
        if facility is None:
            raise RuntimeError("لا توجد منشأة معتمدة لاستخدامها في الاختبار المحلي.")
        service = await db.scalar(select(Service).where(
            Service.facility_id == facility.id, Service.is_available.is_(True)).order_by(Service.name))
        assignment = await db.scalar(select(StaffAssignment).where(
            StaffAssignment.facility_id == facility.id,
            StaffAssignment.role == "doctor",
            StaffAssignment.status == "active",
        ).order_by(StaffAssignment.id))
        if service is None or assignment is None:
            raise RuntimeError("تحتاج المنشأة إلى خدمة متاحة وطبيب نشط لإنشاء فاتورة اختبارية.")

        db.add_all([patient, secretary])
        await db.flush()
        staff_assignment = StaffAssignment(
            facility_id=facility.id,
            account_id=secretary.id,
            role="secretary",
            department_id=assignment.department_id,
            status="active",
        )
        slot = AppointmentSlot(
            facility_id=facility.id,
            assignment_id=assignment.id,
            service_id=service.id,
            starts_at=datetime.now(timezone.utc) + timedelta(days=1),
            ends_at=datetime.now(timezone.utc) + timedelta(days=1, minutes=30),
            status="booked",
        )
        db.add_all([staff_assignment, slot])
        await db.flush()
        appointment = Appointment(account_id=patient.id, slot_id=slot.id,
                                  status="booked", reason="اختبار دفع محلي بلا تحصيل")
        db.add(appointment)
        await db.flush()
        invoice = Invoice(appointment_id=appointment.id, total_amount=service.price, status="unpaid")
        db.add(invoice)
        await db.commit()
        return {
            "patient_id": patient.id,
            "secretary_id": secretary.id,
            "slot_id": slot.id,
            "appointment_id": appointment.id,
            "invoice_id": invoice.id,
            "patient_token": create_access_token(patient),
            "secretary_token": create_access_token(secretary),
            "marker": marker,
        }


def request(method: str, path: str, token: str, payload: dict | None = None,
            idempotency_key: str | None = None) -> tuple[int, dict]:
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    req = urllib.request.Request(BASE_URL + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as exc:
        return exc.code, json.load(exc)


async def cleanup(fixture: dict) -> None:
    async with SessionLocal() as db:
        await db.execute(delete(IdempotencyRecord).where(
            IdempotencyRecord.scope == str(fixture["patient_id"])))
        await db.execute(delete(Payment).where(Payment.invoice_id == fixture["invoice_id"]))
        await db.execute(delete(Invoice).where(Invoice.id == fixture["invoice_id"]))
        await db.execute(delete(Appointment).where(Appointment.id == fixture["appointment_id"]))
        await db.execute(delete(AppointmentSlot).where(AppointmentSlot.id == fixture["slot_id"]))
        await db.execute(delete(StaffAssignment).where(
            StaffAssignment.account_id == fixture["secretary_id"], StaffAssignment.role == "secretary"))
        await db.execute(delete(User).where(User.id.in_([fixture["patient_id"], fixture["secretary_id"]])))
        await db.commit()


async def main() -> None:
    fixture = await create_fixture()
    try:
        invoice_id = str(fixture["invoice_id"])
        payment_status, payment = request(
            "POST",
            f"/billing/invoices/{invoice_id}/payments",
            fixture["patient_token"],
            {"method": "jaib"},
            str(uuid4()),
        )
        if payment_status != 201 or payment.get("status") != "pending":
            raise AssertionError(f"إنشاء طلب jaib لم يرجع 201/pending: {payment_status} {payment}")
        payment_id = payment["id"]
        print("PASS: طلب jaib التجريبي أُنشئ بحالة pending، بلا اتصال بمحفظة.")

        missing_reference_status, _ = request(
            "PATCH", f"/billing/payments/{payment_id}/status", fixture["secretary_token"],
            {"status": "paid"},
        )
        if missing_reference_status != 422:
            raise AssertionError(f"توقعنا 422 عند اعتماد المحفظة بلا مرجع؛ حصلنا على {missing_reference_status}.")
        print("PASS: النظام رفض اعتماد عملية المحفظة من دون transaction_reference (422).")

        reference = f"TEST-JAIB-{fixture['marker'][:12]}"
        paid_status, paid_payment = request(
            "PATCH", f"/billing/payments/{payment_id}/status", fixture["secretary_token"],
            {"status": "paid", "transaction_reference": reference},
        )
        if paid_status != 200 or paid_payment.get("status") != "paid" or paid_payment.get("transaction_reference") != reference:
            raise AssertionError(f"لم يُحفظت الحالة/المرجع: {paid_status} {paid_payment}")
        invoice_status, invoice = request(
            "GET", f"/billing/invoices/{invoice_id}", fixture["patient_token"])
        if invoice_status != 200 or invoice.get("status") != "paid":
            raise AssertionError(f"لم تتحدث حالة الفاتورة إلى paid: {invoice_status} {invoice}")
        print("PASS: حُفظ المرجع TEST-JAIB-* وأصبحت الدفعة والفاتورة paid بعد التأكيد التجريبي.")
        print("تنبيه: هذه حالة اختبار يدوية فقط؛ لم يحدث تحصيل حقيقي.")
    finally:
        await cleanup(fixture)
        print("تم حذف سجلات الاختبار المؤقتة من قاعدة البيانات.")


if __name__ == "__main__":
    asyncio.run(main())
