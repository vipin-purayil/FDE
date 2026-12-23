from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class DevTokenRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_id: str = Field(min_length=1, max_length=32, pattern=r"^\S+$")


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
