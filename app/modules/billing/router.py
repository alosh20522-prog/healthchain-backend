from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.idempotency import record_request, replay_if_present
from app.core.security import get_current_user, require_roles
from app.models import Appointment, AppointmentSlot, Invoice, Payment, StaffAssignment, User
from app.modules.billing.schemas import (InvoiceRead, PaymentCreate, PaymentMethod, PaymentOutcome,
                                         PaymentConfirmInput, PaymentRead, PaymentStatusUpdate)

router = APIRouter(prefix="/billing", tags=["الفواتير والمدفوعات"])


async def has_facility_billing_access(db: AsyncSession, user: User, appointment_id: UUID) -> bool:
    if user.role == "admin":
        return True
    facility_id = await db.scalar(select(AppointmentSlot.facility_id).join(
        Appointment, Appointment.slot_id == AppointmentSlot.id).where(Appointment.id == appointment_id))
    if facility_id is None:
        return False
    return (await db.scalar(select(StaffAssignment.id).where(
        StaffAssignment.account_id == user.id,
        StaffAssignment.facility_id == facility_id,
        StaffAssignment.role.in_(["manager", "secretary"]),
        StaffAssignment.status == "active"))) is not None


@router.get("/me/invoices", response_model=list[InvoiceRead], summary="عرض فواتيري")
async def my_invoices(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    query = select(Invoice).join(Appointment, Invoice.appointment_id == Appointment.id).where(Appointment.account_id == user.id)
    return list((await db.scalars(query.order_by(Invoice.issued_at.desc()))).all())


@router.get("/invoices/{invoice_id}", response_model=InvoiceRead, summary="عرض تفاصيل فاتورة")
async def get_invoice(invoice_id: UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    invoice = await db.get(Invoice, invoice_id)
    if invoice is None:
        raise HTTPException(404, "الفاتورة غير موجودة")
    appointment = await db.get(Appointment, invoice.appointment_id)
    if appointment.account_id != user.id and not await has_facility_billing_access(db, user, appointment.id):
        raise HTTPException(403, "لا تملك صلاحية الاطلاع على هذه الفاتورة")
    return invoice


@router.post("/invoices/{invoice_id}/payments", response_model=PaymentRead, status_code=201, summary="إنشاء طلب دفع")
async def create_payment(invoice_id: UUID, data: PaymentCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
                         idempotency_key: UUID = Header(alias="Idempotency-Key")):
    payload = {"invoice_id": str(invoice_id), "method": data.method.value}
    if data.transaction_reference is not None:
        payload["transaction_reference"] = data.transaction_reference
    replay = await replay_if_present(db, scope=str(user.id), operation="payment.create", key=idempotency_key,
                                     payload=payload, model=Payment)
    if replay is not None:
        return replay
    invoice = await db.scalar(select(Invoice).where(Invoice.id == invoice_id).with_for_update())
    if invoice is None:
        raise HTTPException(404, "الفاتورة غير موجودة")
    appointment = await db.get(Appointment, invoice.appointment_id)
    if appointment.account_id != user.id:
        raise HTTPException(403, "يمكن لصاحب الفاتورة فقط بدء الدفع")
    if invoice.status == "paid":
        raise HTTPException(409, "الفاتورة مدفوعة مسبقاً")
    payment = Payment(invoice_id=invoice.id, amount=invoice.total_amount, method=data.method.value,
                      transaction_reference=data.transaction_reference,
                      status="awaiting_cashier" if data.method == PaymentMethod.cash else "pending")
    db.add(payment)
    await db.flush()
    record_request(db, scope=str(user.id), operation="payment.create", key=idempotency_key,
                   payload=payload, resource_id=payment.id)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "رقم مرجع العملية مسجل مسبقاً لهذه الوسيلة")
    await db.refresh(payment)
    return payment


async def _update_payment(payment_id: UUID, data: PaymentStatusUpdate, db: AsyncSession, actor: User) -> Payment:
    payment = await db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise HTTPException(404, "عملية الدفع غير موجودة")
    invoice = await db.scalar(select(Invoice).where(Invoice.id == payment.invoice_id).with_for_update())
    if invoice is None or not await has_facility_billing_access(db, actor, invoice.appointment_id):
        raise HTTPException(403, "تأكيد الدفع متاح لموظفي المنشأة المعنية فقط")
    target_status = data.status.value
    if payment.status == "paid":
        if target_status == "paid" and (data.transaction_reference is None or data.transaction_reference == payment.transaction_reference):
            return payment
        raise HTTPException(409, "عملية الدفع المؤكدة لا يمكن تغييرها")
    if payment.status == "cancelled":
        raise HTTPException(409, "عملية الدفع الملغاة لا يمكن تغييرها")
    if target_status == "paid" and payment.method in {PaymentMethod.jaib.value, PaymentMethod.floosak.value,
                                                        PaymentMethod.onecash.value, PaymentMethod.jawali.value}:
        if data.transaction_reference is None and payment.transaction_reference is None:
            raise HTTPException(422, "يلزم إدخال رقم مرجع المحفظة قبل تأكيد الدفع")
    if data.transaction_reference is not None:
        payment.transaction_reference = data.transaction_reference.strip()
    payment.status = target_status
    if target_status == "paid":
        if invoice.status == "paid":
            raise HTTPException(409, "الفاتورة مدفوعة عبر عملية أخرى")
        invoice.status = "paid"
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "رقم مرجع العملية مسجل مسبقاً لهذه الوسيلة")
    await db.refresh(payment)
    return payment


@router.patch("/payments/{payment_id}/status", response_model=PaymentRead, summary="تحديث حالة الدفع ومرجعه")
async def update_payment_status(payment_id: UUID, data: PaymentStatusUpdate, db: AsyncSession = Depends(get_db),
                                actor: User = Depends(require_roles("admin", "manager", "secretary"))):
    """Record a verified payment outcome; wallet references are mandatory before marking paid."""
    return await _update_payment(payment_id, data, db, actor)


@router.post("/payments/{payment_id}/confirm", response_model=PaymentRead, summary="تأكيد استلام دفعة")
async def confirm_payment(payment_id: UUID, data: PaymentConfirmInput | None = None,
                          db: AsyncSession = Depends(get_db),
                          actor: User = Depends(require_roles("admin", "manager", "secretary"))):
    # Preserve the original body-less confirmation behavior for cash/card and existing clients.
    update = PaymentStatusUpdate(status=PaymentOutcome.paid,
                                 transaction_reference=data.transaction_reference if data else None)
    return await _update_payment(payment_id, update, db, actor)
