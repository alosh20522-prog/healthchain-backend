from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.idempotency import record_request, replay_if_present
from app.core.security import get_current_user, require_roles
from app.models import Appointment, AppointmentSlot, Invoice, Payment, StaffAssignment, User
from app.modules.billing.schemas import InvoiceRead, PaymentCreate, PaymentRead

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
    payload = {"invoice_id": str(invoice_id), "method": data.method}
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
    payment = Payment(invoice_id=invoice.id, amount=invoice.total_amount, method=data.method,
                      status="pending" if data.method != "cash" else "awaiting_cashier")
    db.add(payment)
    await db.flush()
    record_request(db, scope=str(user.id), operation="payment.create", key=idempotency_key,
                   payload=payload, resource_id=payment.id)
    await db.commit()
    await db.refresh(payment)
    return payment


@router.post("/payments/{payment_id}/confirm", response_model=PaymentRead, summary="تأكيد استلام دفعة")
async def confirm_payment(payment_id: UUID, db: AsyncSession = Depends(get_db), actor: User = Depends(require_roles("admin", "manager", "secretary"))):
    payment = await db.scalar(select(Payment).where(Payment.id == payment_id).with_for_update())
    if payment is None:
        raise HTTPException(404, "عملية الدفع غير موجودة")
    invoice = await db.scalar(select(Invoice).where(Invoice.id == payment.invoice_id).with_for_update())
    if invoice is None or not await has_facility_billing_access(db, actor, invoice.appointment_id):
        raise HTTPException(403, "تأكيد الدفع متاح لموظفي المنشأة المعنية فقط")
    if payment.status == "paid":
        return payment
    payment.status = "paid"
    invoice.status = "paid"
    await db.commit()
    await db.refresh(payment)
    return payment
