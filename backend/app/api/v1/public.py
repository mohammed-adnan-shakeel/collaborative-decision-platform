from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_session
from app.schemas.public import PublicDecisionInfo
from app.services import public_share as pub_svc

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/decisions/{public_slug}", response_model=PublicDecisionInfo)
async def get_public_decision(
    public_slug: str,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    decision, org, author, successor, tags = await pub_svc.get_public_decision(session, public_slug)
    # Cache policy: no-store at API level. Revocation is immediate because
    # the query filters on is_public=true; any CDN must revalidate per this header.
    response.headers["Cache-Control"] = "no-store"
    return PublicDecisionInfo.from_parts(decision, org, author, successor, tags)