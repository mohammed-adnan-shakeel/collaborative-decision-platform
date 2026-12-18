import logging
from urllib.parse import urlencode

import httpx
from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.errors import AppError

logger = logging.getLogger(__name__)
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"


def build_auth_url(state: str, code_challenge: str) -> str:
    s = get_settings()
    params = {
        "client_id": s.google_client_id,
        "redirect_uri": s.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_code(code: str, code_verifier: str) -> dict:
    s = get_settings()
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": s.google_client_id,
                "client_secret": s.google_client_secret,
                "redirect_uri": s.google_redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
        )
    if resp.status_code != 200:
        raise AppError("oauth_failed", "Google authentication failed", status_code=400)
    return resp.json()


async def validate_id_token(id_token: str, access_token: str | None = None) -> dict:
    s = get_settings()
    async with httpx.AsyncClient(timeout=10.0) as client:
        jwks = (await client.get(GOOGLE_JWKS_URL)).json()
    try:
        header = jwt.get_unverified_header(id_token)
    except JWTError as exc:
        raise AppError("oauth_invalid", "Invalid ID token", status_code=400) from exc
    kid = header.get("kid")
    key = next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)
    if not key:
        raise AppError("oauth_invalid", "Unknown signing key", status_code=400)
    try:
        claims = jwt.decode(
            id_token, key, algorithms=["RS256"],
            audience=s.google_client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            access_token=access_token,
        )
    except JWTError as exc:
        raise AppError("oauth_invalid", f"Token validation failed: {exc}", status_code=400) from exc
    if not claims.get("email_verified"):
        raise AppError("email_not_verified", "Google email not verified", status_code=400)
    return claims