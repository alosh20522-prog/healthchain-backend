import hashlib
import json
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import IdempotencyRecord


def fingerprint(payload: object) -> str:
    packed = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(packed).hexdigest()


async def replay_if_present(db: AsyncSession, *, scope: str, operation: str, key: UUID, payload: object, model):
    lock_name = f"{scope}:{operation}:{key}"
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_name))"), {"lock_name": lock_name})
    record = await db.scalar(select(IdempotencyRecord).where(
        IdempotencyRecord.scope == scope, IdempotencyRecord.operation == operation,
        IdempotencyRecord.key == str(key)))
    if record is None:
        return None
    if record.request_hash != fingerprint(payload):
        raise HTTPException(status.HTTP_409_CONFLICT, "استُخدم مفتاح Idempotency-Key سابقاً مع بيانات مختلفة")
    resource = await db.get(model, record.resource_id)
    if resource is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "تعذر استرجاع نتيجة الطلب السابق")
    return resource


def record_request(db: AsyncSession, *, scope: str, operation: str, key: UUID, payload: object, resource_id) -> None:
    db.add(IdempotencyRecord(scope=scope, operation=operation, key=str(key), request_hash=fingerprint(payload), resource_id=resource_id))
