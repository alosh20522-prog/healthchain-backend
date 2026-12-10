from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, get_current_user, hash_password, require_roles, verify_password
from app.models import Department, DoctorProfile, Facility, StaffAssignment, User
from app.modules.users.schemas import (DoctorAssignmentInput, DoctorCreateInput, LoginInput, RegisterInput,
                                       TokenRead, UserProfileUpdate, UserRead, UserStatusUpdate)

router = APIRouter(prefix="/auth", tags=["الحسابات والمصادقة"])
users_router = APIRouter(prefix="/users", tags=["المستخدمون"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED, summary="إنشاء حساب مريض")
async def register(data: RegisterInput, db: AsyncSession = Depends(get_db)):
    user = User(email=data.email.lower(), phone=data.phone, full_name=data.full_name.strip(), password_hash=hash_password(data.password), role="patient")
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "البريد الإلكتروني أو رقم الهاتف مستخدم مسبقاً")
    await db.refresh(user)
    return user


@router.post("/login", response_model=TokenRead, summary="تسجيل الدخول وإصدار Bearer token")
async def login(data: LoginInput, db: AsyncSession = Depends(get_db)):
    user = await db.scalar(select(User).where(User.email == data.email.lower()))
    if user is None or user.status != "active" or not verify_password(data.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "البريد الإلكتروني أو كلمة المرور غير صحيحة", headers={"WWW-Authenticate": "Bearer"})
    token = create_access_token(user)
    return TokenRead(access_token=token, expires_in=settings.jwt_expire_minutes * 60, user=user)


@router.get("/me", response_model=UserRead, summary="عرض الحساب الحالي")
async def me(user: User = Depends(get_current_user)):
    return user


@users_router.get("/me", response_model=UserRead, summary="عرض حسابي ودوري")
async def get_my_account(user: User = Depends(get_current_user)):
    return user


@users_router.patch("/me", response_model=UserRead, summary="تحديث اسمي أو رقم هاتفي")
async def update_my_account(data: UserProfileUpdate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    changes = data.model_dump(exclude_unset=True)
    if "full_name" in changes and changes["full_name"] is not None:
        user.full_name = changes["full_name"].strip()
    if "phone" in changes:
        user.phone = changes["phone"]
    await db.commit()
    await db.refresh(user)
    return user


@users_router.get("", response_model=list[UserRead], summary="إدارة حسابات المستخدمين")
async def list_users(limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                     role: str | None = None, account_status: str | None = Query(default=None, alias="status"),
                     db: AsyncSession = Depends(get_db), actor: User = Depends(require_roles("admin"))):
    query = select(User)
    if role:
        query = query.where(User.role == role)
    if account_status:
        query = query.where(User.status == account_status)
    return list((await db.scalars(query.order_by(User.created_at.desc()).offset(offset).limit(limit))).all())


@users_router.get("/{user_id}", response_model=UserRead, summary="عرض حساب مستخدم")
async def get_user(user_id: UUID, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    if actor.id != user_id and actor.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "يمكنك الاطلاع على حسابك فقط")
    account = await db.get(User, user_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "الحساب غير موجود")
    return account


@users_router.patch("/{user_id}/status", response_model=UserRead, summary="تفعيل أو إيقاف حساب")
async def update_user_status(user_id: UUID, data: UserStatusUpdate, db: AsyncSession = Depends(get_db),
                            actor: User = Depends(require_roles("admin"))):
    account = await db.get(User, user_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "الحساب غير موجود")
    if account.id == actor.id and data.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "لا يمكنك إيقاف حسابك الإداري الحالي")
    account.status = data.status
    await db.commit()
    await db.refresh(account)
    return account


doctors_router = APIRouter(prefix="/users", tags=["الأطباء"])


async def validate_doctor_assignment_target(db: AsyncSession, facility_id: UUID, department_id: UUID | None) -> None:
    if await db.get(Facility, facility_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "المنشأة غير موجودة")
    if department_id is not None:
        department = await db.scalar(select(Department.id).where(
            Department.id == department_id, Department.facility_id == facility_id,
            Department.status == "active"))
        if department is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "القسم غير موجود أو لا يتبع المنشأة المحددة")


