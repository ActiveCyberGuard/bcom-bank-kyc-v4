"""Authenticated encryption (AES-256-GCM) for PII fields and uploaded documents."""

import base64
import hashlib
import hmac
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


class DecryptionError(Exception):
    pass


def _key() -> bytes:
    return base64.urlsafe_b64decode(get_settings().field_encryption_key)


def encrypt_bytes(data: bytes, aad: bytes = b"") -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key()).encrypt(nonce, data, aad)


def decrypt_bytes(blob: bytes, aad: bytes = b"") -> bytes:
    try:
        return AESGCM(_key()).decrypt(blob[:12], blob[12:], aad)
    except InvalidTag:
        raise DecryptionError(
            "Data failed authentication (tampered or wrong key)"
        ) from None


def encrypt_json(obj: dict, aad: bytes = b"") -> str:
    return base64.b64encode(encrypt_bytes(json.dumps(obj).encode(), aad)).decode()


def decrypt_json(token: str, aad: bytes = b"") -> dict:
    return json.loads(decrypt_bytes(base64.b64decode(token), aad))


def blind_index(value: str, purpose: str) -> str:
    """Keyed hash for exact-match lookups (duplicate detection) without storing plaintext."""
    k = hmac.new(_key(), f"blind-index:{purpose}".encode(), hashlib.sha256).digest()
    return hmac.new(k, value.strip().lower().encode(), hashlib.sha256).hexdigest()
