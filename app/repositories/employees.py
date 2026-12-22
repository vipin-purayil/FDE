from sqlalchemy.orm import aliased
from sqlmodel import Session, select

from app.models.employee import Employee


class EmployeeRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get_profile(self, employee_id: str) -> tuple[Employee, str | None] | None:
        manager = aliased(Employee)
        statement = (
            select(Employee, manager.full_name)
            .outerjoin(manager, Employee.manager_id == manager.id)
            .where(Employee.employee_id == employee_id)
        )
        row = self.session.exec(statement).first()
        if row is None:
            return None
        employee, manager_name = row
        return employee, manager_name
