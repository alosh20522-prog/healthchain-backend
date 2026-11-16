import hashlib
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.idempotency import record_request, replay_if_present
from app.core.security import bearer, get_current_user, require_roles
from app.models import Ambulance, AmbulanceAssignment, AmbulanceCrew, EmergencyRequest, EmergencyStatusHistory, User
from app.modules.emergency.schemas import DispatchInput, EmergencyCreate, EmergencyRead, EmergencyStatusInput

router = APIRouter(prefix="/emergency", tags=["الطوارئ والإسعاف"])


@router.post("/requests", response_model=EmergencyRead, status_code=status.HTTP_201_CREATED, summary="طلب إسعاف (متاح للزائر)", openapi_extra={"security": []})
async def create_request(data: EmergencyCreate, request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: AsyncSession = Depends(get_db),
                         idempotency_key: UUID = Header(alias="Idempotency-Key")):
    account = await get_current_user(credentials, db) if credentials else None
    payload = data.model_dump(mode="json")
    if account:
        scope = str(account.id)
    else:
        source = request.client.host if request.client else "unknown"
        scope = "anonymous:" + hashlib.sha256(f"{source}:{data.requester_phone or ''}".encode()).hexdigest()
    replay = await replay_if_present(db, scope=scope, operation="emergency.create", key=idempotency_key,
                                     payload=payload, model=EmergencyRequest)
    if replay is not None:
        return replay
    request = EmergencyRequest(account_id=account.id if account else None, **data.model_dump())
    db.add(request)
    await db.flush()
    record_request(db, scope=scope, operation="emergency.create", key=idempotency_key,
                   payload=payload, resource_id=request.id)
    db.add(EmergencyStatusHistory(request_id=request.id, status="received", changed_by=account.id if account else None))
    await db.commit()
    await db.refresh(request)
    return request


@router.get("/requests/{request_id}", response_model=EmergencyRead, summary="متابعة حالة طلب الإسعاف")
async def get_request(request_id: UUID, db: AsyncSession = Depends(get_db)):
    request = await db.get(EmergencyRequest, request_id)
    if request is None:
        raise HTTPException(404, "طلب الإسعاف غير موجود")
    return request


@router.post("/requests/{request_id}/dispatch", status_code=201, summary="إسناد سيارة إسعاف وفريق")
async def dispatch_request(request_id: UUID, data: DispatchInput, db: AsyncSession = Depends(get_db), actor: User = Depends(require_roles("admin", "emergency")),
                           idempotency_key: UUID = Header(alias="Idempotency-Key")):
    payload = {"request_id": str(request_id), **data.model_dump(mode="json")}
    replay = await replay_if_present(db, scope=str(actor.id), operation="emergency.dispatch", key=idempotency_key,
                                     payload=payload, model=AmbulanceAssignment)
    if replay is not None:
        return {"assignment_id": replay.id, "request_id": replay.request_id, "status": replay.status}
    request = await db.scalar(select(EmergencyRequest).where(EmergencyRequest.id == request_id).with_for_update())
    ambulance = await db.scalar(select(Ambulance).where(Ambulance.id == data.ambulance_id).with_for_update())
    crew = await db.scalar(select(AmbulanceCrew).where(AmbulanceCrew.id == data.crew_id).with_for_update())
    if request is None or ambulance is None or crew is None:
        raise HTTPException(404, "الطلب أو السيارة أو الفريق غير موجود")
    if request.status not in {"received", "triaged"} or ambulance.facility_id != data.facility_id or crew.facility_id != data.facility_id:
        raise HTTPException(409, "الطلب أو الموارد غير متاحة للإسناد")
    if ambulance.availability_status != "available" or crew.availability_status != "available":
        raise HTTPException(409, "السيارة أو الفريق مرتبط بمهمة أخرى")
    assignment = AmbulanceAssignment(request_id=request.id, ambulance_id=ambulance.id, crew_id=crew.id, assigned_by=actor.id)
    db.add(assignment)
    await db.flush()
    record_request(db, scope=str(actor.id), operation="emergency.dispatch", key=idempotency_key,
                   payload=payload, resource_id=assignment.id)
    request.facility_id, request.status = data.facility_id, "dispatched"
    ambulance.availability_status, crew.availability_status = "busy", "busy"
    db.add(EmergencyStatusHistory(request_id=request.id, status="dispatched", changed_by=actor.id))
    await db.commit()
    return {"assignment_id": assignment.id, "request_id": request.id, "status": request.status}


@router.patch("/requests/{request_id}/status", response_model=EmergencyRead, summary="تحديث حالة مهمة الإسعاف")
async def update_status(request_id: UUID, data: EmergencyStatusInput, db: AsyncSession = Depends(get_db), actor: User = Depends(require_roles("admin", "emergency", "crew"))):
    request = await db.scalar(select(EmergencyRequest).where(EmergencyRequest.id == request_id).with_for_update())
    if request is None:
        raise HTTPException(404, "طلب الإسعاف غير موجود")

    if data.status in {"completed", "cancelled"}:
        assignment = await db.scalar(select(AmbulanceAssignment).where(
            AmbulanceAssignment.request_id == request.id,
            AmbulanceAssignment.status == "assigned",
        ).with_for_update())
        if assignment is not None:
            ambulance = await db.scalar(select(Ambulance).where(
                Ambulance.id == assignment.ambulance_id,
            ).with_for_update())
            crew = await db.scalar(select(AmbulanceCrew).where(
                AmbulanceCrew.id == assignment.crew_id,
            ).with_for_update())
            assignment.status = data.status
            if ambulance is not None:
                ambulance.availability_status = "available"
            if crew is not None:
                crew.availability_status = "available"

    request.status = data.status
    db.add(EmergencyStatusHistory(request_id=request.id, status=data.status, changed_by=actor.id))
    await db.commit()
    await db.refresh(request)
    return request
