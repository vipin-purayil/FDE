from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlmodel import select

from app.core.config import Settings
from app.core.security import CurrentEmployeeDep, SettingsDep, create_access_token
from app.db import SessionDep
from app.repositories.employees import EmployeeRepository
from app.repositories.hr import HRRepository
from app.schemas.auth import DevTokenRequest, TokenResponse
from app.schemas.hr import (
    PaginatedHolidays,
    PaginatedPolicies,
    PaginationQuery,
)
from app.schemas.profile import EmployeeProfile, ProfileQuery
from app.services.hr import HRService
from app.services.profiles import ProfileNotFoundError, ProfileService

router = APIRouter()


def get_profile_service(session: SessionDep) -> ProfileService:
    return ProfileService(EmployeeRepository(session))


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


def get_hr_service(session: SessionDep) -> HRService:
    return HRService(HRRepository(session))


HRServiceDep = Annotated[HRService, Depends(get_hr_service)]


def require_dev_tokens(settings: SettingsDep) -> Settings:
    if not settings.enable_dev_token_endpoint:
        raise HTTPException(status_code=404, detail="Not Found")
    return settings


DevTokenSettingsDep = Annotated[Settings, Depends(require_dev_tokens)]


@router.post(
    "/dev/token",
    tags=["Development only"],
    summary="Generate a local development token",
    description=(
        "Requires ENABLE_DEV_TOKEN_ENDPOINT=true. This is not employee authentication: "
        "any caller can impersonate an existing employee. Never enable on a deployed server."
    ),
)
def generate_dev_token(
    settings: DevTokenSettingsDep,
    body: DevTokenRequest,
    service: ProfileServiceDep,
) -> TokenResponse:
    service.get_own_profile(body.employee_id)
    return TokenResponse(
        access_token=create_access_token(body.employee_id, settings),
        expires_in=settings.token_expire_minutes * 60,
    )


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    database: Literal["ok"] = "ok"


@router.get("/", tags=["General"])
def home() -> dict[str, str]:
    return {"message": "Welcome to FastAPI"}


@router.get("/health", tags=["Health"])
def health(session: SessionDep) -> HealthResponse:
    session.exec(select(1)).one()
    return HealthResponse()


@router.get("/me/profile", tags=["Profile"])
def read_own_profile(
    employee_id: CurrentEmployeeDep,
    service: ProfileServiceDep,
    _query: Annotated[ProfileQuery, Query()],
) -> EmployeeProfile:
    return service.get_own_profile(employee_id)


@router.get("/policies", tags=["Policies"])
def list_policies(
    employee_id: CurrentEmployeeDep,
    session: SessionDep,
    service: HRServiceDep,
    pagination: Annotated[PaginationQuery, Query()],
) -> PaginatedPolicies:
    profile = EmployeeRepository(session).get_profile(employee_id)
    if profile is None:
        raise ProfileNotFoundError
    employee, _manager_name = profile
    return service.list_policies(employee.country_code, pagination.limit, pagination.offset)


@router.get("/holidays", tags=["Holidays"])
def list_holidays(
    employee_id: CurrentEmployeeDep,
    session: SessionDep,
    service: HRServiceDep,
    pagination: Annotated[PaginationQuery, Query()],
) -> PaginatedHolidays:
    profile = EmployeeRepository(session).get_profile(employee_id)
    if profile is None:
        raise ProfileNotFoundError
    employee, _manager_name = profile
    return service.list_holidays(
        employee.country_code,
        pagination.limit,
        pagination.offset,
        pagination.year,
    )
