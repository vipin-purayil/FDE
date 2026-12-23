from sqlmodel import Field, SQLModel


class Employee(SQLModel, table=True):
    __tablename__ = "employees"

    id: int | None = Field(default=None, primary_key=True)
    employee_id: str = Field(unique=True, index=True, max_length=32)
    full_name: str = Field(max_length=100)
    email: str = Field(max_length=254)
    job_title: str = Field(max_length=100)
    department: str = Field(max_length=100)
    country_code: str = Field(max_length=3)
    location: str = Field(max_length=100)
    manager_id: int | None = Field(default=None, foreign_key="employees.id")
