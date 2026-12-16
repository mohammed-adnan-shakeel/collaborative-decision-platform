import os

from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.csrf import generate_csrf_token, verify_csrf_double_submit, verify_origin
from app.core.errors import AppError
from app.core.rate_limit import check_rate_limit
from app.core.proxy import get_client_ip
from app.core.security import (
    create_state_token,
    decode_state_token,
    generate_pkce_pair,
    hash_ip,
)
from app.db.session import get_session
from app.dependencies.auth import get_current_session, get_current_user
from app.models import ExternalIdentity, User, UserSession
from app.schemas.auth import (
    AuthMethodInfo,
    AuthMethodListResponse,
    LoginRequest,
    MessageResponse,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshResponse,
    RegisterRequest,
    RegisterResponse,
    ResendVerificationRequest,
    SessionInfo,
    SessionListResponse,
    UserResponse,
    VerifyEmailRequest,
)
from app.services import google_oidc
from app.services.audit import record_audit
from app.services.auth import AuthService
from app.services.turnstile import verify_turnstile

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    return get_client_ip(request)


def _set_auth_cookies(response: Response, refresh: str) -> None:
    s = get_settings()
    response.set_cookie(
        key=s.refresh_cookie_name, value=refresh, max_age=s.refresh_token_ttl_seconds,
        httponly=True, secure=s.cookie_secure, samesite="lax",
        path="/api/v1/auth", domain=s.cookie_domain,
    )
    response.set_cookie(
        key=s.csrf_cookie_name, value=generate_csrf_token(),
        max_age=s.refresh_token_ttl_seconds, httponly=False, secure=s.cookie_secure,
        samesite="lax", path="/", domain=s.cookie_domain,
    )


