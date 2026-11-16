from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.idempotency import record_request, replay_if_present
from app.core.security import get_current_user
from app.models import Appointment, AppointmentSlot, Facility, Invoice, Service, StaffAssignment, User
from app.modules.appointments.schemas import AppointmentCreate, AppointmentRead, AppointmentUpdate

router = APIRouter(prefix="/me/appointments", tags=["المواعيد"])


@router.post("", response_model=AppointmentRead, status_code=status.HTTP_201_CREATED, summary="إنشاء موعد وحجز فترة متاحة",
             responses={201: {"headers": {"Idempotency-Key": {"description": "مفتاح UUID مولّد للطلب", "schema": {"type": "string", "format": "uuid"}}}}})
async def create_appointment(data: AppointmentCreate, response: Response, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user),
                            idempotency_key: UUID | None = Header(default=None, alias="Idempotency-Key")):
    idempotency_key = idempotency_key or uuid4()
    response.headers["Idempotency-Key"] = str(idempotency_key)
    payload = data.model_dump(mode="json")
    replay = await replay_if_present(db, scope=str(user.id), operation="appointment.create", key=idempotency_key,
                                     payload=payload, model=Appointment)
    if replay is not None:
        return replay
    existing = await db.scalar(select(Appointment).where(
        Appointment.account_id == user.id,
        Appointment.slot_id == data.slot_id,
        Appointment.status.in_(["booked", "confirmed"]),
    ))
    if existing is not None:
        if existing.reason != data.reason:
            raise HTTPException(409, "هذا الموعد محجوز بالفعل. اختر موعداً آخر من القائمة.")
        record_request(db, scope=str(user.id), operation="appointment.create", key=idempotency_key,
                       payload=payload, resource_id=existing.id)
        await db.commit()
        return existing
    slot = await db.scalar(select(AppointmentSlot).where(AppointmentSlot.id == data.slot_id).with_for_update())
    if slot is None or slot.status != "available":
        raise HTTPException(409, "الموعد لم يعد متاحاً. اختر موعداً آخر من القائمة.")
    facility = await db.get(Facility, slot.facility_id)
    service = await db.scalar(select(Service).where(Service.id == slot.service_id, Service.is_available.is_(True)))
    if facility is None or facility.approval_status != "approved" or service is None:
        raise HTTPException(409, "الخدمة أو المنشأة غير متاحة")
    appointment = Appointment(account_id=user.id, slot_id=slot.id, reason=data.reason)
    db.add(appointment)
    await db.flush()
    db.add(Invoice(appointment_id=appointment.id, total_amount=service.price, status="unpaid"))
    record_request(db, scope=str(user.id), operation="appointment.create", key=idempotency_key,
                   payload=payload, resource_id=appointment.id)
    slot.status = "booked"
    await db.commit()
    await db.refresh(appointment)
    return appointment


@router.get("", response_model=list[AppointmentRead], summary="عرض مواعيدي")
async def list_appointments(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    query = select(Appointment).where(Appointment.account_id == user.id)
    if user.role in {"doctor", "secretary", "manager", "admin"}:
        assignments = select(StaffAssignment.id).where(StaffAssignment.account_id == user.id, StaffAssignment.status == "active")
        slots = select(AppointmentSlot.id).where(AppointmentSlot.assignment_id.in_(assignments))
        query = select(Appointment).where((Appointment.account_id == user.id) | Appointment.slot_id.in_(slots))
    return list((await db.scalars(query.order_by(Appointment.created_at.desc()))).all())


async def get_authorized_appointment(db: AsyncSession, user: User, appointment_id: UUID) -> tuple[Appointment, AppointmentSlot]:
    row = await db.execute(select(Appointment, AppointmentSlot).join(AppointmentSlot, Appointment.slot_id == AppointmentSlot.id)
                           .where(Appointment.id == appointment_id))
    result = row.first()
    if result is None:
        raise HTTPException(404, "الموعد غير موجود")
    appointment, slot = result
    authorized = appointment.account_id == user.id or user.role == "admin"
    if user.role in {"doctor", "secretary", "manager"}:
        assignment = await db.scalar(select(StaffAssignment.id).where(StaffAssignment.id == slot.assignment_id,
            StaffAssignment.account_id == user.id, StaffAssignment.status == "active"))
        authorized = authorized or assignment is not None
    if not authorized:
        raise HTTPException(403, "لا تملك صلاحية الوصول إلى هذا الموعد")
    return appointment, slot


@router.get("/{appointment_id}", response_model=AppointmentRead, summary="عرض تفاصيل موعد")
async def get_appointment(appointment_id: UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    appointment, _ = await get_authorized_appointment(db, user, appointment_id)
    return appointment


@router.put("/{appointment_id}", response_model=AppointmentRead, summary="تعديل موعد أو إعادة جدولته")
async def update_appointment(appointment_id: UUID, data: AppointmentCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    appointment, old_slot = await get_authorized_appointment(db, user, appointment_id)
    if appointment.status in {"cancelled", "completed", "no_show"}:
        raise HTTPException(409, "لا يمكن تعديل موعد بهذه الحالة")
    if data.slot_id != old_slot.id:
        new_slot = await db.scalar(select(AppointmentSlot).where(AppointmentSlot.id == data.slot_id).with_for_update())
        if new_slot is None or new_slot.status != "available":
            raise HTTPException(409, "الفترة الجديدة غير متاحة")
        new_service = await db.scalar(select(Service).where(Service.id == new_slot.service_id, Service.is_available.is_(True)))
        if new_service is None:
            raise HTTPException(409, "الخدمة غير متاحة")
        old_slot.status = "available"
        new_slot.status = "booked"
        appointment.slot_id = new_slot.id
        invoice = await db.scalar(select(Invoice).where(Invoice.appointment_id == appointment.id).with_for_update())
        if invoice and invoice.status == "unpaid":
            invoice.total_amount = new_service.price
    appointment.reason = data.reason
    await db.commit()
    await db.refresh(appointment)
    return appointment


@router.patch("/{appointment_id}", response_model=AppointmentRead, summary="تحديث حالة الموعد")
async def patch_appointment(appointment_id: UUID, data: AppointmentUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    appointment, slot = await get_authorized_appointment(db, user, appointment_id)
    if data.status == "confirmed" and user.role not in {"doctor", "secretary", "manager", "admin"}:
        raise HTTPException(403, "تأكيد الموعد متاح للمنشأة فقط")
    if data.status == "cancelled":
        if appointment.status in {"cancelled", "completed", "no_show"}:
            raise HTTPException(409, "الموعد لا يمكن إلغاؤه في حالته الحالية")
        slot.status = "available"
    appointment.status = data.status
    await db.commit()
    await db.refresh(appointment)
    return appointment


@router.delete("/{appointment_id}", status_code=204, summary="إلغاء موعد")
async def cancel_appointment(appointment_id: UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    appointment, slot = await get_authorized_appointment(db, user, appointment_id)
    if appointment.status in {"cancelled", "completed", "no_show"}:
        raise HTTPException(409, "الموعد لا يمكن إلغاؤه في حالته الحالية")
    appointment.status = "cancelled"
    slot.status = "available"
    await db.commit()
