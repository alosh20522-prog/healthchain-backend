from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import DoctorProfile, Facility, MedicalAccessGrant, MedicalProfile, MedicalRecord, StaffAssignment, User
from app.modules.medical_records.schemas import (AccessGrantInput, MedicalProfileInput, MedicalProfileRead,
                                                 MedicalRecordCreate, MedicalRecordRead)

router = APIRouter(prefix="/medical-records", tags=["السجلات الطبية والموافقات"])


async def has_record_access(db: AsyncSession, patient_id: UUID, actor: User) -> bool:
    if actor.role == "admin" or actor.id == patient_id:
        return True
    profile_id = await db.scalar(select(MedicalProfile.id).where(MedicalProfile.account_id == patient_id))
    if profile_id is None:
        return False
    grant = await db.scalar(select(MedicalAccessGrant.id).where(
        MedicalAccessGrant.profile_id == profile_id,
        MedicalAccessGrant.grantee_account_id == actor.id,
        (MedicalAccessGrant.expires_at.is_(None)) | (MedicalAccessGrant.expires_at > datetime.now(timezone.utc))))
    return grant is not None


@router.get("/me/profile", response_model=MedicalProfileRead, summary="عرض ملفي الطبي")
async def get_my_profile(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    profile = await db.scalar(select(MedicalProfile).where(MedicalProfile.account_id == user.id))
    if profile is None:
        raise HTTPException(404, "لم يتم إنشاء ملف طبي لهذا الحساب")
    return profile


@router.put("/me/profile", response_model=MedicalProfileRead, summary="إنشاء أو تحديث بيانات ملفي الطبي")
async def upsert_my_profile(data: MedicalProfileInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    profile = await db.scalar(select(MedicalProfile).where(MedicalProfile.account_id == user.id).with_for_update())
    if profile is None:
        profile = MedicalProfile(account_id=user.id, **data.model_dump())
        db.add(profile)
    else:
        for key, value in data.model_dump().items():
            setattr(profile, key, value)
    await db.commit()
    await db.refresh(profile)
    return profile


@router.post("/me/grants", status_code=status.HTTP_201_CREATED, summary="منح طبيب موافقة مؤقتة على الاطلاع")
async def grant_access(data: AccessGrantInput, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    profile = await db.scalar(select(MedicalProfile).where(MedicalProfile.account_id == user.id))
    doctor = await db.get(DoctorProfile, data.doctor_account_id)
    if profile is None or doctor is None:
        raise HTTPException(404, "الملف الطبي أو حساب الطبيب غير موجود")
    if data.expires_at and data.expires_at.tzinfo is None:
        raise HTTPException(422, "وقت انتهاء الموافقة يجب أن يتضمن منطقة زمنية")
    existing = await db.scalar(select(MedicalAccessGrant).where(MedicalAccessGrant.profile_id == profile.id,
                                                                 MedicalAccessGrant.grantee_account_id == data.doctor_account_id))
    if existing:
        existing.expires_at = data.expires_at
    else:
        db.add(MedicalAccessGrant(profile_id=profile.id, grantee_account_id=data.doctor_account_id, expires_at=data.expires_at))
    await db.commit()
    return {"message": "تم منح الموافقة", "doctor_account_id": data.doctor_account_id, "expires_at": data.expires_at}


@router.delete("/me/grants/{doctor_account_id}", status_code=204, summary="إلغاء موافقة طبيب")
async def revoke_access(doctor_account_id: UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    profile = await db.scalar(select(MedicalProfile.id).where(MedicalProfile.account_id == user.id))
    if profile is None:
        raise HTTPException(404, "الملف الطبي غير موجود")
    grant = await db.scalar(select(MedicalAccessGrant).where(MedicalAccessGrant.profile_id == profile,
                                                              MedicalAccessGrant.grantee_account_id == doctor_account_id))
    if grant:
        await db.delete(grant)
        await db.commit()


@router.get("/patients/{patient_id}", response_model=list[MedicalRecordRead], summary="عرض السجل الطبي بموافقة")
async def get_patient_records(patient_id: UUID, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not await has_record_access(db, patient_id, user):
        raise HTTPException(403, "لا توجد موافقة سارية للوصول إلى السجل الطبي")
    profile_id = await db.scalar(select(MedicalProfile.id).where(MedicalProfile.account_id == patient_id))
    if profile_id is None:
        return []
    return list((await db.scalars(select(MedicalRecord).where(MedicalRecord.profile_id == profile_id).order_by(MedicalRecord.created_at.desc()))).all())


@router.post("", response_model=MedicalRecordRead, status_code=201, summary="إضافة ملاحظة سريرية إلى ملف المريض")
async def create_record(data: MedicalRecordCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if user.role not in {"doctor", "admin"}:
        raise HTTPException(403, "إضافة السجلات السريرية متاحة للطبيب المخول فقط")
    if not await has_record_access(db, data.patient_account_id, user):
        raise HTTPException(403, "يلزم وجود موافقة سارية من المريض قبل إضافة السجل")
    profile = await db.scalar(select(MedicalProfile).where(MedicalProfile.account_id == data.patient_account_id))
    facility = await db.get(Facility, data.facility_id)
    assignment = await db.scalar(select(StaffAssignment.id).where(StaffAssignment.account_id == user.id,
        StaffAssignment.facility_id == data.facility_id, StaffAssignment.role == "doctor", StaffAssignment.status == "active"))
    if profile is None or facility is None or (user.role != "admin" and assignment is None):
        raise HTTPException(404, "الملف أو المنشأة غير موجودة، أو أن الطبيب غير مرتبط بها")
    record = MedicalRecord(profile_id=profile.id, facility_id=data.facility_id, doctor_account_id=user.id,
                          title=data.title, notes=data.notes)
    db.add(record)
    await db.commit()
    await db.refresh(record)
    return record
