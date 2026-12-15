from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class MemberInfo(BaseModel):
    user_id: UUID
    email: str
    full_name: str
    role: str
    status: str
    joined_at: datetime

    @classmethod
    def from_row(cls, member, user) -> "MemberInfo":
        return cls(
            user_id=user.id, email=user.email, full_name=user.full_name,
            role=member.role, status=member.status, joined_at=member.joined_at,
        )


class MemberListResponse(BaseModel):
    members: list[MemberInfo]


class RoleChangeRequest(BaseModel):
    role: str = Field(pattern=r"^(owner|reviewer|member|viewer)$")