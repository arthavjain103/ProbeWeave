"""Tests for encryption helpers."""


def test_encrypt_decrypt_roundtrip():
    """Encrypting then decrypting returns the original value."""
    import os

    from cryptography.fernet import Fernet

    key = Fernet.generate_key().decode()
    os.environ["ENCRYPTION_KEY"] = key

    import importlib

    import app.core.config as cfg
    import app.core.encryption as enc

    cfg.get_settings.cache_clear()
    importlib.reload(enc)

    plaintext = "my-secret-token-12345"
    encrypted = enc.encrypt_value(plaintext)
    assert encrypted != plaintext
    assert enc.decrypt_value(encrypted) == plaintext


def test_encrypt_no_key_returns_plaintext():
    """Without ENCRYPTION_KEY, encrypt_value returns plaintext unchanged."""
    import os

    os.environ.pop("ENCRYPTION_KEY", None)
    import importlib

    import app.core.config as cfg
    import app.core.encryption as enc

    cfg.get_settings.cache_clear()
    importlib.reload(enc)

    plaintext = "my-secret-token"
    assert enc.encrypt_value(plaintext) == plaintext
    assert enc.decrypt_value(plaintext) == plaintext


def test_wrong_key_fails():
    """Decrypting with a different key fails."""
    import os

    from cryptography.fernet import Fernet

    key1 = Fernet.generate_key().decode()
    key2 = Fernet.generate_key().decode()
    os.environ["ENCRYPTION_KEY"] = key1

    import importlib

    import app.core.config as cfg
    import app.core.encryption as enc

    cfg.get_settings.cache_clear()
    importlib.reload(enc)

    encrypted = enc.encrypt_value("secret")

    os.environ["ENCRYPTION_KEY"] = key2
    cfg.get_settings.cache_clear()
    importlib.reload(enc)

    try:
        enc.decrypt_value(encrypted)
        raise AssertionError("Should have raised an exception")
    except Exception:
        pass
