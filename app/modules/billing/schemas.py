from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints

from app.core.schemas import APIModel


TransactionReference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class InvoiceRead(APIModel):
    id: UUID
    appointment_id: UUID
    total_amount: float
    status: str
    issued_at: datetime


class PaymentMethod(StrEnum):
    cash = "cash"
    card = "card"
    wallet = "wallet"  # Backward-compatible generic wallet value.
    jaib = "jaib"
    floosak = "floosak"
    onecash = "onecash"
    jawali = "jawali"


class PaymentStatus(StrEnum):
    pending = "pending"
    awaiting_cashier = "awaiting_cashier"
    paid = "paid"
    failed = "failed"
    cancelled = "cancelled"


class PaymentOutcome(StrEnum):
    paid = "paid"
    failed = "failed"
    cancelled = "cancelled"


class PaymentCreate(APIModel):
    method: PaymentMethod
    transaction_reference: TransactionReference | None = None


class PaymentStatusUpdate(APIModel):
    status: PaymentOutcome
    transaction_reference: TransactionReference | None = None


class PaymentConfirmInput(APIModel):
    transaction_reference: TransactionReference | None = None


class PaymentRead(APIModel):
    id: UUID
    invoice_id: UUID
    amount: float
    method: PaymentMethod
    status: PaymentStatus
    transaction_reference: str | None
    created_at: datetime
