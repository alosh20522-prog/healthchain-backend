from pydantic import BaseModel
from typing import Optional

class PatientBase(BaseModel):
    full_name: str
    email: str
    phone: str
    medical_history: Optional[str] = None

class PatientCreate(PatientBase):
    pass

class PatientResponse(PatientBase):
    id: int

    class Config:
        from_attributes = True