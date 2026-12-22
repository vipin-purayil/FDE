from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine

from app.cli import seed_employees
from app.core.config import Settings, get_settings
from app.core.security import create_access_token
from app.db import get_engine
from app.main import app


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@localhost/evabot_test")
    monkeypatch.setenv("JWT_SECRET", "test-only-secret-not-for-deployment-123456789")
    monkeypatch.setenv("JWT_ISSUER", "evabot-test")
    monkeypatch.setenv("JWT_AUDIENCE", "evabot-test-api")
    monkeypatch.setenv("TOKEN_EXPIRE_MINUTES", "30")
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield get_settings()
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def engine(tmp_path: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Engine]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_employees(session)
    monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(engine: Engine) -> Iterator[TestClient]:
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def headers(settings: Settings) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token('EMP002', settings)}"}
