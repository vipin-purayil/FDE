import argparse
import logging
from datetime import date
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util import CommandError
from pydantic import ValidationError
from sqlalchemy import MetaData, String, inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel, select

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db import get_engine
from app.models.employee import Employee
from app.models.hr import Grade, Holiday, Location, Policy
from app.repositories.employees import EmployeeRepository

logger = logging.getLogger("evabot")
BASELINE_HEAD = "0002_hr_catalog"
ADOPTION_HEAD = "0003_country_codes"
HR_TABLES = {"grades", "locations", "policies", "holidays"}
EVABOT_TABLES = {"employees"} | HR_TABLES


def seed_employees(session: Session) -> None:
    manager = session.exec(select(Employee).where(Employee.employee_id == "EMP001")).first()
    if manager is None:
        manager = Employee(
            employee_id="EMP001",
            full_name="Alex Morgan",
            email="alex.morgan@example.test",
            job_title="Engineering Manager",
            department="Engineering",
            country_code="GB",
            location="London",
        )
        session.add(manager)
        session.flush()
    employee = session.exec(select(Employee).where(Employee.employee_id == "EMP002")).first()
    if employee is None:
        session.add(
            Employee(
                employee_id="EMP002",
                full_name="Priya Shah",
                email="priya.shah@example.test",
                job_title="Software Engineer",
                department="Engineering",
                country_code="IND",
                location="Bengaluru",
                manager_id=manager.id,
            )
        )
    seed_hr_data(session)
    session.commit()


def seed_hr_data(session: Session) -> None:
    grades = [
        Grade(code="G4", name="Professional", level=4),
        Grade(code="G6", name="Manager", level=6),
    ]
    for grade in grades:
        if session.exec(select(Grade).where(Grade.code == grade.code)).first() is None:
            session.add(grade)

    locations = [
        Location(code="GB-LON", name="London", country_code="GB", timezone="Europe/London"),
        Location(code="IN-BLR", name="Bengaluru", country_code="IND", timezone="Asia/Kolkata"),
    ]
    for location in locations:
        if session.exec(select(Location).where(Location.code == location.code)).first() is None:
            session.add(location)

    policies = [
        Policy(
            code="GLOBAL-SECURITY",
            title="Information Security",
            content="Protect company systems, data and credentials.",
            country_code=None,
            effective_from=date(2025, 1, 1),
            version=1,
        ),
        Policy(
            code="IN-HOLIDAY",
            title="India Holiday Policy",
            content="Follow the India holiday calendar and local leave approval process.",
            country_code="IND",
            effective_from=date(2025, 1, 1),
            version=2,
        ),
        Policy(
            code="GB-HOLIDAY",
            title="United Kingdom Holiday Policy",
            content="Follow the United Kingdom holiday calendar and local leave process.",
            country_code="GB",
            effective_from=date(2025, 1, 1),
            version=2,
        ),
    ]
    for policy in policies:
        if session.exec(select(Policy).where(Policy.code == policy.code)).first() is None:
            session.add(policy)

    holidays = [
        Holiday(country_code="IND", name="Republic Day", holiday_date=date(2026, 1, 26)),
        Holiday(country_code="IND", name="Independence Day", holiday_date=date(2026, 8, 15)),
        Holiday(country_code="GB", name="New Year's Day", holiday_date=date(2026, 1, 1)),
        Holiday(country_code="GB", name="Christmas Day", holiday_date=date(2026, 12, 25)),
    ]
    for holiday in holidays:
        existing = session.exec(
            select(Holiday).where(
                (Holiday.country_code == holiday.country_code)
                & (Holiday.holiday_date == holiday.holiday_date)
            )
        ).first()
        if existing is None:
            session.add(holiday)


def main() -> None:
    parser = argparse.ArgumentParser(description="Local EVABOT lab administration")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Apply Alembic migrations to the latest revision")
    commands.add_parser("adopt-db", help="Adopt a matching unversioned EVABOT database")
    commands.add_parser("seed", help="Insert synthetic employees without overwriting existing rows")
    token_parser = commands.add_parser(
        "token", help="Issue a local lab JWT; never expose as an API"
    )
    token_parser.add_argument("--employee-id", required=True)
    args = parser.parse_args()

    try:
        settings = get_settings()
        engine = get_engine()
        if args.command in {"init-db", "adopt-db"}:
            config = Config(str(Path(__file__).resolve().parent.parent / "alembic.ini"))
            with engine.begin() as connection:
                tables = set(inspect(connection).get_table_names())
                current = MigrationContext.configure(connection).get_current_revision()
                existing = tables & EVABOT_TABLES
                if args.command == "init-db" and current is None and existing:
                    parser.exit(
                        1,
                        "Existing unversioned EVABOT tables detected. "
                        "Follow the existing database adoption steps in README.md.\n",
                    )
                config.attributes["connection"] = connection
                if args.command == "adopt-db":
                    if (
                        current is not None
                        or existing not in ({"employees"}, EVABOT_TABLES)
                        or ScriptDirectory.from_config(config).get_heads() != [ADOPTION_HEAD]
                    ):
                        parser.exit(
                            1,
                            "Cannot adopt this database automatically. "
                            "Check its schema and migration state in README.md.\n",
                        )
                    expected = MetaData()
                    for table_name in sorted(existing):
                        SQLModel.metadata.tables[table_name].to_metadata(expected)
                        if "country_code" in expected.tables[table_name].c:
                            expected.tables[table_name].c.country_code.type = String(2)
                    context = MigrationContext.configure(
                        connection,
                        opts={
                            "compare_type": True,
                            "include_name": lambda name, type_, _parent_names: (
                                type_ != "table" or name in existing
                            ),
                        },
                    )
                    if compare_metadata(context, expected):
                        parser.exit(
                            1,
                            "Existing EVABOT tables do not match the migration baseline. "
                            "Review the schema before adopting it.\n",
                        )
                    revision = BASELINE_HEAD if existing == EVABOT_TABLES else "0001_employees"
                    command.stamp(config, revision)
                command.upgrade(config, "head")
            print("Database migrations applied.")
        else:
            with Session(engine) as session:
                if args.command == "seed":
                    seed_employees(session)
                    print("Synthetic employees seeded: EMP001 and EMP002.")
                else:
                    if EmployeeRepository(session).get_profile(args.employee_id) is None:
                        parser.exit(1, "Employee not found. Seed the database first.\n")
                    print(create_access_token(args.employee_id, settings))
    except ValidationError:
        parser.exit(1, "Invalid configuration. Check DATABASE_URL and JWT settings in .env.\n")
    except SQLAlchemyError as exc:
        logger.error("database_error exception_type=%s", type(exc).__name__)
        parser.exit(1, "Database operation failed. Check PostgreSQL and DATABASE_URL.\n")
    except CommandError as exc:
        logger.error("migration_error exception_type=%s", type(exc).__name__)
        parser.exit(1, "Database migration failed. Check the Alembic revision state.\n")
    finally:
        if get_engine.cache_info().currsize:
            get_engine().dispose()
            get_engine.cache_clear()


if __name__ == "__main__":
    main()
