import argparse
import logging

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, SQLModel, select

from app.core.config import get_settings
from app.core.security import create_access_token
from app.db import get_engine
from app.models.employee import Employee
from app.repositories.employees import EmployeeRepository

logger = logging.getLogger("evabot")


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
                country_code="IN",
                location="Bengaluru",
                manager_id=manager.id,
            )
        )
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local EVABOT lab administration")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("init-db", help="Create missing tables; not a schema migration tool")
    commands.add_parser("seed", help="Insert synthetic employees without overwriting existing rows")
    token_parser = commands.add_parser(
        "token", help="Issue a local lab JWT; never expose as an API"
    )
    token_parser.add_argument("--employee-id", required=True)
    args = parser.parse_args()

    try:
        settings = get_settings()
        engine = get_engine()
        if args.command == "init-db":
            SQLModel.metadata.create_all(engine)
            print("Database tables created.")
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
    finally:
        if get_engine.cache_info().currsize:
            get_engine().dispose()
            get_engine.cache_clear()


if __name__ == "__main__":
    main()
