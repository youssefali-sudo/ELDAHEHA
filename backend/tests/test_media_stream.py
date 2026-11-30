import os

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.api import media_stream_routes


def test_decrypt_private_media_and_validate_ranges(tmp_path, monkeypatch):
    key = b"t" * 32
    asset_key = "a" * 32
    plaintext = b"\x00\x00\x00\x18ftypmp42" + (b"sample-video" * 100)
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(f"ELDAHEHA-MEDIA-ASSET-v1:{asset_key}".encode())
    encrypted = encryptor.update(plaintext) + encryptor.finalize()
    (tmp_path / f"{asset_key}.enc").write_bytes(b"EDH1" + nonce + encrypted + encryptor.tag)
    monkeypatch.setattr(media_stream_routes, "_encryption_key", lambda: key)

    decrypted_path, size = media_stream_routes._decrypt_to_temp(asset_key, tmp_path)
    try:
        assert size == len(plaintext)
        assert open(decrypted_path, "rb").read() == plaintext
    finally:
        os.unlink(decrypted_path)

    assert media_stream_routes._range("bytes=0-9", len(plaintext)) == (0, 9)
    assert media_stream_routes._range("bytes=-10", len(plaintext)) == (len(plaintext) - 10, len(plaintext) - 1)


def test_decrypt_rejects_tampered_asset(tmp_path, monkeypatch):
    key = b"z" * 32
    asset_key = "b" * 32
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(f"ELDAHEHA-MEDIA-ASSET-v1:{asset_key}".encode())
    ciphertext = encryptor.update(b"not really a video") + encryptor.finalize()
    tag = bytearray(encryptor.tag)
    tag[0] ^= 0x01
    (tmp_path / f"{asset_key}.enc").write_bytes(b"EDH1" + nonce + ciphertext + bytes(tag))
    monkeypatch.setattr(media_stream_routes, "_encryption_key", lambda: key)

    import pytest
    with pytest.raises(Exception):
        media_stream_routes._decrypt_to_temp(asset_key, tmp_path)
