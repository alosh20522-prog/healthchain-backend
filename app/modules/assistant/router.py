import asyncio
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.modules.assistant.schemas import MedicalChatInput, MedicalChatRead, TriageInput, TriageRead

router = APIRouter(prefix="/assistant", tags=["المساعد الصحي الذكي"])

_MEDICAL_SYSTEM_PROMPT = """أنت مساعد معلومات صحية باللغة العربية. أجب حصراً عن الأسئلة الطبية والصحية والتغذية والوقاية والأدوية والتحاليل والرعاية الصحية. إذا كان السؤال خارج هذه المجالات، اعتذر باختصار واطلب سؤالاً طبياً. لا تدّع أنك طبيب ولا تقدم تشخيصاً نهائياً. اذكر درجة عدم اليقين، واطلب مراجعة مختص عند الحاجة. لا تصف جرعات دوائية شخصية أو توقف دواءً موصوفاً. عند ذكر أعراض قد تدل على خطر فوري (ألم صدري شديد، صعوبة تنفس، علامات جلطة، نزيف شديد، فقدان وعي، أفكار إيذاء النفس)، ابدأ بالتوصية بالاتصال بالإسعاف/الطوارئ المحلية فوراً ولا تؤخر الرعاية بأسئلة إضافية. لا تطلب أسماء أو أرقام هوية أو بيانات تعريفية، ولا تطلب معلومات أكثر من اللازم."""


def _request_medical_answer(message: str) -> str:
    endpoint = settings.medical_ai_base_url.rstrip("/") + "/chat/completions"
    payload = json.dumps({
        "model": settings.medical_ai_model,
        "messages": [
            {"role": "system", "content": _MEDICAL_SYSTEM_PROMPT},
            {"role": "user", "content": message},
        ],
        "temperature": 0.2,
    }).encode("utf-8")
    request = Request(endpoint, data=payload, headers={
        "Authorization": f"Bearer {settings.medical_ai_api_key}",
        "Content-Type": "application/json",
    }, method="POST")
    try:
        with urlopen(request, timeout=45) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"].strip()
    except (HTTPError, URLError, TimeoutError, KeyError, IndexError, ValueError) as exc:
        raise RuntimeError("تعذر الحصول على إجابة من مزود المساعد الطبي") from exc


@router.post("/chat", response_model=MedicalChatRead, summary="اسأل المساعد عن موضوع طبي")
async def medical_chat(data: MedicalChatInput):
    """Medical-only conversational assistance; requires a configured AI provider key."""
    if not settings.medical_ai_api_key:
        raise HTTPException(503, "المساعد الحواري غير مفعّل. اضبط MEDICAL_AI_API_KEY في البيئة.")
    try:
        answer = await asyncio.to_thread(_request_medical_answer, data.message.strip())
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    return MedicalChatRead(
        answer=answer,
        disclaimer="معلومات عامة للمساعدة ولا تمثل تشخيصًا أو وصفة طبية. راجع مختصًا، والطوارئ فورًا عند وجود أعراض خطرة.",
    )

# Rule-based initial guidance. This is deliberately not a diagnostic model.
_EMERGENCY = {
    "ألم شديد في الصدر", "ضيق تنفس شديد", "فقدان الوعي", "إغماء", "ضعف مفاجئ في جهة من الجسم",
    "صعوبة مفاجئة في الكلام", "نزيف شديد", "تشنجات", "حساسية شديدة", "ألم صدر",
}
_RULES = [
    ({"ألم صدر", "ألم شديد في الصدر", "خفقان", "ضيق تنفس"}, "القلب والصدر"),
    ({"حمى", "سعال", "إرهاق", "صداع", "ألم حلق", "ألم بطن"}, "الباطنية أو طب الأسرة"),
    ({"ألم مفاصل", "ألم عظام", "إصابة", "تورم مفصل"}, "العظام"),
    ({"طفل", "حمى طفل", "سعال طفل"}, "الأطفال"),
    ({"حمل", "نزيف أثناء الحمل", "ألم أثناء الحمل"}, "النساء والولادة"),
    ({"ألم أسنان", "تورم اللثة", "نزيف اللثة"}, "الأسنان"),
    ({"طفح جلدي", "حكة", "تساقط الشعر"}, "الجلدية"),
]


@router.post("/triage", response_model=TriageRead, summary="توجيه أولي حسب الأعراض دون تشخيص")
async def triage(data: TriageInput):
    normalized = {item.strip().lower() for item in data.symptoms if item.strip()}
    if normalized & _EMERGENCY:
        return TriageRead(
            urgency="طارئ",
            recommended_department="الطوارئ والإسعاف",
            advice=["اتصل بالإسعاف المحلي أو توجّه إلى أقرب قسم طوارئ فورًا.", "لا تنتظر ردًا من هذا المساعد."],
            emergency=True,
            disclaimer="هذا تنبيه احترازي مبني على الكلمات المدخلة ولا يمثل تشخيصًا طبيًا.",
        )

    department = "طب الأسرة أو الباطنية"
    for keywords, target in _RULES:
        if normalized & keywords:
            department = target
            break

    advice = [f"يمكنك البدء بحجز موعد لدى قسم {department}.", "إذا ساءت الأعراض أو ظهرت علامة طارئة، اطلب الرعاية العاجلة."]
    if data.duration_days is not None and data.duration_days >= 7:
        advice.insert(0, "استمرار الأعراض أسبوعًا أو أكثر يستدعي تقييمًا من مختص.")
    if data.age is not None and data.age < 5:
        advice.append("لأن العمر أقل من خمس سنوات، تواصل مع ولي الأمر ومقدم رعاية صحية عند استمرار الأعراض.")
    return TriageRead(
        urgency="غير طارئ مبدئيًا",
        recommended_department=department,
        advice=advice,
        emergency=False,
        disclaimer="إرشاد أولي آلي وليس تشخيصًا أو بديلًا عن الطبيب. لم تُحفظ الأعراض في قاعدة البيانات.",
    )
