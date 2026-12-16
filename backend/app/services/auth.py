import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    generate_otp,
    generate_refresh_token,
    hash_opaque_token,
    hash_otp,
    hash_password_async,
    hash_refresh_token,
    verify_otp,
    verify_password_async,
)
from app.models import EmailVerificationToken, PasswordResetToken, User, UserSession
from app.services.audit import record_audit
from app.services.email.service import (
    otp_email_body,
    password_reset_email_body,
    send_email_with_retry,
)

logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ---------- Registration ----------
    async def register(self, email: str, full_name: str, password: str) -> User:
        email = email.strip().lower()
        existing = (
            await self.session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none()
        if existing:
            raise AppError("registration_failed", "Registration failed", status_code=400)
        user = User(
            email=email,
            full_name=full_name.strip(),
            password_hash=await hash_password_async(password),
        )
        self.session.add(user)
        try:
            await self.session.flush()
        except IntegrityError:
            await self.session.rollback()
            raise AppError("registration_failed", "Registration failed", status_code=400)
        await record_audit(
            self.session, entity_type="user", entity_id=user.id, actor_id=user.id, action="registered"
        )
        await self._issue_verification_otp(user)
        await self.session.commit()
        return user

    async def _issue_verification_otp(self, user: User) -> None:
        now = datetime.now(timezone.utc)
        await self.session.execute(
            update(EmailVerificationToken)
            .where(
                EmailVerificationToken.user_id == user.id,
                EmailVerificationToken.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        otp = generate_otp()
        self.session.add(
            EmailVerificationToken(
                user_id=user.id,
                token_hash=hash_otp(otp),
                purpose="register",
                expires_at=now + timedelta(seconds=get_settings().otp_ttl_seconds),
            )
        )
        await self.session.flush()
        text, html = otp_email_body(otp)
        await send_email_with_retry(user.email, "Your CDAP verification code", text, html)

    async def verify_email_otp(self, email: str, otp: str) -> User:
        email = email.strip().lower()
        user = (
            await self.session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none()
        if not user:
            raise AppError("invalid_otp", "Invalid verification code", status_code=400)
        if user.is_email_verified:
            raise AppError("already_verified", "Email already verified", status_code=400)
        token = (
            await self.session.execute(
                select(EmailVerificationToken)
                .where(
                    EmailVerificationToken.user_id == user.id,
                    EmailVerificationToken.consumed_at.is_(None),
                )
                .order_by(EmailVerificationToken.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if not token:
            raise AppError("no_active_otp", "No active verification code", status_code=400)
        now = datetime.now(timezone.utc)
        if token.expires_at < now:
            raise AppError("otp_expired", "Verification code expired", status_code=400)
        if token.attempts >= get_settings().otp_max_attempts:
            raise AppError("otp_locked", "Too many attempts. Request a new code.", status_code=429)
        if not verify_otp(otp, token.token_hash):
            token.attempts += 1
            await self.session.commit()
            raise AppError("invalid_otp", "Invalid verification code", status_code=400)
        token.consumed_at = now
        user.is_email_verified = True
        user.verified_at = now
        await record_audit(
            self.session, entity_type="user", entity_id=user.id, actor_id=user.id, action="email_verified"
        )
        await self.session.commit()
        return user

    async def resend_verification(self, email: str) -> None:
        email = email.strip().lower()
        user = (
            await self.session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none()
        if not user or user.is_email_verified:
            return  # enumeration-resistant
        await self._issue_verification_otp(user)
        await self.session.commit()

    # ---------- Login / Session ----------
    async def login(
        self, email: str, password: str, user_agent: str | None, ip_hash: str | None
    ) -> tuple[User, UserSession, str, str]:
        email = email.strip().lower()
        user = (
            await self.session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none()
        if not user or not user.password_hash or user.status != "active":
            raise AppError("invalid_credentials", "Invalid email or password", status_code=401)
        if not await verify_password_async(password, user.password_hash):
            await record_audit(
                self.session, entity_type="user", entity_id=user.id, action="login_failed", ip_hash=ip_hash
            )
            await self.session.commit()
            raise AppError("invalid_credentials", "Invalid email or password", status_code=401)
        if not user.is_email_verified:
            raise AppError("email_not_verified", "Email not verified", status_code=403)
        refresh, sess = await self._create_session(user, user_agent, ip_hash)
        await record_audit(
            self.session, entity_type="user_session", entity_id=sess.id,
            actor_id=user.id, action="login", ip_hash=ip_hash,
        )
        await self.session.commit()
        access = create_access_token(str(user.id), str(sess.id))
        return user, sess, access, refresh

    async def _create_session(
        self, user: User, user_agent: str | None, ip_hash: str | None
    ) -> tuple[str, UserSession]:
        now = datetime.now(timezone.utc)
        refresh = generate_refresh_token()
        sess = UserSession(
            user_id=user.id,
            session_family_id=uuid.uuid4(),
            refresh_token_hash=hash_refresh_token(refresh),
            user_agent=(user_agent or "")[:500] or None,
            ip_hash=ip_hash,
            expires_at=now + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
        )
        self.session.add(sess)
        await self.session.flush()
        return refresh, sess

    async def refresh(self, refresh_token: str) -> tuple[User, UserSession, str, str]:
        if not refresh_token:
            raise AppError("no_refresh", "No refresh token", status_code=401)
        token_hash = hash_refresh_token(refresh_token)
        sess = (
            await self.session.execute(
                select(UserSession).where(UserSession.refresh_token_hash == token_hash)
            )
        ).scalar_one_or_none()
        if not sess:
            raise AppError("invalid_refresh", "Invalid refresh token", status_code=401)
        now = datetime.now(timezone.utc)
        if sess.revoked_at or sess.expires_at < now:
            raise AppError("session_expired", "Session expired", status_code=401)
        if sess.replaced_by_session_id is not None:
            # Reuse detection → revoke entire session family
            await self.session.execute(
                update(UserSession)
                .where(UserSession.session_family_id == sess.session_family_id,
                       UserSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            await record_audit(
                self.session, entity_type="user_session", entity_id=sess.id,
                actor_id=sess.user_id, action="refresh_reuse_detected",
            )
            await self.session.commit()
            raise AppError("refresh_reuse", "Refresh token reuse detected", status_code=401)
        user = (
            await self.session.execute(select(User).where(User.id == sess.user_id))
        ).scalar_one()
        if user.status != "active":
            raise AppError("account_disabled", "Account disabled", status_code=403)
        new_refresh = generate_refresh_token()
        new_sess = UserSession(
            user_id=sess.user_id,
            session_family_id=sess.session_family_id,
            refresh_token_hash=hash_refresh_token(new_refresh),
            user_agent=sess.user_agent,
            ip_hash=sess.ip_hash,
            expires_at=now + timedelta(seconds=get_settings().refresh_token_ttl_seconds),
        )
        self.session.add(new_sess)
        await self.session.flush()
        sess.replaced_by_session_id = new_sess.id
        sess.last_used_at = now
        await self.session.commit()
        access = create_access_token(str(user.id), str(new_sess.id))
        return user, new_sess, access, new_refresh

    async def logout(self, refresh_token: str | None) -> None:
        if not refresh_token:
            return
        sess = (
            await self.session.execute(
                select(UserSession).where(
                    UserSession.refresh_token_hash == hash_refresh_token(refresh_token)
                )
            )
        ).scalar_one_or_none()
        if not sess:
            return
        sess.revoked_at = datetime.now(timezone.utc)
        await record_audit(
            self.session, entity_type="user_session", entity_id=sess.id,
            actor_id=sess.user_id, action="logout",
        )
        await self.session.commit()

    # ---------- Password reset ----------
    async def request_password_reset(self, email: str) -> None:
        email = email.strip().lower()
        user = (
            await self.session.execute(select(User).where(func.lower(User.email) == email))
        ).scalar_one_or_none()
        if not user:
            return
        now = datetime.now(timezone.utc)
        await self.session.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.consumed_at.is_(None))
            .values(consumed_at=now)
        )
        token = generate_opaque_token(32)
        self.session.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_opaque_token(token),
                purpose="reset",
                expires_at=now + timedelta(seconds=get_settings().password_reset_ttl_seconds),
            )
        )
        await record_audit(
            self.session, entity_type="user", entity_id=user.id, actor_id=user.id,
            action="password_reset_requested",
        )
        await self.session.commit()
        text, html = password_reset_email_body(token)
        await send_email_with_retry(user.email, "Reset your CDAP password", text, html)

    async def reset_password(self, token: str, new_password: str) -> None:
        prt = (
            await self.session.execute(
                select(PasswordResetToken).where(
                    PasswordResetToken.token_hash == hash_opaque_token(token)
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(timezone.utc)
        if not prt or prt.consumed_at:
            raise AppError("invalid_token", "Invalid or expired reset token", status_code=400)
        if prt.expires_at < now:
            raise AppError("token_expired", "Reset token expired", status_code=400)
        user = (await self.session.execute(select(User).where(User.id == prt.user_id))).scalar_one()
        if user.password_hash and await verify_password_async(new_password, user.password_hash):
            raise AppError("password_reuse", "Password cannot be reused", status_code=400)
        user.password_hash = await hash_password_async(new_password)
        prt.consumed_at = now
        await self.session.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await record_audit(
            self.session, entity_type="user", entity_id=user.id, actor_id=user.id,
            action="password_reset_completed",
        )
        await self.session.commit()