def _clear_auth_cookies(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(s.refresh_cookie_name, path="/api/v1/auth")
    response.delete_cookie(s.csrf_cookie_name, path="/")


# ---------- Registration ----------
@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(
    request: Request, payload: RegisterRequest, session: AsyncSession = Depends(get_session),
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"register:ip:{ip}", s.rate_limit_register)
    await verify_turnstile(payload.turnstile_token, ip)
    otp_for_test: str | None = None

    # Test-only: capture the OTP before hashing so E2E can verify
    if s.environment == "test" and os.getenv("CDAP_TEST_RETURN_OTP") == "true":
        svc = AuthService(session)
        # Monkey-patch _issue_verification_otp to capture OTP
        original = svc._issue_verification_otp
        async def wrapper(user):
            nonlocal otp_for_test
            from datetime import datetime, timedelta, timezone
            from sqlalchemy import update as sqla_update
            from app.core.security import generate_otp, hash_otp
            from app.models import EmailVerificationToken
            from app.services.email.service import otp_email_body, send_email_with_retry
            now = datetime.now(timezone.utc)
            await session.execute(
                sqla_update(EmailVerificationToken)
                .where(EmailVerificationToken.user_id == user.id,
                       EmailVerificationToken.consumed_at.is_(None))
                .values(consumed_at=now)
            )
            otp = generate_otp()
            otp_for_test = otp
            session.add(EmailVerificationToken(
                user_id=user.id, token_hash=hash_otp(otp),
                purpose="register",
                expires_at=now + timedelta(seconds=s.otp_ttl_seconds),
            ))
            await session.flush()
            body, html = otp_email_body(otp)
            await send_email_with_retry(user.email, "Your CDAP verification code", body, html)
        svc._issue_verification_otp = wrapper  # type: ignore[assignment]
        try:
            await svc.register(payload.email, payload.full_name, payload.password)
        except AppError as exc:
            if exc.code != "registration_failed":
                raise
    else:
        try:
            await AuthService(session).register(payload.email, payload.full_name, payload.password)
        except AppError as exc:
            if exc.code != "registration_failed":
                raise

    message = "If that email is available, a verification code has been sent."
    if otp_for_test:
        return RegisterResponse(message=message, test_otp=otp_for_test)  # type: ignore[call-arg]
    return RegisterResponse(message=message)


@router.post("/verify-email", response_model=MessageResponse)
async def verify_email(
    request: Request, payload: VerifyEmailRequest, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"otp:ip:{ip}", s.rate_limit_otp)
    await AuthService(session).verify_email_otp(payload.email, payload.otp)
    return MessageResponse(message="Email verified")


@router.post("/resend-verification", response_model=MessageResponse)
async def resend_verification(
    request: Request, payload: ResendVerificationRequest, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"otp:ip:{ip}", s.rate_limit_otp)
    await AuthService(session).resend_verification(payload.email)
    return MessageResponse(message="If that email is registered and unverified, a new code has been sent.")


# ---------- Login / Refresh / Logout ----------
@router.post("/login", response_model=RefreshResponse)
async def login(
    request: Request, response: Response, payload: LoginRequest,
    session: AsyncSession = Depends(get_session),
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"login:ip:{ip}", s.rate_limit_login)
    if payload.turnstile_token is not None or s.turnstile_login_required:
        await verify_turnstile(payload.turnstile_token, ip)
    user, _, access, refresh = await AuthService(session).login(
        payload.email, payload.password, request.headers.get("user-agent"), hash_ip(ip)
    )
    _set_auth_cookies(response, refresh)
    return RefreshResponse(
        access_token=access, user_id=str(user.id), expires_in=s.access_token_ttl_seconds,
    )


@router.post("/refresh", response_model=RefreshResponse)
async def refresh(
    request: Request, response: Response, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    verify_origin(request)
    verify_csrf_double_submit(request)
    ip = _client_ip(request)
    await check_rate_limit(session, f"refresh:ip:{ip}", s.rate_limit_refresh)
    refresh_token = request.cookies.get(s.refresh_cookie_name) or ""
    user, _, access, new_refresh = await AuthService(session).refresh(refresh_token)
    _set_auth_cookies(response, new_refresh)
    return RefreshResponse(
        access_token=access, user_id=str(user.id), expires_in=s.access_token_ttl_seconds,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request, response: Response, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    verify_origin(request)
    verify_csrf_double_submit(request)
    await AuthService(session).logout(request.cookies.get(s.refresh_cookie_name))
    _clear_auth_cookies(response)
    return MessageResponse(message="Logged out")


# ---------- Password reset ----------
@router.post("/password/forgot", response_model=MessageResponse)
async def forgot_password(
    request: Request, payload: PasswordResetRequest, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"pwreset:ip:{ip}", s.rate_limit_password_reset)
    await AuthService(session).request_password_reset(payload.email)
    return MessageResponse(message="If that email is registered, a reset token has been sent.")


@router.post("/password/reset", response_model=MessageResponse)
async def reset_password(
    request: Request, payload: PasswordResetConfirm, session: AsyncSession = Depends(get_session)
):
    s = get_settings()
    ip = _client_ip(request)
    await check_rate_limit(session, f"pwreset:ip:{ip}", s.rate_limit_password_reset)
    await AuthService(session).reset_password(payload.token, payload.new_password)
    return MessageResponse(message="Password reset")


# ---------- /me ----------
@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return UserResponse.from_user(user)


@router.get("/me/sessions", response_model=SessionListResponse)
async def list_sessions(
    ctx: tuple[User, UserSession] = Depends(get_current_session),
    session: AsyncSession = Depends(get_session),
):
    user, current = ctx
    result = await session.execute(
        select(UserSession).where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(timezone.utc),
        )
    )
    return SessionListResponse(
        sessions=[SessionInfo.from_model(s, is_current=(s.id == current.id)) for s in result.scalars()]
    )


@router.delete("/me/sessions/{session_id}", response_model=MessageResponse)
async def revoke_session(
    session_id: UUID, user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    target = (
        await session.execute(
            select(UserSession).where(
                UserSession.id == session_id, UserSession.user_id == user.id
            )
        )
    ).scalar_one_or_none()
    if not target:
        raise AppError("not_found", "Session not found", status_code=404)
    target.revoked_at = datetime.now(timezone.utc)
    await record_audit(
        session, entity_type="user_session", entity_id=target.id,
        actor_id=user.id, action="session_revoked",
    )
    await session.commit()
    return MessageResponse(message="Session revoked")


@router.delete("/me/sessions", response_model=MessageResponse)
async def revoke_all_sessions(
    ctx: tuple[User, UserSession] = Depends(get_current_session),
    session: AsyncSession = Depends(get_session),
):
    user, current = ctx
    await session.execute(
        update(UserSession)
        .where(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
            UserSession.id != current.id,
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )
    await record_audit(
        session, entity_type="user", entity_id=user.id, actor_id=user.id, action="all_sessions_revoked"
    )
    await session.commit()
    return MessageResponse(message="All other sessions revoked")


@router.get("/me/auth-methods", response_model=AuthMethodListResponse)
async def list_auth_methods(
    user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    methods: list[AuthMethodInfo] = []
    if user.password_hash:
        methods.append(AuthMethodInfo(provider="password", created_at=user.created_at))
    identities = (
        await session.execute(select(ExternalIdentity).where(ExternalIdentity.user_id == user.id))
    ).scalars()
    for ident in identities:
        methods.append(AuthMethodInfo(provider=ident.provider, created_at=ident.created_at))
    return AuthMethodListResponse(methods=methods)


@router.delete("/me/auth-methods/{provider}", response_model=MessageResponse)
async def remove_auth_method(
    provider: str, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)
):
    # Count usable methods after removal
    other_identities = (
        await session.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.user_id == user.id,
                ExternalIdentity.provider != provider,
            )
        )
    ).scalars().all()
    remaining = (1 if (user.password_hash and provider != "password") else 0) + len(other_identities)
    if provider == "password":
        if not user.password_hash:
            raise AppError("not_found", "Password not set", status_code=404)
        if remaining == 0:
            raise AppError("last_auth_method", "Cannot remove the last authentication method", status_code=400)
        user.password_hash = None
    elif provider == "google":
        ident = (
            await session.execute(
                select(ExternalIdentity).where(
                    ExternalIdentity.user_id == user.id, ExternalIdentity.provider == "google"
                )
            )
        ).scalar_one_or_none()
        if not ident:
            raise AppError("not_found", "Google account not linked", status_code=404)
        if remaining == 0:
            raise AppError("last_auth_method", "Cannot remove the last authentication method", status_code=400)
        await session.delete(ident)
    else:
        raise AppError("not_found", "Unknown provider", status_code=404)
    await record_audit(
        session, entity_type="user", entity_id=user.id, actor_id=user.id,
        action=f"auth_method_removed:{provider}",
    )
    await session.commit()
    return MessageResponse(message="Authentication method removed")


# ---------- Google OIDC ----------
@router.get("/google/start")
async def google_start(mode: str = "login"):
    s = get_settings()
    if not s.google_enabled:
        raise AppError("oauth_disabled", "Google authentication is disabled", status_code=400)
    verifier, challenge = generate_pkce_pair()
    state_payload = {"mode": mode, "nonce": verifier[:16], "cv": verifier}
    state_token = create_state_token(state_payload)
    url = google_oidc.build_auth_url(state_token, challenge)
    response = RedirectResponse(url=url, status_code=302)
    response.set_cookie(
        key="cdap_oauth_state", value=state_token, max_age=600,
        httponly=True, secure=s.cookie_secure, samesite="lax", path="/api/v1/auth",
        domain=s.cookie_domain,
    )
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request, response: Response, code: str, state: str,
    session: AsyncSession = Depends(get_session),
):
    s = get_settings()
    cookie_state = request.cookies.get("cdap_oauth_state")
    if not cookie_state or cookie_state != state:
        raise AppError("oauth_state_invalid", "Invalid OAuth state", status_code=400)
    decoded = decode_state_token(state)
    if not decoded:
        raise AppError("oauth_state_invalid", "Invalid OAuth state", status_code=400)
    tokens = await google_oidc.exchange_code(code, decoded["cv"])
    claims = await google_oidc.validate_id_token(tokens["id_token"])
    sub = claims.get("sub")
    email = (claims.get("email") or "").strip().lower()
    if not sub or not email:
        raise AppError("oauth_invalid", "Invalid ID token claims", status_code=400)

    # Lookup by external identity first
    ident = (
        await session.execute(
            select(ExternalIdentity).where(
                ExternalIdentity.provider == "google", ExternalIdentity.provider_subject == sub
            )
        )
    ).scalar_one_or_none()

    if decoded.get("mode") == "link":
        # Requires authenticated session
        user, _ = await get_current_session(
            authorization=request.headers.get("authorization"), session=session
        )
        if ident and ident.user_id != user.id:
            raise AppError("oauth_conflict", "Google account already linked to another user", status_code=409)
        if ident and ident.user_id == user.id:
            raise AppError("already_linked", "Google account already linked", status_code=400)
        session.add(
            ExternalIdentity(
                user_id=user.id, provider="google", provider_subject=sub, email_at_provider=email
            )
        )
        await record_audit(
            session, entity_type="user", entity_id=user.id, actor_id=user.id, action="google_linked"
        )
        await session.commit()
        return RedirectResponse(url=f"{s.frontend_origin}/settings/auth-methods?linked=ok", status_code=302)

    # Login flow
    if ident:
        user = (await session.execute(select(User).where(User.id == ident.user_id))).scalar_one()
        if user.status != "active":
            raise AppError("account_disabled", "Account disabled", status_code=403)
    else:
        # No auto-merge: if email matches an existing user, require linking separately
        existing = (
            await session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none() if False else None
        # (Explicit check to prevent silent merge)
        from sqlalchemy import func as _func
        existing = (
            await session.execute(select(User).where(_func.lower(User.email) == email))
        ).scalar_one_or_none()
        if existing:
            raise AppError(
                "account_exists", "An account with this email exists. Sign in first to link.",
                status_code=409,
            )
        user = User(email=email, full_name=(claims.get("name") or email), is_email_verified=True,
                    verified_at=datetime.now(timezone.utc))
        session.add(user)
        await session.flush()
        session.add(
            ExternalIdentity(
                user_id=user.id, provider="google", provider_subject=sub, email_at_provider=email
            )
        )
        await record_audit(
            session, entity_type="user", entity_id=user.id, actor_id=user.id, action="registered_google"
        )

    refresh, sess = await AuthService(session)._create_session(
        user, request.headers.get("user-agent"), hash_ip(_client_ip(request))
    )
    await record_audit(
        session, entity_type="user_session", entity_id=sess.id,
        actor_id=user.id, action="login_google",
    )
    await session.commit()
    redirect = RedirectResponse(url=f"{s.frontend_origin}/auth/complete", status_code=302)
    _set_auth_cookies(redirect, refresh)
    return redirect