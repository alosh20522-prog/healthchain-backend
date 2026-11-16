from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import APIModel


class FacilityCreate(APIModel):
    name: str = Field(min_length=2, max_length=200)
    type: str = Field(default="hospital", pattern="^(hospital|clinic|laboratory|radiology_center|pharmacy)$")
    address: str = Field(min_length=3, max_length=500)
    phone: str = Field(min_length=5, max_length=30)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class FacilityRead(APIModel):
    id: UUID
    name: str
    type: str
    address: str
    phone: str
    latitude: float | None
    longitude: float | None
    approval_status: str


class DepartmentCreate(APIModel):
    name: str = Field(min_length=2, max_length=160)
    type: str = Field(default="clinic", max_length=40)


class DepartmentRead(APIModel):
    id: UUID
    facility_id: UUID
    name: str
    type: str
    status: str


class ServiceCreate(APIModel):
    name: str = Field(min_length=2, max_length=180)
    type: str = Field(default="consultation", max_length=40)
    department_id: UUID | None = None
    description: str | None = None
    price: float = Field(ge=0)


class ServiceRead(APIModel):
    id: UUID
    facility_id: UUID
    department_id: UUID | None
    name: str
    type: str
    description: str | None
    price: float
    is_available: bool


class SlotCreate(APIModel):
    assignment_id: UUID
    service_id: UUID
    starts_at: datetime
    ends_at: datetime


class SlotRead(APIModel):
    id: UUID
    facility_id: UUID
    assignment_id: UUID
    service_id: UUID
    starts_at: datetime
    ends_at: datetime
    status: str


class DoctorRead(APIModel):
    account_id: UUID
    full_name: str
    specialty: str
    qualification: str
    experience_years: int


class FacilityApprovalInput(APIModel):
    approval_status: str = Field(pattern="^(approved|rejected)$")
