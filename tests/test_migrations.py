from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect, text
from sqlmodel import Session, SQLModel, create_engine, select

from app.cli import main, seed_employees
from app.core.config import Settings
from app.models.employee import Employee


def test_country_migration_converts_india_and_preserves_other_data(
    tmp_path: Path, migration_config: Config
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'countries.db'}")
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "0002_hr_catalog")
        with Session(engine) as session:
            seed_employees(session)
        with engine.begin() as connection:
            tables = ("employees", "locations", "policies", "holidays")
            for name in tables:
                connection.execute(
                    text(f"UPDATE {name} SET country_code = 'IN' WHERE country_code = 'IND'")
                )
            before = {
                name: connection.execute(text(f"SELECT * FROM {name} ORDER BY id")).mappings().all()
                for name in tables
            }
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "head")
            for name in tables:
                after = (
                    connection.execute(text(f"SELECT * FROM {name} ORDER BY id")).mappings().all()
                )
                expected = [
                    {
                        **row,
                        "country_code": "IND"
                        if row["country_code"] == "IN"
                        else row["country_code"],
                    }
                    for row in before[name]
                ]
                assert [dict(row) for row in after] == expected
            command.downgrade(migration_config, "0002_hr_catalog")
            for name in tables:
                rows = (
                    connection.execute(text(f"SELECT * FROM {name} ORDER BY id")).mappings().all()
                )
                assert rows == before[name]
    finally:
        engine.dispose()


def test_fresh_migrations_match_models_and_are_repeatable(
    tmp_path: Path, migration_config: Config
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'migrations.db'}")
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, "head")
            command.upgrade(migration_config, "head")
            context = MigrationContext.configure(connection)
            assert context.get_current_revision() == "0003_country_codes"
            assert compare_metadata(context, SQLModel.metadata) == []
            assert set(inspect(connection).get_table_names()) == {
                "alembic_version",
                "employees",
                "grades",
                "locations",
                "policies",
                "holidays",
            }
    finally:
        engine.dispose()


@pytest.mark.parametrize("existing_revision", ["0001_employees", "0002_hr_catalog"])
def test_existing_database_can_be_stamped_and_upgraded_without_losing_data(
    tmp_path: Path,
    existing_revision: str,
    migration_config: Config,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'existing.db'}")
    try:
        with engine.begin() as connection:
            migration_config.attributes["connection"] = connection
            command.upgrade(migration_config, existing_revision)
            connection.execute(text("DROP TABLE alembic_version"))
        if existing_revision == "0001_employees":
            with Session(engine) as session:
                session.add(
                    Employee(
                        employee_id="EXISTING",
                        full_name="Existing Person",
                        email="existing@example.test",
                        job_title="Engineer",
                        department="Engineering",
                        country_code="GB",
                        location="London",
                    )
                )
                session.commit()
        else:
            with Session(engine) as session:
                seed_employees(session)
        monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
        monkeypatch.setattr("sys.argv", ["evabot", "adopt-db"])
        main()
        with engine.connect() as connection:
            context = MigrationContext.configure(connection)
            assert context.get_current_revision() == "0003_country_codes"
            assert compare_metadata(context, SQLModel.metadata) == []
        with Session(engine) as session:
            employees = session.exec(select(Employee)).all()
            assert {employee.employee_id for employee in employees} == (
                {"EXISTING"} if existing_revision == "0001_employees" else {"EMP001", "EMP002"}
            )
    finally:
        engine.dispose()


def test_adopt_refuses_schema_drift(
    tmp_path: Path,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'drift.db'}")
    try:
        SQLModel.metadata.create_all(engine, tables=[Employee.__table__])
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE employees ADD COLUMN extra_note VARCHAR(10)"))
        monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
        monkeypatch.setattr("sys.argv", ["evabot", "adopt-db"])
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1
        assert "do not match the migration baseline" in capsys.readouterr().err
        assert "alembic_version" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()


def test_adopt_refuses_already_versioned_database(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["evabot", "adopt-db"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert "Cannot adopt this database automatically" in capsys.readouterr().err
    with Session(engine) as session:
        assert len(session.exec(select(Employee)).all()) == 2


def test_downgrade_and_upgrade_preserve_employee_data(
    engine: Engine, migration_config: Config
) -> None:
    with engine.begin() as connection:
        migration_config.attributes["connection"] = connection
        command.downgrade(migration_config, "0001_employees")
        assert "policies" not in inspect(connection).get_table_names()
        command.upgrade(migration_config, "head")
        assert compare_metadata(MigrationContext.configure(connection), SQLModel.metadata) == []
    with Session(engine) as session:
        assert len(session.exec(select(Employee)).all()) == 2


def test_init_db_creates_a_fresh_versioned_schema(
    tmp_path: Path, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    try:
        monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
        monkeypatch.setattr("sys.argv", ["evabot", "init-db"])
        main()
        with engine.connect() as connection:
            current = MigrationContext.configure(connection).get_current_revision()
            assert current == "0003_country_codes"
    finally:
        engine.dispose()


def test_init_db_refuses_unversioned_tables(
    tmp_path: Path,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    try:
        SQLModel.metadata.create_all(engine)
        monkeypatch.setattr("app.db.create_engine", lambda *args, **kwargs: engine)
        monkeypatch.setattr("sys.argv", ["evabot", "init-db"])
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 1
        assert "Existing unversioned EVABOT tables" in capsys.readouterr().err
        assert "alembic_version" not in inspect(engine).get_table_names()
    finally:
        engine.dispose()
