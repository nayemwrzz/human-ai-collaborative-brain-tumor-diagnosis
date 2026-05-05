from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    email: EmailStr
    full_name: str = Field(serialization_alias="fullName")
    role: str


class UserInternal(BaseModel):
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    status: str
