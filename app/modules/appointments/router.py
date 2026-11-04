from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from app.core.database import get_db
from app.modules.appointments import models, schemas

router = APIRouter(prefix="/appointments", tags=["Appointments"])

# 1. مسار لعرض جميع المواعيد
@router.get("/", response_model=List[schemas.AppointmentResponse])
def get_appointments(db: Session = Depends(get_db)):
    appointments = db.query(models.Appointment).all()
    return appointments

# 2. مسار لإضافة موعد جديد
@router.post("/", response_model=schemas.AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(appointment: schemas.AppointmentCreate, db: Session = Depends(get_db)):
    new_appointment = models.Appointment(
        patient_name=appointment.patient_name,
        doctor_name=appointment.doctor_name,
        appointment_date=appointment.appointment_date,
        status="Pending"
    )
    db.add(new_appointment)
    db.commit()
    db.refresh(new_appointment)
    return new_appointment