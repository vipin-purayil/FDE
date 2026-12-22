from app.repositories.employees import EmployeeRepository
from app.schemas.profile import EmployeeProfile


class ProfileNotFoundError(Exception):
    pass


class ProfileService:
    def __init__(self, repository: EmployeeRepository) -> None:
        self.repository = repository

    def get_own_profile(self, employee_id: str) -> EmployeeProfile:
        result = self.repository.get_profile(employee_id)
        if result is None:
            raise ProfileNotFoundError
        employee, manager_name = result
        return EmployeeProfile(
            employee_id=employee.employee_id,
            full_name=employee.full_name,
            email=employee.email,
            job_title=employee.job_title,
            department=employee.department,
            country_code=employee.country_code,
            location=employee.location,
            reporting_manager=manager_name,
        )
