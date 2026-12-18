from fastapi import APIRouter

from app.api.v1 import (
    audit,
    auth,
    comments,
    decisions,
    domains,
    health,
    invitations,
    members,
    organizations,
    public,
    reviews,
    search,
    test_helpers,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(members.router)
api_router.include_router(invitations.router)
api_router.include_router(domains.router)
api_router.include_router(decisions.router)
api_router.include_router(reviews.router)
api_router.include_router(audit.router)
api_router.include_router(comments.router)
api_router.include_router(search.router)
api_router.include_router(public.router)
api_router.include_router(test_helpers.router)
