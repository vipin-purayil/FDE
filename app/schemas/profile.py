from pydantic import BaseModel, ConfigDict


class ProfileQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EmployeeProfile(BaseModel):
    employee_id: str
    full_name: str
    email: str
    job_title: str
    department: str
    country_code: str
    location: str
    reporting_manager: str | None
