import logging
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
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
        "country_code": "IN",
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
