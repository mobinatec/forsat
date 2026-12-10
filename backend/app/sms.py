import httpx

from app.core import settings


class SmsDeliveryError(Exception):
    """Raised when the SMS provider cannot accept an OTP message."""


def send_otp(phone: str, code: str) -> None:
    if not settings.kavenegar_api_key or not settings.kavenegar_otp_template:
        raise SmsDeliveryError("SMS provider is not configured.")

    url = (
        "https://api.kavenegar.com/v1/"
        f"{settings.kavenegar_api_key}/verify/lookup.json"
    )
    try:
        response = httpx.get(
            url,
            params={
                "receptor": phone,
                "token": code,
                "template": settings.kavenegar_otp_template,
                "type": "sms",
            },
            timeout=settings.kavenegar_timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SmsDeliveryError("SMS provider request failed.") from exc

    # Kavenegar responses contain a return.status field. Accept only the
    # documented success status; do not expose provider details or the API key.
    item = payload[0] if isinstance(payload, list) and payload else payload
    provider_status = (
        item.get("return", {}).get("status")
        if isinstance(item, dict)
        else None
    )
    if provider_status != 200:
        raise SmsDeliveryError("SMS provider did not accept the OTP message.")
