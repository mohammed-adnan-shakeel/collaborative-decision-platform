
from pydantic import BaseModel

from app.schemas.decision import DecisionInfo


class SearchResponse(BaseModel):
    query: str
    decisions: list[DecisionInfo]
    total: int
    limit: int
    offset: int