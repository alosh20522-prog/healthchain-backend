from pydantic import BaseModel

class AppointmentBase(BaseModel):
    patient_name: str
    doctor_name: str
    appointment_date: str

class AppointmentCreate(AppointmentBase):
    pass

class AppointmentResponse(AppointmentBase):
    id: int
    status: str

    class Config:
        from_attributes = True