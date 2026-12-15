from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.decision import DecisionInfo


class SearchResponse(BaseModel):
    query: str
    decisions: list[DecisionInfo]
    total: int
    limit: int
    offset: int