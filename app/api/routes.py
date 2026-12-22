from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlmodel import select

from app.core.security import CurrentEmployeeDep
from app.db import SessionDep
from app.repositories.employees import EmployeeRepository
from app.schemas.profile import EmployeeProfile, ProfileQuery
from app.services.profiles import ProfileService

router = APIRouter()


def get_profile_service(session: SessionDep) -> ProfileService:
    return ProfileService(EmployeeRepository(session))


ProfileServiceDep = Annotated[ProfileService, Depends(get_profile_service)]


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
