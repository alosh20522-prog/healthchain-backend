from fastapi import FastAPI
from app.core.database import engine, Base
from app.modules.users import models as user_models
from app.modules.users.router import router as users_router
from app.modules.appointments import models as appointment_models
from app.modules.appointments.router import router as appointments_router
from app.modules.patients import models as patient_models
from app.modules.patients.router import router as patients_router

# إنشاء الجداول تلقائياً
user_models.Base.metadata.create_all(bind=engine)
appointment_models.Base.metadata.create_all(bind=engine)
patient_models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="HealthChain (وَصَل) API", version="1.0")

# ربط الراوترات
app.include_router(users_router)
app.include_router(appointments_router)
app.include_router(patients_router)

@app.get("/")
def read_root():
    return {"message": "Welcome to HealthChain (وَصَل) API 🩺✨"}