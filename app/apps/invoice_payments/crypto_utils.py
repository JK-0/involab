"""Fernet-based encryption helpers for stored gateway credentials.

The key comes from the ``INVOICE_PAYMENTS_FERNET_KEY`` setting — a base64
url-safe 32-byte key, e.g. ``Fernet.generate_key()``.
"""
import json

from cryptography.fernet import Fernet
from django.conf import settings


def _fernet() -> Fernet:
    """Build a Fernet instance from the configured key, or raise if missing."""
    key = getattr(settings, 'INVOICE_PAYMENTS_FERNET_KEY', '')
    if not key:
        raise RuntimeError('INVOICE_PAYMENTS_FERNET_KEY is not configured.')
    return Fernet(key.encode() if isinstance(key, str) else key)


def encrypt_creds(plain: dict) -> bytes:
    """Encrypt a credentials dict into a Fernet token (bytes)."""
    return _fernet().encrypt(json.dumps(plain).encode())


def decrypt_creds(ciphertext) -> dict:
    """Decrypt a Fernet token back into the original credentials dict."""
    return json.loads(_fernet().decrypt(bytes(ciphertext)).decode())
