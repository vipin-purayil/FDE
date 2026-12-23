import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy.schema import CreateSchema, DropSchema
from sqlmodel import Session, SQLModel, create_engine

from app.cli import seed_employees
from app.core.config import Settings
from app.core.security import create_access_token
from app.db import get_engine
from app.main import app


@pytest.mark.skipif(
    not os.environ.get("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to run the real PostgreSQL integration test",
)
def test_postgresql_storage_and_profile(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, migration_config: Config
) -> None:
    url = os.environ["TEST_DATABASE_URL"]
    if not url.startswith("postgresql+psycopg://"):
        pytest.fail("TEST_DATABASE_URL must use postgresql+psycopg://")
    base_engine = create_engine(url, hide_parameters=True, connect_args={"connect_timeout": 5})
    schema = f"evabot_test_{uuid4().hex}"
    with base_engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    engine = create_engine(
        url,
        hide_parameters=True,
        connect_args={"connect_timeout": 5, "options": f"-csearch_path={schema}"},
    )
    monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "head")
            assert compare_metadata(MigrationContext.configure(connection), SQLModel.metadata) == []
        with Session(engine) as session:
            seed_employees(session)
            seed_employees(session)
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            token = create_access_token("EMP002", settings)
            response = client.get("/me/profile", headers={"Authorization": f"Bearer {token}"})
            assert response.status_code == 200
            assert response.json()["full_name"] == "Priya Shah"
            assert response.json()["reporting_manager"] == "Alex Morgan"
            assert (
                client.get(
                    "/me/profile?employee_id=EMP001", headers={"Authorization": f"Bearer {token}"}
                ).status_code
                == 422
            )
    finally:
        get_engine.cache_clear()
        engine.dispose()
        with base_engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        base_engine.dispose()
