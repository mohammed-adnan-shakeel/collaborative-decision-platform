from app.core.security import (
    create_access_token,
    decode_access_token,
    generate_otp,
    generate_pkce_pair,
    generate_refresh_token,
    hash_ip,
    hash_otp,
    hash_password,
    hash_refresh_token,
    verify_otp,
    verify_password,
)


def test_password_hash_and_verify():
    h = hash_password("correct-horse-battery")
    assert h != "correct-horse-battery"
    assert verify_password("correct-horse-battery", h)
    assert not verify_password("wrong", h)


def test_otp_generate_and_verify():
    otp = generate_otp()
    assert len(otp) == 6 and otp.isdigit()
    stored = hash_otp(otp)
    assert verify_otp(otp, stored)
    assert not verify_otp("000000", stored) if otp != "000000" else True


def test_refresh_token_hash():
    t = generate_refresh_token()
    assert len(t) > 40
    assert hash_refresh_token(t) == hash_refresh_token(t)
    assert hash_refresh_token(t) != t


def test_access_token_roundtrip():
    t = create_access_token("user-1", "sess-1")
    payload = decode_access_token(t)
    assert payload and payload["sub"] == "user-1" and payload["sid"] == "sess-1"
    assert payload["type"] == "access"


def test_access_token_rejects_garbage():
    assert decode_access_token("not-a-jwt") is None


def test_pkce_pair():
    v, c = generate_pkce_pair()
    assert len(v) > 30
    assert len(c) == 43
    assert "=" not in c


def test_hash_ip_stable():
    assert hash_ip("1.2.3.4") == hash_ip("1.2.3.4")
    assert hash_ip("1.2.3.4") != hash_ip("1.2.3.5")
    assert hash_ip(None) is None