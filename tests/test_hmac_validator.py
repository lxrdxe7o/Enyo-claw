import hashlib
import hmac

import pytest

from app.hmac_validator import verify_signature


SECRET = b"test-webhook-secret"
PAYLOAD = b'{"action":"opened","number":1}'


def _sig(payload: bytes = PAYLOAD, secret: bytes = SECRET) -> str:
    mac = hmac.new(secret, payload, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def test_verify_signature_accepts_valid_signature():
    assert verify_signature(PAYLOAD, _sig(), SECRET.decode()) is True


def test_verify_signature_rejects_wrong_signature():
    assert verify_signature(PAYLOAD, "sha256=" + "0" * 64, SECRET.decode()) is False


def test_verify_signature_rejects_tampered_payload():
    tampered = PAYLOAD + b" "
    assert verify_signature(tampered, _sig(), SECRET.decode()) is False


def test_verify_signature_rejects_missing_prefix():
    bad = _sig().split("=", 1)[1]  # raw hex without "sha256="
    assert verify_signature(PAYLOAD, bad, SECRET.decode()) is False


def test_verify_signature_rejects_empty_header():
    assert verify_signature(PAYLOAD, "", SECRET.decode()) is False


def test_verify_signature_rejects_wrong_algorithm():
    assert verify_signature(PAYLOAD, "sha1=deadbeef", SECRET.decode()) is False
