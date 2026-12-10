from pydantic import Field

from app.core.schemas import APIModel


class TriageInput(APIModel):
    symptoms: list[str] = Field(min_length=1, max_length=20, description="الأعراض التي يشعر بها المستخدم")
    age: int | None = Field(default=None, ge=0, le=120)
    duration_days: int | None = Field(default=None, ge=0, le=3650)


class TriageRead(APIModel):
    urgency: str
    recommended_department: str
    advice: list[str]
    emergency: bool
    disclaimer: str


class MedicalChatInput(APIModel):
    message: str = Field(min_length=2, max_length=6000)


class MedicalChatRead(APIModel):
    answer: str
    medical_only: bool = True
    disclaimer: str
