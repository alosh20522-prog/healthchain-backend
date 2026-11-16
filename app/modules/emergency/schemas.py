from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import APIModel


class EmergencyCreate(APIModel):
    location_description: str = Field(min_length=3, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    requester_name: str | None = Field(default=None, max_length=160)
    requester_phone: str | None = Field(default=None, max_length=30)


class EmergencyRead(APIModel):
    id: UUID
    facility_id: UUID | None
    requester_name: str | None
    location_description: str
    latitude: float | None
    longitude: float | None
    status: str
    created_at: datetime


class DispatchInput(APIModel):
    facility_id: UUID
    ambulance_id: UUID
    crew_id: UUID


class EmergencyStatusInput(APIModel):
    status: str = Field(pattern="^(dispatched|on_scene|transporting|completed|cancelled)$")
