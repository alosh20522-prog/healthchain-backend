from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import engine
from app.core.errors import install_error_handlers
from app.modules.appointments.router import router as appointments_router
from app.modules.billing.router import router as billing_router
from app.modules.emergency.router import router as emergency_router
from app.modules.facilities.router import router as facilities_router
from app.modules.medical_records.router import router as medical_records_router
from app.modules.users.router import doctors_router, router as auth_router, users_router
from app.modules.assistant.router import router as assistant_router
from app.modules.clinical.router import router as clinical_router
from app import models  # noqa: F401


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(title=settings.project_name, version=settings.version, lifespan=lifespan)
install_error_handlers(app)
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
                   allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

for router in (auth_router, users_router, doctors_router, facilities_router, appointments_router, billing_router, medical_records_router, emergency_router, assistant_router, clinical_router):
    app.include_router(router, prefix="/api/v1")


@app.get("/", tags=["الصحة"])
async def root():
    return {"name": "منصة وصل | Wasil Platform", "version": settings.version, "docs": "/docs"}


@app.get("/health/live", tags=["الصحة"])
async def liveness():
    return {"status": "alive"}
