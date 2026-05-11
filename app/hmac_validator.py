from __future__ import annotations

import hashlib
import hmac


_PREFIX = "sha256="


def verify_signature(payload: bytes, header_value: str, secret: str) -> bool:
    if not header_value or not header_value.startswith(_PREFIX):
        return False
    received_hex = header_value[len(_PREFIX):]
    if len(received_hex) != 64:
        return False
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, received_hex)
