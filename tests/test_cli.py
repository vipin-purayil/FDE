import jwt
import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from app.cli import main, seed_employees
from app.core.config import Settings, get_settings
from app.db import get_engine
from app.models.employee import Employee


def test_seed_is_idempotent(engine: Engine) -> None:
    with Session(engine) as session:
        seed_employees(session)
        seed_employees(session)
        employees = session.exec(select(Employee)).all()
        assert len(employees) == 2
        assert {employee.country_code for employee in employees} == {"GB", "IND"}


@pytest.mark.parametrize("command", ["init-db", "seed", "token"])
def test_cli_commands(
    engine: Engine,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    arguments = ["evabot", command]
    if command == "token":
        arguments.extend(["--employee-id", "EMP002"])
    monkeypatch.setattr("sys.argv", arguments)
    main()
    output = capsys.readouterr().out.strip()
    if command == "token":
        claims = jwt.decode(
            output,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
        )
        assert claims["sub"] == "EMP002"
    else:
        assert "migrations applied" in output or "seeded" in output


def test_cli_refuses_unknown_employee(
    engine: Engine, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["evabot", "token", "--employee-id", "UNKNOWN"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert "Employee not found" in capsys.readouterr().err


@pytest.mark.parametrize(
    "variable,value",
    [
        ("JWT_SECRET", "invalid-config-sentinel"),
        ("DATABASE_URL", "postgresql://test:test@localhost/evabot"),
    ],
)
def test_cli_safe_configuration_error(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
) -> None:
    monkeypatch.setenv(variable, value)
    get_settings.cache_clear()
    monkeypatch.setattr("sys.argv", ["evabot", "seed"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    output = capsys.readouterr().err
    assert "Invalid configuration" in output
    assert value not in output


def test_cli_safe_database_error(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def unavailable(*args, **kwargs):
        raise OperationalError("private query", {}, Exception("private password"))

    monkeypatch.setattr("app.db.create_engine", unavailable)
    monkeypatch.setattr("sys.argv", ["evabot", "seed"])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    output = capsys.readouterr().err
    assert "Database operation failed" in output
    assert "private" not in output
    get_engine.cache_clear()