@doctors_router.post("/doctor", response_model=UserRead, status_code=status.HTTP_201_CREATED,
                     summary="إنشاء حساب طبيب وربطه بمنشأة")
async def create_doctor(data: DoctorCreateInput, db: AsyncSession = Depends(get_db), actor: User = Depends(get_current_user)):
    await validate_doctor_assignment_target(db, data.facility_id, data.department_id)
    if actor.role != "admin":
        manager = await db.scalar(select(StaffAssignment.id).where(
            StaffAssignment.account_id == actor.id, StaffAssignment.facility_id == data.facility_id,
            StaffAssignment.role == "manager", StaffAssignment.status == "active"))
        if manager is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "يتطلب إنشاء الطبيب مدير النظام أو مدير المنشأة")
    existing = await db.scalar(select(User).where(User.email == data.email.lower()))
    if existing is not None:
        raise HTTPException(status.HTTP_409_CONFLICT,
            f"الحساب موجود مسبقاً؛ لتعيينه كطبيب استخدم /api/v1/users/{existing.id}/doctor-assignment")
    doctor = User(email=data.email.lower(), phone=data.phone, full_name=data.full_name.strip(),
                  password_hash=hash_password(data.temporary_password), role="doctor")
    db.add(doctor)
    await db.flush()
    db.add(StaffAssignment(facility_id=data.facility_id, account_id=doctor.id, role="doctor", department_id=data.department_id))
    db.add(DoctorProfile(account_id=doctor.id, license_number=data.license_number, specialty=data.specialty,
                         qualification=data.qualification, experience_years=0))
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "الحساب أو رقم الترخيص مسجل مسبقاً")
    await db.refresh(doctor)
    return doctor


@doctors_router.post("/{user_id}/doctor-assignment", response_model=UserRead, status_code=status.HTTP_201_CREATED,
                     summary="تعيين حساب موجود كطبيب في منشأة")
async def assign_existing_user_as_doctor(
    user_id: UUID,
    data: DoctorAssignmentInput,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(get_current_user),
):
    """An admin or the facility's manager can assign an existing patient account as a doctor."""
    await validate_doctor_assignment_target(db, data.facility_id, data.department_id)
    if actor.id == user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "لا يمكنك منح حسابك صلاحية طبيب بنفسك")
    if actor.role != "admin":
        manager_assignment = await db.scalar(select(StaffAssignment.id).where(
            StaffAssignment.account_id == actor.id,
            StaffAssignment.facility_id == data.facility_id,
            StaffAssignment.role == "manager",
            StaffAssignment.status == "active",
        ))
        if manager_assignment is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "يتطلب الإجراء مدير النظام أو مدير المنشأة")

    account = await db.get(User, user_id)
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "الحساب غير موجود")
    if account.status != "active" or account.role not in {"patient", "doctor"}:
        raise HTTPException(status.HTTP_409_CONFLICT, "لا يمكن تعيين هذا الحساب كطبيب في حالته الحالية")

    assignment = await db.scalar(select(StaffAssignment.id).where(
        StaffAssignment.account_id == account.id,
        StaffAssignment.facility_id == data.facility_id,
        StaffAssignment.role == "doctor",
    ))
    if assignment is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "الحساب معيّن كطبيب في هذه المنشأة مسبقاً")

    doctor_profile = await db.get(DoctorProfile, account.id)
    if doctor_profile is not None and doctor_profile.license_number != data.license_number:
        raise HTTPException(status.HTTP_409_CONFLICT, "للحساب ملف طبيب برقم ترخيص مختلف")

    if doctor_profile is None:
        db.add(DoctorProfile(account_id=account.id, license_number=data.license_number,
                             specialty=data.specialty, qualification=data.qualification, experience_years=0))
    db.add(StaffAssignment(facility_id=data.facility_id, account_id=account.id,
                           role="doctor", department_id=data.department_id))
    account.role = "doctor"
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "رقم الترخيص أو تعيين الطبيب مستخدم مسبقاً")
    await db.refresh(account)
    return account
