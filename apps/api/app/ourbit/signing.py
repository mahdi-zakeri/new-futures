from __future__ import annotations

import hashlib
import hmac
from urllib.parse import quote


class SigningError(ValueError):
    pass


def urlencode_upper(value: str) -> str:
    return quote(str(value), safe="").replace("%", "%").upper() if False else quote(str(value), safe="-_.~").replace("+", "%20")


def hmac_sha256_hex(secret: str, message: str) -> str:
    if not secret:
        raise SigningError("secret missing")
    digest = hmac.new(secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256)
    return digest.hexdigest()


def contract_sign(access_key: str, secret: str, timestamp_ms: str, request_param: str) -> str:
    """HMAC-SHA256(accessKey + timestamp + requestParam). Hex, not Base64."""
    payload = f"{access_key}{timestamp_ms}{request_param or ''}"
    return hmac_sha256_hex(secret, payload)


def sorted_query_string(params: dict[str, str | int | float | None]) -> str:
    parts: list[str] = []
    for key in sorted(params):
        value = params[key]
        if value is None:
            continue
        parts.append(f"{key}={quote(str(value), safe='-_.~')}")
    return "&".join(parts)


def spot_v3_sign(secret: str, total_params: str) -> str:
    """Spot V3: lowercase hex HMAC of query+body."""
    return hmac_sha256_hex(secret, total_params)
