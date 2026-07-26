"""FastAPI auth dependencies: get_current_user + require(perm)."""

from __future__ import annotations

import uuid

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.deps.auth import AuthenticatedUser, get_current_user, require
from app.deps.services import get_jwt_service
from app.security.jwt import JWTService


@pytest.fixture
def bare_app(jwt_service: JWTService) -> FastAPI:
    app = FastAPI()

    @app.get("/whoami")
    async def whoami(user: AuthenticatedUser = Depends(get_current_user)) -> dict:  # type: ignore[type-arg]
        return {"user_id": str(user.user_id), "perms": list(user.perms)}

    @app.get("/kb", dependencies=[Depends(require("kb:read"))])
    async def read_kb() -> dict[str, str]:
        return {"ok": "yes"}

    app.dependency_overrides[get_jwt_service] = lambda: jwt_service
    return app


def _issue(jwt_service: JWTService, perms: list[str]) -> str:
    token, _ = jwt_service.issue_access_token(
        user_id=uuid.uuid4(), company_id=uuid.uuid4(), roles=["admin"], perms=perms
    )
    return token


def test_missing_bearer_returns_401(bare_app: FastAPI) -> None:
    with TestClient(bare_app) as client:
        resp = client.get("/whoami")
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"]["code"] == "auth.token.missing"


def test_bad_bearer_returns_401(bare_app: FastAPI) -> None:
    with TestClient(bare_app) as client:
        resp = client.get("/whoami", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401
    assert resp.json()["detail"]["error"]["code"] == "auth.token.invalid"


def test_valid_bearer_returns_200(bare_app: FastAPI, jwt_service: JWTService) -> None:
    token = _issue(jwt_service, perms=["kb:read"])
    with TestClient(bare_app) as client:
        resp = client.get("/whoami", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["perms"] == ["kb:read"]


def test_require_permits_when_perm_present(bare_app: FastAPI, jwt_service: JWTService) -> None:
    token = _issue(jwt_service, perms=["kb:read"])
    with TestClient(bare_app) as client:
        resp = client.get("/kb", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200


def test_require_denies_when_perm_missing(bare_app: FastAPI, jwt_service: JWTService) -> None:
    token = _issue(jwt_service, perms=["conversation:read"])
    with TestClient(bare_app) as client:
        resp = client.get("/kb", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 403
    body = resp.json()["detail"]["error"]
    assert body["code"] == "auth.permission.denied"
    assert body["details"]["required"] == "kb:read"
