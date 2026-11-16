from uuid import UUID

from pydantic import EmailStr, Field, model_validator

from app.core.schemas import APIModel


class RegisterInput(APIModel):
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=10, max_length=128)


class LoginInput(APIModel):
    email: EmailStr
    password: str


class UserRead(APIModel):
    id: UUID
    email: EmailStr
    phone: str | None
    full_name: str
    role: str
    status: str


class TokenRead(APIModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserRead


class StaffCreateInput(APIModel):
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    full_name: str = Field(min_length=2, max_length=200)
    temporary_password: str = Field(min_length=10, max_length=128)
    role: str = Field(pattern="^(doctor|secretary|lab_manager|lab_technician|radiology_manager|radiology_technician|pharmacist|emergency|crew|manager|deputy)$")
    department_id: UUID | None = None
    license_number: str | None = None
    specialty: str | None = None
    qualification: str | None = None


class DoctorCreateInput(APIModel):
    facility_id: UUID
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    full_name: str = Field(min_length=2, max_length=200)
    temporary_password: str = Field(min_length=10, max_length=128)
    department_id: UUID | None = None
    license_number: str = Field(min_length=3, max_length=100)
    specialty: str = Field(min_length=2, max_length=160)
    qualification: str = Field(min_length=2, max_length=200)


class DoctorAssignmentInput(APIModel):
    facility_id: UUID
    department_id: UUID | None = None
    license_number: str = Field(min_length=3, max_length=100)
    specialty: str = Field(min_length=2, max_length=160)
    qualification: str = Field(min_length=2, max_length=200)


class UserProfileUpdate(APIModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=30)

    @model_validator(mode="after")
    def require_update_field(self):
        if not self.model_fields_set:
            raise ValueError("أدخل اسماً أو رقم هاتف لتحديث الحساب")
        return self


class UserStatusUpdate(APIModel):
    status: str = Field(pattern="^(active|suspended)$")
