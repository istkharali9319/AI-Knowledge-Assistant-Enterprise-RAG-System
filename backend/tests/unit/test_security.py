from __future__ import annotations

import pytest
from core.security import hash_password, verify_password, create_access_token, decode_access_token
from jose import JWTError


def test_password_hash_and_verify():
    plain = "MyS3cureP@ss"
    hashed = hash_password(plain)
    assert hashed != plain
    assert verify_password(plain, hashed)


def test_wrong_password_fails():
    hashed = hash_password("correct")
    assert not verify_password("wrong", hashed)


def test_access_token_roundtrip():
    token = create_access_token("user-123", "user")
    payload = decode_access_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"


def test_invalid_token_raises():
    with pytest.raises(JWTError):
        decode_access_token("not.a.valid.jwt")
