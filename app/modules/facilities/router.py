from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user, hash_password, require_roles
from app.models import AppointmentSlot, Department, DoctorProfile, Facility, Service, StaffAssignment, User
from app.modules.facilities.schemas import (DepartmentCreate, DepartmentRead, FacilityCreate, FacilityRead,
                                            DoctorRead, FacilityApprovalInput, ServiceCreate, ServiceRead, SlotCreate, SlotRead)
from app.modules.users.schemas import StaffCreateInput, UserRead

router = APIRouter(prefix="/facilities", tags=["المستشفيات والخدمات"])


async def require_facility_manager(db: AsyncSession, user: User, facility_id: UUID) -> None:
    if user.role == "admin":
        return
    assignment = await db.scalar(select(StaffAssignment.id).where(
        StaffAssignment.account_id == user.id, StaffAssignment.facility_id == facility_id,
        StaffAssignment.role == "manager", StaffAssignment.status == "active"))
    if assignment is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "يتطلب الإجراء مدير المنشأة أو مدير النظام")


@router.get("", response_model=list[FacilityRead], summary="تصفح المستشفيات والمنشآت المعتمدة")
async def list_facilities(q: str | None = None, type: str | None = None, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), db: AsyncSession = Depends(get_db)):
    query = select(Facility).where(Facility.approval_status == "approved")
    if q:
        query = query.where(Facility.name.ilike(f"%{q.strip()}%"))
    if type:
        query = query.where(Facility.type == type)
    return list((await db.scalars(query.order_by(Facility.name).offset(offset).limit(limit))).all())


@router.get("/{facility_id}", response_model=FacilityRead, summary="عرض تفاصيل منشأة")
async def get_facility(facility_id: UUID, db: AsyncSession = Depends(get_db)):
    facility = await db.get(Facility, facility_id)
    if facility is None or facility.approval_status != "approved":
        raise HTTPException(404, "المنشأة غير موجودة")
    return facility


@router.get("/{facility_id}/departments", response_model=list[DepartmentRead], summary="عرض أقسام المنشأة")
async def list_departments(facility_id: UUID, db: AsyncSession = Depends(get_db)):
    return list((await db.scalars(select(Department).where(Department.facility_id == facility_id, Department.status == "active"))).all())


@router.get("/{facility_id}/services", response_model=list[ServiceRead], summary="عرض خدمات المنشأة وأسعارها")
async def list_services(facility_id: UUID, department_id: UUID | None = None, db: AsyncSession = Depends(get_db)):
    query = select(Service).where(Service.facility_id == facility_id, Service.is_available.is_(True))
    if department_id:
        query = query.where(Service.department_id == department_id)
    return list((await db.scalars(query.order_by(Service.name))).all())


@router.get("/{facility_id}/slots", response_model=list[SlotRead], summary="عرض المواعيد المتاحة")
async def list_slots(facility_id: UUID, service_id: UUID | None = None, starts_after: datetime | None = None,
                     limit: int = Query(50, ge=1, le=100), db: AsyncSession = Depends(get_db)):
    query = select(AppointmentSlot).where(AppointmentSlot.facility_id == facility_id, AppointmentSlot.status == "available")
    if service_id:
        query = query.where(AppointmentSlot.service_id == service_id)
    if starts_after:
        query = query.where(AppointmentSlot.starts_at >= starts_after)
    return list((await db.scalars(query.order_by(AppointmentSlot.starts_at).limit(limit))).all())


@router.get("/{facility_id}/doctors", response_model=list[DoctorRead], summary="عرض أطباء المنشأة")
async def list_doctors(facility_id: UUID, department_id: UUID | None = None, db: AsyncSession = Depends(get_db)):
    query = select(DoctorProfile, User).join(User, User.id == DoctorProfile.account_id).join(
        StaffAssignment, StaffAssignment.account_id == DoctorProfile.account_id).where(
        StaffAssignment.facility_id == facility_id, StaffAssignment.role == "doctor",
        StaffAssignment.status == "active", User.status == "active")
    if department_id:
        query = query.where(StaffAssignment.department_id == department_id)
    rows = (await db.execute(query.order_by(User.full_name))).all()
    return [DoctorRead(account_id=profile.account_id, full_name=user.full_name, specialty=profile.specialty,
                       qualification=profile.qualification, experience_years=profile.experience_years)
            for profile, user in rows]


