from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import APIModel


class AppointmentCreate(APIModel):
    slot_id: UUID
    reason: str | None = Field(default=None, max_length=3000)


class AppointmentRead(APIModel):
    id: UUID
    account_id: UUID
    slot_id: UUID
    status: str
    reason: str | None
    created_at: datetime


class AppointmentUpdate(APIModel):
    status: str = Field(pattern="^(cancelled|confirmed)$")
