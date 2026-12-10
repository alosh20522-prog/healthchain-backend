"""Idempotently seed departments and clearly fictional demo doctors.

Run after migrations and after seeding facilities:
    docker compose exec api python scripts/seed_core_catalog.py

To create the sample doctor accounts, set SEED_DEMO_DOCTOR_PASSWORD in the
local .env before running. Without it, departments are seeded and doctor
accounts are skipped. The sample accounts use example.test emails and DEMO
license values; replace them with facility-verified staff data before any
real deployment.
"""

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Department, DoctorProfile, Facility, StaffAssignment, User


HOSPITAL_DEPARTMENTS = [
    ("internal", "الباطنية", "clinic", "الطب الباطني", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("cardiology", "القلب", "clinic", "أمراض القلب", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("orthopedics", "العظام", "clinic", "جراحة العظام", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("pediatrics", "الأطفال", "clinic", "طب الأطفال", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("obgyn", "النساء والولادة", "clinic", "النساء والولادة", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("dentistry", "الأسنان", "clinic", "طب وجراحة الأسنان", "بكالوريوس طب أسنان (بيانات تجريبية)"),
    ("laboratory", "المختبرات", "laboratory", None, None),
    ("radiology", "الأشعة", "radiology", None, None),
]

DEMO_NAMES = {
    "internal": ["د. سامي تجريبي", "د. فهد تجريبي", "د. مازن تجريبي", "د. نبيل تجريبي"],
    "cardiology": ["د. مريم تجريبية", "د. سارة تجريبية", "د. هناء تجريبية", "د. ريم تجريبية"],
    "orthopedics": ["د. عادل تجريبي", "د. طارق تجريبي", "د. رائد تجريبي", "د. وائل تجريبي"],
    "pediatrics": ["د. ليلى تجريبية", "د. آمنة تجريبية", "د. سمية تجريبية", "د. أروى تجريبية"],
    "obgyn": ["د. ندى تجريبية", "د. إيمان تجريبية", "د. وفاء تجريبية", "د. ابتسام تجريبية"],
    "dentistry": ["د. ياسر تجريبي", "د. حسام تجريبي", "د. رامي تجريبي", "د. معاذ تجريبي"],
}

# Extra fictional doctors requested for the demo. These identifiers are marked
# DEMO so they cannot be mistaken for real professional license numbers.
EXTRA_DEMO_DOCTORS = [
    ("abdullah_mohammed", ["عبدالله محمد المعدني", "عبدالله صالح تجريبي", "محمد أمين تجريبي", "عبدالله يحيى تجريبي"], "طب الأسرة", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
    ("mohammed_abdullah", ["محمد عبدالله", "خالد عبدالله تجريبي", "محمد عارف تجريبي", "عبدالله قاسم تجريبي"], "الباطنية", "بكالوريوس طب وجراحة (بيانات تجريبية)"),
]


def departments_for(facility_type: str):
    if facility_type in {"hospital", "clinic"}:
        return HOSPITAL_DEPARTMENTS
    if facility_type == "laboratory":
        return [HOSPITAL_DEPARTMENTS[6]]
    if facility_type == "radiology_center":
        return [HOSPITAL_DEPARTMENTS[7]]
    if facility_type == "pharmacy":
        return [("pharmacy", "الصيدلية", "pharmacy", None, None)]
    return []


async def seed() -> None:
    password = os.getenv("SEED_DEMO_DOCTOR_PASSWORD", "").strip()
    if password and len(password) < 12:
        raise SystemExit("إذا ضبطت كلمة مرور seed فيجب أن تكون بطول 12 حرفاً على الأقل.")
    password_hash = hash_password(password) if password else None
    counts = {"departments_created": 0, "departments_updated": 0,
              "doctors_created": 0, "doctors_updated": 0}

    async with SessionLocal() as session:
        facilities = list((await session.scalars(select(Facility).order_by(Facility.name))).all())
        for facility_index, facility in enumerate(facilities, start=1):
            # Keep demo display names distinct between facilities while making
            # the seed deterministic across repeated runs.
            facility_label = f"منشأة {facility_index:02d}"
            for code, name, department_type, specialty, qualification in departments_for(facility.type):
                department = await session.scalar(select(Department).where(
                    Department.facility_id == facility.id, Department.name == name))
                if department is None:
                    department = Department(facility_id=facility.id, name=name,
                                            type=department_type, status="active")
                    session.add(department)
                    await session.flush()
                    counts["departments_created"] += 1
                else:
                    department.type = department_type
                    department.status = "active"
                    counts["departments_updated"] += 1

                if specialty is None or password_hash is None:
                    continue

                # These sample accounts are visibly synthetic and must never be
                # represented as licensed clinicians or used for patient care.
                email = f"demo.{facility.id.hex[:8]}.{code}@example.test"
                license_number = f"DEMO-{facility.id.hex[:8].upper()}-{code.upper()}"
                doctor = await session.scalar(select(User).where(User.email == email))
                if doctor is None:
                    names = DEMO_NAMES[code]
                    display_name = f"{names[(facility_index - 1) % len(names)]} - {facility_label}"
                    doctor = User(email=email, full_name=display_name, password_hash=password_hash,
                                  role="doctor", status="active")
                    session.add(doctor)
                    await session.flush()
                    session.add(DoctorProfile(account_id=doctor.id, specialty=specialty,
                                              license_number=license_number, qualification=qualification,
                                              experience_years=0))
                    counts["doctors_created"] += 1
                else:
                    if doctor.role != "doctor":
                        raise RuntimeError(f"حساب البريد التجريبي {email} موجود بدور مختلف؛ لم يتم تغييره.")
                    doctor.full_name = f"{DEMO_NAMES[code]} - {facility_label}"
                    profile = await session.get(DoctorProfile, doctor.id)
                    if profile is None:
                        session.add(DoctorProfile(account_id=doctor.id, specialty=specialty,
                                                  license_number=license_number, qualification=qualification,
                                                  experience_years=0))
                    elif profile.license_number != license_number:
                        raise RuntimeError(f"رقم ترخيص حساب seed لا يطابق القيمة التجريبية المتوقعة: {email}")
                    # Preserve account credentials and any intentional suspension.
                    counts["doctors_updated"] += 1

                assignment = await session.scalar(select(StaffAssignment).where(
                    StaffAssignment.facility_id == facility.id,
                    StaffAssignment.account_id == doctor.id,
                    StaffAssignment.role == "doctor"))
                if assignment is None:
                    session.add(StaffAssignment(facility_id=facility.id, account_id=doctor.id,
                                                role="doctor", department_id=department.id,
                                                status="active"))
                else:
                    assignment.department_id = department.id

            # Add the two requested demo accounts per hospital/clinic, linked
            # to its active internal-medicine department.
            internal_department = await session.scalar(select(Department).where(
                Department.facility_id == facility.id, Department.name == "الباطنية"))
            if password_hash is not None and internal_department is not None:
                for code, name_options, specialty, qualification in EXTRA_DEMO_DOCTORS:
                    full_name = name_options[(facility_index - 1) % len(name_options)]
                    display_name = f"{full_name} - {facility_label}"
                    email = f"demo.{facility.id.hex[:8]}.{code}@example.test"
                    license_number = f"DEMO-{facility.id.hex[:8].upper()}-{code.upper()}"
                    doctor = await session.scalar(select(User).where(User.email == email))
                    if doctor is None:
                        doctor = User(email=email, full_name=display_name, password_hash=password_hash,
                                      role="doctor", status="active")
                        session.add(doctor)
                        await session.flush()
                        session.add(DoctorProfile(account_id=doctor.id, specialty=specialty,
                                                  license_number=license_number, qualification=qualification,
                                                  experience_years=0))
                        counts["doctors_created"] += 1
                    else:
                        if doctor.role != "doctor":
                            raise RuntimeError(f"حساب البريد التجريبي {email} موجود بدور مختلف؛ لم يتم تغييره.")
                        doctor.full_name = display_name
                        profile = await session.get(DoctorProfile, doctor.id)
                        if profile is None:
                            session.add(DoctorProfile(account_id=doctor.id, specialty=specialty,
                                                      license_number=license_number, qualification=qualification,
                                                      experience_years=0))
                        elif profile.license_number != license_number:
                            raise RuntimeError(f"رقم الترخيص التجريبي غير متوقع للحساب {email}")
                        counts["doctors_updated"] += 1
                    assignment = await session.scalar(select(StaffAssignment).where(
                        StaffAssignment.facility_id == facility.id,
                        StaffAssignment.account_id == doctor.id, StaffAssignment.role == "doctor"))
                    if assignment is None:
                        session.add(StaffAssignment(facility_id=facility.id, account_id=doctor.id,
                                                    role="doctor", department_id=internal_department.id,
                                                    status="active"))
                    else:
                        assignment.department_id = internal_department.id

        await session.commit()

    print(f"اكتمل seed للمنشآت الموجودة ({len(facilities)}). النتائج: {counts}")
    print("تنبيه: حسابات الأطباء وأرقام التراخيص وأسماء المنشآت في هذا seed تجريبية وليست بيانات أشخاص حقيقيين.")
    if password_hash is None:
        print("لم تُنشأ حسابات أطباء. لضبطها، عيّن SEED_DEMO_DOCTOR_PASSWORD ثم أعد تشغيل السكربت.")


if __name__ == "__main__":
    asyncio.run(seed())
