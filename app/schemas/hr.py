from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class PaginationQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)
    year: int | None = Field(default=None, ge=2000, le=2100)


class PolicySchema(BaseModel):
    code: str
    title: str
    content: str
    country_code: str | None
    effective_from: date
    effective_to: date | None
    version: int


class HolidaySchema(BaseModel):
    country_code: str
    name: str
    date: date
    is_optional: bool


class PaginatedPolicies(BaseModel):
    items: list[PolicySchema]
    total: int
    limit: int
    offset: int


class PaginatedHolidays(BaseModel):
    items: list[HolidaySchema]
    total: int
    limit: int
    offset: int
