import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db import get_session
from app.main import app


def test_welcome_and_health(client: TestClient) -> None:
    assert client.get("/").json() == {"message": "Welcome to FastAPI"}
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_profile_contract_and_manager_name(client: TestClient, headers: dict[str, str]) -> None:
    response = client.get("/me/profile", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "employee_id": "EMP002",
        "full_name": "Priya Shah",
        "email": "priya.shah@example.test",
        "job_title": "Software Engineer",
        "department": "Engineering",
        "country_code": "IND",
        "location": "Bengaluru",
        "reporting_manager": "Alex Morgan",
    }
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Request-ID"]


def test_manager_without_manager(client: TestClient, settings: Settings) -> None:
    token = create_access_token("EMP001", settings)
    response = client.get("/me/profile", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["employee_id"] == "EMP001"
    assert response.json()["reporting_manager"] is None


@pytest.mark.parametrize(
    "path,status",
    [
        ("/me/profile?employee_id=EMP001", 422),
        ("/me/profile?user_id=EMP001", 422),
        ("/me/profile?sub=EMP001", 422),
        ("/me/profile/EMP001", 404),
        ("/employees/EMP001", 404),
    ],
)
def test_cannot_select_another_employee(
    client: TestClient, headers: dict[str, str], path: str, status: int
) -> None:
    response = client.get(path, headers={**headers, "X-Employee-ID": "EMP001"})
    assert response.status_code == status
    assert "Alex Morgan" not in response.text


def test_identity_headers_cannot_override_token(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get("/me/profile", headers={**headers, "X-Employee-ID": "EMP001"})
    assert response.status_code == 200
    assert response.json()["employee_id"] == "EMP002"


@pytest.mark.parametrize("authorization", [None, "Basic fake", "Bearer invalid"])
def test_missing_or_malformed_auth(client: TestClient, authorization: str | None) -> None:
    headers = {"Authorization": authorization} if authorization else {}
    response = client.get("/me/profile", headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize(
    "case", ["expired", "audience", "issuer", "signature", "missing", "subject"]
)
def test_invalid_token_claims(client: TestClient, settings: Settings, case: str) -> None:
    now = datetime.now(UTC)
    claims = {
        "sub": "EMP002",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    secret = settings.jwt_secret.get_secret_value()
    if case == "expired":
        claims["exp"] = now - timedelta(seconds=1)
    elif case == "audience":
        claims["aud"] = "another-api"
    elif case == "issuer":
        claims["iss"] = "another-issuer"
    elif case == "signature":
        secret = "different-test-secret-not-for-deployment-123456"
    elif case == "missing":
        del claims["exp"]
    else:
        claims["sub"] = " "
    token = jwt.encode(claims, secret, algorithm="HS256")
    response = client.get("/me/profile", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "A valid bearer token is required"


def test_unknown_employee(client: TestClient, settings: Settings) -> None:
    token = create_access_token("UNKNOWN", settings)
    response = client.get("/me/profile", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "profile_not_found"


@pytest.mark.parametrize(
    "exception,status,code",
    [
        (
            OperationalError("SELECT private_data", {}, Exception("db-password")),
            503,
            "database_unavailable",
        ),
        (RuntimeError("confidential-value"), 500, "internal_error"),
    ],
)
def test_safe_server_errors(
    client: TestClient,
    exception: Exception,
    status: int,
    code: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def failing_session() -> None:
        raise exception

    app.dependency_overrides[get_session] = failing_session
    try:
        with caplog.at_level(logging.ERROR, logger="evabot"):
            response = client.get("/health")
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert response.json()["request_id"]
    assert response.headers["X-Request-ID"] == response.json()["request_id"]
    for private_value in ["private_data", "db-password", "confidential-value"]:
        assert private_value not in response.text
        assert private_value not in caplog.text
    assert "exception_type=" in caplog.text


def test_logs_do_not_contain_profile_tokens_or_query_values(
    client: TestClient, headers: dict[str, str], caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="evabot"):
        response = client.get("/me/profile", headers=headers)
        rejected = client.get("/me/profile?private=confidential-value", headers=headers)
    assert response.status_code == 200
    assert rejected.status_code == 422
    assert response.headers["X-Request-ID"] in caplog.text
    assert '"route": "/me/profile"' in caplog.text
    for value in [
        headers["Authorization"].removeprefix("Bearer "),
        "confidential-value",
        "Priya Shah",
        "priya.shah@example.test",
    ]:
        assert value not in caplog.text
        assert value not in rejected.text


def test_policies_are_country_scoped_and_paginated(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get("/policies?limit=10&offset=0", headers=headers)
    assert response.status_code == 200
    assert response.headers["X-API-Version"] == "1"
    body = response.json()
    assert body["limit"] == 10
    assert body["offset"] == 0
    assert body["total"] >= 2
    assert {policy["code"] for policy in body["items"]} >= {
        "GLOBAL-SECURITY",
        "IN-HOLIDAY",
    }
    assert all(policy["country_code"] in {None, "IND"} for policy in body["items"])


def test_holidays_are_country_scoped_and_support_year(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get("/holidays?limit=10&offset=0&year=2026", headers=headers)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 2
    assert [holiday["name"] for holiday in body["items"]] == [
        "Republic Day",
        "Independence Day",
    ]
    assert all(holiday["country_code"] == "IND" for holiday in body["items"])


def test_routes_are_not_duplicated_with_version_prefix(
    client: TestClient, headers: dict[str, str]
) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {"/", "/health", "/me/profile", "/policies", "/holidays", "/dev/token"}
    for path in ("/v1/", "/v1/health", "/v1/me/profile", "/v1/policies", "/v1/holidays"):
        assert client.get(path, headers=headers).status_code == 404


@pytest.mark.parametrize("path", ["/policies", "/holidays"])
def test_hr_routes_require_authentication(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_dev_token_endpoint_disabled_by_default(client: TestClient) -> None:
    response = client.post("/dev/token", json={"employee_id": "EMP001"})
    assert response.status_code == 404
    assert "access_token" not in response.json()


@pytest.mark.parametrize("employee_id", ["EMP001", "EMP002"])
def test_dev_token_authenticates_selected_employee(
    client: TestClient,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    employee_id: str,
) -> None:
    monkeypatch.setenv("ENABLE_DEV_TOKEN_ENDPOINT", "true")
    get_settings.cache_clear()
    with caplog.at_level(logging.INFO, logger="evabot"):
        response = client.post("/dev/token", json={"employee_id": employee_id})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type", "expires_in"}
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.token_expire_minutes * 60
    assert response.headers["Cache-Control"] == "no-store"
    assert body["access_token"] not in caplog.text
    assert employee_id not in caplog.text
    profile = client.get("/me/profile", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert profile.status_code == 200
    assert profile.json()["employee_id"] == employee_id


@pytest.mark.parametrize(
    "payload,status",
    [
        ({"employee_id": "UNKNOWN"}, 404),
        ({}, 422),
        ({"employee_id": ""}, 422),
        ({"employee_id": " EMP001 "}, 422),
        ({"employee_id": "X" * 33}, 422),
        ({"employee_id": "EMP001", "extra": "private-value"}, 422),
    ],
)
def test_dev_token_rejects_unknown_or_invalid_employee(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, payload: dict[str, str], status: int
) -> None:
    monkeypatch.setenv("ENABLE_DEV_TOKEN_ENDPOINT", "true")
    get_settings.cache_clear()
    response = client.post("/dev/token", json=payload)
    assert response.status_code == status
    assert "access_token" not in response.json()