@router.post("", response_model=FacilityRead, status_code=status.HTTP_201_CREATED, summary="تسجيل منشأة للمراجعة")
async def create_facility(data: FacilityCreate, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    facility = Facility(**data.model_dump(), approval_status="pending")
    db.add(facility)
    await db.commit()
    await db.refresh(facility)
    return facility


@router.get("/admin/review-queue", response_model=list[FacilityRead], summary="مراجعة طلبات المنشآت")
async def list_facility_review_queue(limit: int = Query(50, ge=1, le=100), db: AsyncSession = Depends(get_db),
                                     actor: User = Depends(require_roles("admin"))):
    return list((await db.scalars(select(Facility).where(Facility.approval_status == "pending").limit(limit))).all())


@router.patch("/{facility_id}/approval", response_model=FacilityRead, summary="اعتماد منشأة أو رفضها")
async def review_facility(facility_id: UUID, data: FacilityApprovalInput, db: AsyncSession = Depends(get_db),
                          actor: User = Depends(require_roles("admin"))):
    facility = await db.get(Facility, facility_id)
    if facility is None:
        raise HTTPException(404, "المنشأة غير موجودة")
    facility.approval_status = data.approval_status
    await db.commit()
    await db.refresh(facility)
    return facility


@router.post("/{facility_id}/departments", response_model=DepartmentRead, status_code=201, summary="إنشاء قسم")
async def create_department(facility_id: UUID, data: DepartmentCreate, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    await require_facility_manager(db, actor, facility_id)
    department = Department(facility_id=facility_id, **data.model_dump())
    db.add(department)
    await db.commit()
    await db.refresh(department)
    return department


@router.post("/{facility_id}/staff", response_model=UserRead, status_code=201, summary="إضافة موظف إلى المنشأة")
async def create_staff(facility_id: UUID, data: StaffCreateInput, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    await require_facility_manager(db, actor, facility_id)
    if data.department_id is not None:
        department = await db.scalar(select(Department.id).where(
            Department.id == data.department_id, Department.facility_id == facility_id,
            Department.status == "active"))
        if department is None:
            raise HTTPException(422, "القسم غير موجود أو لا يتبع المنشأة المحددة")
    if data.role == "doctor" and (not data.license_number or not data.specialty or not data.qualification):
        raise HTTPException(422, "يلزم رقم الترخيص والتخصص والمؤهل للطبيب")
    existing = await db.scalar(select(User).where(User.email == data.email.lower()))
    if existing:
        raise HTTPException(409, "يوجد حساب بهذا البريد؛ استخدم دعوة الموظفين لربط الحساب")
    user = User(email=data.email.lower(), phone=data.phone, full_name=data.full_name.strip(),
                password_hash=hash_password(data.temporary_password), role=data.role)
    db.add(user)
    await db.flush()
    db.add(StaffAssignment(facility_id=facility_id, account_id=user.id, role=data.role, department_id=data.department_id))
    if data.role == "doctor":
        db.add(DoctorProfile(account_id=user.id, license_number=data.license_number, specialty=data.specialty,
                             qualification=data.qualification, experience_years=0))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "الحساب أو رقم الترخيص مسجل مسبقاً")
    await db.refresh(user)
    return user


@router.post("/{facility_id}/services", response_model=ServiceRead, status_code=201, summary="إضافة خدمة وسعر")
async def create_service(facility_id: UUID, data: ServiceCreate, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    await require_facility_manager(db, actor, facility_id)
    row = Service(facility_id=facility_id, **data.model_dump())
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.post("/{facility_id}/slots", response_model=SlotRead, status_code=201, summary="إنشاء فترة حجز")
async def create_slot(facility_id: UUID, data: SlotCreate, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    await require_facility_manager(db, actor, facility_id)
    if data.starts_at.tzinfo is None or data.ends_at.tzinfo is None or data.ends_at <= data.starts_at:
        raise HTTPException(422, "أوقات الفترة يجب أن تتضمن منطقة زمنية وأن تكون النهاية بعد البداية")
    slot = AppointmentSlot(facility_id=facility_id, **data.model_dump())
    db.add(slot)
    await db.commit()
    await db.refresh(slot)
    return slot
