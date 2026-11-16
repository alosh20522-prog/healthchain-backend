import uuid
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

_FIELD_LABELS = {
    "slot_id": "الموعد",
    "service_id": "الخدمة",
    "facility_id": "المنشأة",
    "department_id": "القسم",
    "starts_at": "وقت البداية",
    "ends_at": "وقت النهاية",
    "email": "البريد الإلكتروني",
    "phone": "رقم الهاتف",
    "full_name": "الاسم",
    "reason": "سبب الموعد",
}


def _arabic_validation_message(error: dict) -> str:
    location = [str(part) for part in error.get("loc", ())]
    field = location[-1] if location else ""
    error_type = error.get("type", "")
    if field == "slot_id":
        return "يرجى اختيار موعد متاح من القائمة."
    if field == "idempotency-key":
        return "تعذر التحقق من الطلب. أعد المحاولة من التطبيق."
    if error_type == "extra_forbidden":
        return "توجد بيانات غير مطلوبة في الطلب. يرجى حذفها والمحاولة مجدداً."
    if error_type in {"uuid_parsing", "uuid_type"}:
        return "القيمة المحددة غير صالحة. يرجى الاختيار من القائمة."
    if "datetime" in error_type:
        return "يرجى اختيار تاريخ ووقت صالحين."
    if "email" in error_type:
        return "يرجى إدخال بريد إلكتروني صحيح."
    label = _FIELD_LABELS.get(field, "البيانات المطلوبة")
    if error_type == "missing":
        return f"يرجى إدخال {label}."
    if error_type in {"string_too_short", "string_too_long", "string_pattern_mismatch"}:
        return f"يرجى إدخال {label} بشكل صحيح."
    if error_type in {"greater_than", "greater_than_equal", "less_than", "less_than_equal"}:
        return f"قيمة {label} خارج النطاق المسموح."
    return "يرجى مراجعة البيانات المدخلة."


def install_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = request_id[:100]
        response = await call_next(request)
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        details = []
        if isinstance(exc.detail, dict):
            code = exc.detail.get("code", "HTTP_ERROR")
            message = exc.detail.get("message", "تعذر تنفيذ الطلب")
            details = exc.detail.get("details", [])
        else:
            message = str(exc.detail)
            code = {401: "UNAUTHENTICATED", 403: "FORBIDDEN", 404: "NOT_FOUND", 409: "CONFLICT", 422: "VALIDATION_ERROR"}.get(exc.status_code, "HTTP_ERROR")
        return JSONResponse(status_code=exc.status_code,
            content={"error": {"code": code, "message": message, "details": details}, "request_id": request.state.request_id},
            headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = exc.errors()
        details = [{"field": _FIELD_LABELS.get(str(e.get("loc", ("",))[-1]), "الطلب"),
                    "message": _arabic_validation_message(e)} for e in errors]
        message = "يرجى اختيار موعد متاح من القائمة." if any("slot_id" in e.get("loc", ()) for e in errors) else "يرجى مراجعة البيانات المدخلة."
        return JSONResponse(status_code=422, content={"error": {"code": "VALIDATION_ERROR", "message": message,
            "details": details},
            "request_id": request.state.request_id})

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        logger.exception("Unhandled request error", extra={"request_id": request.state.request_id})
        return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "حدث خطأ داخلي", "details": []},
            "request_id": request.state.request_id})
