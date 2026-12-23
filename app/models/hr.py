from datetime import date

from sqlmodel import Field, SQLModel


class Grade(SQLModel, table=True):
    __tablename__ = "grades"

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=32)
    name: str = Field(max_length=100)
    level: int = Field(ge=1)


class Location(SQLModel, table=True):
    __tablename__ = "locations"

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=32)
    name: str = Field(max_length=100)
    country_code: str = Field(index=True, max_length=3)
    timezone: str = Field(max_length=64)


class Policy(SQLModel, table=True):
    __tablename__ = "policies"

    id: int | None = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=32)
    title: str = Field(max_length=200)
    content: str = Field()
    country_code: str | None = Field(default=None, index=True, max_length=3)
    effective_from: date
    effective_to: date | None = Field(default=None)
    version: int = Field(default=1, ge=1)


class Holiday(SQLModel, table=True):
    __tablename__ = "holidays"

    id: int | None = Field(default=None, primary_key=True)
    country_code: str = Field(index=True, max_length=3)
    name: str = Field(max_length=100)
    holiday_date: date = Field(index=True)
    is_optional: bool = Field(default=False)
