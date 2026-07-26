"""JWTService: issue/verify roundtrip + rejection on tampering, wrong secret, expiry."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest

from app.security.jwt import JWTService, JWTVerificationError


def _svc(**overrides: object) -> JWTService:
    base = {
        "secret": "test-secret-32bytes-min-for-hs256-really",
        "algorithm": "HS256",
        "issuer": "utl-test",
        "access_ttl_seconds": 60,
    }
    return JWTService(**{**base, **overrides})  # type: ignore[arg-type]


def test_issue_and_verify_roundtrip() -> None:
    svc = _svc()
    uid = uuid.uuid4()
    cid = uuid.uuid4()
    token, issued_claims = svc.issue_access_token(
        user_id=uid, company_id=cid, roles=["admin"], perms=["kb:read", "kb:write"]
    )

    verified = svc.verify_access_token(token)
    assert verified.sub == uid
    assert verified.company_id == cid
    assert verified.roles == ("admin",)
    assert set(verified.perms) == {"kb:read", "kb:write"}
    assert verified.jti == issued_claims.jti
    assert verified.has_perm("kb:read")
    assert not verified.has_perm("kb:delete")


def test_tampered_signature_rejected() -> None:
    svc = _svc()
    token, _ = svc.issue_access_token(
        user_id=uuid.uuid4(), company_id=uuid.uuid4(), roles=[], perms=[]
    )
    tampered = token[:-4] + ("AAAA" if token[-4:] != "AAAA" else "BBBB")
    with pytest.raises(JWTVerificationError):
        svc.verify_access_token(tampered)


def test_wrong_secret_rejected() -> None:
    a = _svc(secret="one-secret-that-is-32-bytes-long-really")
    b = _svc(secret="two-secret-that-is-32-bytes-long-really")
    token, _ = a.issue_access_token(
        user_id=uuid.uuid4(), company_id=uuid.uuid4(), roles=[], perms=[]
    )
    with pytest.raises(JWTVerificationError):
        b.verify_access_token(token)


def test_expired_token_rejected() -> None:
    svc = _svc(access_ttl_seconds=60)
    past = datetime.now(UTC) - timedelta(hours=1)
    token, _ = svc.issue_access_token(
        user_id=uuid.uuid4(),
        company_id=uuid.uuid4(),
        roles=[],
        perms=[],
        now=past,
    )
    with pytest.raises(JWTVerificationError):
        svc.verify_access_token(token)


def test_missing_required_claim_rejected() -> None:
    svc = _svc()
    # Craft a token that has iss + exp + iat but no company_id.
    payload = {
        "iss": "utl-test",
        "sub": str(uuid.uuid4()),
        "jti": "abc",
        "iat": int(datetime.now(UTC).timestamp()),
        "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
    }
    bad = pyjwt.encode(
        payload, "test-secret-32bytes-min-for-hs256-really", algorithm="HS256"
    )
    with pytest.raises(JWTVerificationError):
        svc.verify_access_token(bad)
