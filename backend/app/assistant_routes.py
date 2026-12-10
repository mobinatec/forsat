import json

import httpx
from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core import settings

router = APIRouter(prefix="/api/v1/assistant", tags=["AI assistant"])


class SuggestionRequest(BaseModel):
    description: str = Field(min_length=4, max_length=3000)


def _fallback(text: str) -> list[str]:
    value = text.lower()
    rules = [
        (("آب", "لوله", "نشتی", "شیر"), ["لوله‌کشی و رفع نشتی", "تعمیر شیرآلات", "رفع گرفتگی فاضلاب"]),
        (("برق", "لامپ", "فیوز", "پریز"), ["برق‌کاری ساختمان", "نصب روشنایی", "عیب‌یابی برق"]),
        (("کولر", "سرما", "گرما", "پکیج"), ["سرویس کولر", "تعمیر سیستم سرمایش", "سرویس پکیج"]),
        (("نظافت", "تمیز", "شست‌وشو"), ["نظافت منزل", "شست‌وشوی مبل", "نظافت راه‌پله"]),
        (("لپ‌تاپ", "کامپیوتر", "شبکه", "موبایل"), ["تعمیر رایانه و موبایل", "تعمیر لپ‌تاپ", "راه‌اندازی شبکه"]),
    ]
    for terms, suggestions in rules:
        if any(term in value for term in terms):
            return suggestions
    return ["تعمیرات منزل", "نظافت و شست‌وشو", "خدمات دیجیتال"]


@router.post("/suggest")
async def suggest_service(payload: SuggestionRequest):
    """AI-backed service classification with a deterministic offline fallback."""
    if settings.ai_api_key:
        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                response = await client.post(
                    f"{settings.ai_base_url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {settings.ai_api_key}"},
                    json={
                        "model": settings.ai_model,
                        "temperature": 0.2,
                        "response_format": {"type": "json_object"},
                        "messages": [
                            {"role": "system", "content": (
                                "You classify Persian home and professional service requests. "
                                "Return JSON only with keys suggestions (array of 3 short Persian service names), "
                                "urgency (low|normal|high), and missing_details (array of short Persian questions). "
                                "Do not diagnose medical or safety emergencies; recommend local emergency services when appropriate."
                            )},
                            {"role": "user", "content": payload.description},
                        ],
                    },
                )
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                parsed = json.loads(content)
                suggestions = parsed.get("suggestions", [])
                if not isinstance(suggestions, list):
                    raise ValueError("Invalid assistant response")
                return {
                    "mode": "ai",
                    "suggestions": [str(item)[:100] for item in suggestions[:5]],
                    "urgency": parsed.get("urgency", "normal"),
                    "missing_details": [str(item)[:180] for item in parsed.get("missing_details", [])[:5]],
                }
        except (httpx.HTTPError, KeyError, ValueError, TypeError, json.JSONDecodeError):
            pass
    return {
        "mode": "rules",
        "suggestions": _fallback(payload.description),
        "urgency": "normal",
        "missing_details": [],
    }
