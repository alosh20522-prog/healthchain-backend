from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import APIModel


class MedicalProfileInput(APIModel):
    blood_type: str | None = Field(default=None, pattern="^(A[+-]|B[+-]|AB[+-]|O[+-])$")
    allergies: str | None = Field(default=None, max_length=5000)


class MedicalProfileRead(APIModel):
    id: UUID
    account_id: UUID
    blood_type: str | None
    allergies: str | None


class MedicalRecordCreate(APIModel):
    patient_account_id: UUID
    facility_id: UUID
    title: str = Field(min_length=2, max_length=200)
    notes: str = Field(min_length=1, max_length=20000)


class MedicalRecordRead(APIModel):
    id: UUID
    profile_id: UUID
    facility_id: UUID | None
    doctor_account_id: UUID | None
    title: str
    notes: str
    created_at: datetime


class AccessGrantInput(APIModel):
    doctor_account_id: UUID
    expires_at: datetime | None = None
