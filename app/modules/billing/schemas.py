from datetime import datetime
from uuid import UUID

from pydantic import Field

from app.core.schemas import APIModel


class InvoiceRead(APIModel):
    id: UUID
    appointment_id: UUID
    total_amount: float
    status: str
    issued_at: datetime


class PaymentCreate(APIModel):
    method: str = Field(pattern="^(cash|card|wallet)$")


class PaymentRead(APIModel):
    id: UUID
    invoice_id: UUID
    amount: float
    method: str
    status: str
    created_at: datetime
