from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from typing import List
from app.core.database import get_db
from app.modules.patients import models, schemas

router = APIRouter(prefix="/patients", tags=["Patients"])

# 1. مسار لعرض جميع المرضى
@router.get("/", response_model=List[schemas.PatientResponse])
def get_patients(db: Session = Depends(get_db)):
    patients = db.query(models.Patient).all()
    return patients

# 2. مسار لإضافة مريض جديد
@router.post("/", response_model=schemas.PatientResponse, status_code=status.HTTP_201_CREATED)
def create_patient(patient: schemas.PatientCreate, db: Session = Depends(get_db)):
    new_patient = models.Patient(
        full_name=patient.full_name,
        email=patient.email,
        phone=patient.phone,
        medical_history=patient.medical_history
    )
    db.add(new_patient)
    db.commit()
    db.refresh(new_patient)
    return new_patient