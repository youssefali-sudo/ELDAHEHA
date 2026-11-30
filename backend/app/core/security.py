"""Small, reviewed cryptographic building blocks.

Passwords are hashed (not encrypted). Application data uses AES-256-GCM.
Keys must be supplied by the deployment environment/secret manager.
"""
import base64
import binascii
import os

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password must not be empty")
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, TypeError):
        return False


def _encryption_key() -> bytes:
    encoded = get_settings().data_encryption_key_b64
    if not encoded:
        raise RuntimeError("DATA_ENCRYPTION_KEY_B64 is not configured")
    try:
        key = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise RuntimeError("DATA_ENCRYPTION_KEY_B64 must be valid Base64") from exc
    if len(key) != 32:
        raise RuntimeError("AES-256-GCM requires a 32-byte key")
    return key


def encrypt_data(plaintext: bytes, associated_data: bytes | None = None) -> str:
    """Return versioned Base64(nonce || ciphertext+tag)."""
    nonce = os.urandom(12)
    ciphertext = AESGCM(_encryption_key()).encrypt(nonce, plaintext, associated_data)
    token = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
    return f"v1.{token}"


def decrypt_data(token: str, associated_data: bytes | None = None) -> bytes:
    if not token.startswith("v1."):
        raise ValueError("Unsupported encrypted payload version")
    try:
        raw = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Malformed encrypted payload") from exc
    if len(raw) < 12 + 16:
        raise ValueError("Encrypted payload is too short")
    try:
        return AESGCM(_encryption_key()).decrypt(raw[:12], raw[12:], associated_data)
    except InvalidTag as exc:
        raise ValueError("Encrypted payload authentication failed") from exc
