import base64
import os

import pytest

from app.core.config import get_settings
from app.core.security import (
    decrypt_data,
    encrypt_data,
    hash_password,
    verify_password,
)


@pytest.fixture(autouse=True)
def test_encryption_key(monkeypatch):
    monkeypatch.setenv("DATA_ENCRYPTION_KEY_B64", base64.b64encode(os.urandom(32)).decode())
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_password_hash_is_not_plaintext_and_verifies():
    password = "a-long-test-password"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong-password", hashed)


def test_encrypt_decrypt_round_trip():
    encrypted = encrypt_data(b"student-private-data", b"student:42")
    assert encrypted.startswith("v1.")
    assert decrypt_data(encrypted, b"student:42") == b"student-private-data"


def test_wrong_associated_data_is_rejected():
    encrypted = encrypt_data(b"private", b"record:1")
    with pytest.raises(ValueError):
        decrypt_data(encrypted, b"record:2")


def test_missing_key_fails_closed(monkeypatch):
    monkeypatch.delenv("DATA_ENCRYPTION_KEY_B64", raising=False)
    get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        encrypt_data(b"secret")
