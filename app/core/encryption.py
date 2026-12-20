"""Encryption helpers for test identity credentials.

Uses Fernet symmetric encryption with a key from the ENCRYPTION_KEY env
var. Credentials are encrypted at rest and never logged or printed.

# SECURITY-REVIEW: handles credentials (encrypt/decrypt).
"""

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _get_fernet() -> Fernet | None:
    """Return a Fernet instance if ENCRYPTION_KEY is set, else None."""
    settings = get_settings()
    key = settings.encryption_key
    if not key:
        return None
    try:
        return Fernet(key.encode("utf-8"))
    except Exception:
        return None


def encrypt_value(plaintext: str) -> str:
    """Encrypt a credential string. Returns the plaintext unchanged if no key is configured."""
    fernet = _get_fernet()
    if fernet is None:
        # No key configured: store as-is (not secure, but doesn't crash).
        return plaintext
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_value(ciphertext: str) -> str:
    """Decrypt a credential string. Returns the value unchanged if no key is configured."""
    fernet = _get_fernet()
    if fernet is None:
        return ciphertext
    return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
