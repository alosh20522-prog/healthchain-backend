from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.schemas import APIModel
from app.core.security import get_current_user
from app.models import FollowUp, LabOrder, LabResult, Prescription, StaffAssignment, User

router = APIRouter(tags=["المختبر والوصفات والمتابعة"])


class LabOrderInput(APIModel):
    patient_account_id: UUID
    facility_id: UUID
    test_name: str = Field(min_length=2, max_length=200)
    clinical_notes: str | None = Field(default=None, max_length=4000)


class ResultInput(APIModel):
    result_text: str = Field(min_length=1, max_length=20000)


class PrescriptionInput(APIModel):
    patient_account_id: UUID
    facility_id: UUID
    medication: str = Field(min_length=2, max_length=200)
    instructions: str = Field(min_length=1, max_length=4000)


class FollowUpInput(APIModel):
    patient_account_id: UUID
    appointment_id: UUID | None = None
    due_at: datetime
    notes: str | None = Field(default=None, max_length=4000)


async def require_assignment(db: AsyncSession, user: User, facility_id: UUID, roles: set[str]):
    if user.role == "admin":
        return
    assignment = await db.scalar(select(StaffAssignment.id).where(
        StaffAssignment.account_id == user.id, StaffAssignment.facility_id == facility_id,
        StaffAssignment.role.in_(roles), StaffAssignment.status == "active"))
    if assignment is None:
        raise HTTPException(403, "لا تملك صلاحية ضمن هذه المنشأة")


@router.post("/lab/orders", status_code=201, summary="الطبيب يطلب فحصًا للمريض")
async def create_lab_order(data: LabOrderInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_assignment(db, user, data.facility_id, {"doctor"})
    order = LabOrder(doctor_account_id=user.id, **data.model_dump())
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return order


@router.get("/lab/orders", summary="عرض طلبات المختبر حسب صلاحية المستخدم")
async def list_lab_orders(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role == "patient":
        query = select(LabOrder).where(LabOrder.patient_account_id == user.id)
    elif user.role == "admin":
        query = select(LabOrder)
    else:
        facilities = select(StaffAssignment.facility_id).where(StaffAssignment.account_id == user.id,
            StaffAssignment.status == "active", StaffAssignment.role.in_({"lab_manager", "lab_technician", "doctor", "manager"}))
        query = select(LabOrder).where(LabOrder.facility_id.in_(facilities))
    return list((await db.scalars(query.order_by(LabOrder.created_at.desc()))).all())


@router.post("/lab/orders/{order_id}/result", status_code=201, summary="رفع نتيجة فحص مخبري")
async def create_lab_result(order_id: UUID, data: ResultInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    order = await db.scalar(select(LabOrder).where(LabOrder.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(404, "طلب الفحص غير موجود")
    await require_assignment(db, user, order.facility_id, {"lab_manager", "lab_technician"})
    if order.status not in {"requested", "processing"}:
        raise HTTPException(409, "حالة الطلب لا تسمح بإضافة نتيجة")
    result = LabResult(order_id=order.id, result_text=data.result_text, entered_by=user.id, status="verified")
    order.status = "completed"
    db.add(result)
    await db.commit()
    await db.refresh(result)
    return result


@router.post("/clinical/prescriptions", status_code=201, summary="إصدار وصفة إلكترونية")
async def create_prescription(data: PrescriptionInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    await require_assignment(db, user, data.facility_id, {"doctor"})
    prescription = Prescription(doctor_account_id=user.id, **data.model_dump())
    db.add(prescription)
    await db.commit()
    await db.refresh(prescription)
    return prescription


@router.get("/clinical/prescriptions/me", summary="عرض وصفاتي")
async def my_prescriptions(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    return list((await db.scalars(select(Prescription).where(Prescription.patient_account_id == user.id)
                                  .order_by(Prescription.created_at.desc()))).all())


@router.post("/clinical/follow-ups", status_code=201, summary="تحديد موعد متابعة للمريض")
async def create_follow_up(data: FollowUpInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if data.due_at.tzinfo is None or data.due_at <= datetime.now(timezone.utc):
        raise HTTPException(422, "موعد المتابعة يجب أن يكون مستقبليًا ويتضمن منطقة زمنية")
    facility_id = await db.scalar(select(StaffAssignment.facility_id).where(
        StaffAssignment.account_id == user.id, StaffAssignment.status == "active", StaffAssignment.role == "doctor"))
    if user.role != "admin" and facility_id is None:
        raise HTTPException(403, "تحديد المتابعة متاح للطبيب المخول فقط")
    follow_up = FollowUp(doctor_account_id=user.id, **data.model_dump())
    db.add(follow_up)
    await db.commit()
    await db.refresh(follow_up)
    return follow_up


@router.get("/clinical/follow-ups/me", summary="عرض مواعيد المتابعة الخاصة بي")
async def my_follow_ups(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    query = select(FollowUp).where(FollowUp.patient_account_id == user.id) if user.role == "patient" else select(FollowUp).where(FollowUp.doctor_account_id == user.id)
    return list((await db.scalars(query.order_by(FollowUp.due_at))).all())
