from sqlalchemy import Column, Integer, String, DateTime
from app.core.database import Base

class Appointment(Base):
    __tablename__ = "appointments"

    id = Column(Integer, primary_key=True, index=True)
    patient_name = Column(String, nullable=False)
    doctor_name = Column(String, nullable=False)
    appointment_date = Column(String, nullable=False)
    status = Column(String, default="Pending") # حالة الموعد: معلق، مؤكد، إلخ