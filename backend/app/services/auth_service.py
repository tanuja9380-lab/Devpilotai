"""Authentication, session management, password reset, and user settings service."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.database.base import new_uuid, utcnow
from app.models.user import PasswordResetToken, User, UserSession, UserSettings
from app.schemas.auth import (
    LoginRequest,
    PasswordResetConfirm,
    PasswordResetRequestResponse,
    RegisterRequest,
    TokenResponse,
    UserResponse,
    UserSettingsResponse,
    UserSettingsUpdate,
    UserUpdateRequest,
)
from app.services.audit_service import record_audit_log


async def register_user(
    db: AsyncSession,
    payload: RegisterRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    """Register a new user account, create default settings, and issue tokens."""
    existing = await db.execute(
        select(User).where(
            or_(User.email == payload.email.lower(), User.username == payload.username)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        )

    user = User(
        id=new_uuid(),
        email=payload.email.lower(),
        username=payload.username,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role="developer",
        is_active=True,
        is_verified=False,
        last_login_at=utcnow(),
    )
    db.add(user)
    await db.flush()

    user_settings = UserSettings(user_id=user.id)
    db.add(user_settings)
    await db.commit()
    await db.refresh(user)

    tokens = await _issue_session_tokens(db, user, ip_address=ip_address, user_agent=user_agent)
    await record_audit_log(
        db,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=ip_address,
    )
    return tokens


async def login_user(
    db: AsyncSession,
    payload: LoginRequest,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    """Authenticate user by email or username and issue access/refresh tokens."""
    identifier = payload.email_or_username.strip()
    result = await db.execute(
        select(User).where(
            or_(User.email == identifier.lower(), User.username == identifier)
        )
    )
    user = result.scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        await record_audit_log(
            db,
            action="auth.login_failed",
            resource_type="user",
            resource_id=user.id if user else None,
            user_id=user.id if user else None,
            status="failure",
            ip_address=ip_address,
            details=f"identifier={identifier}",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email/username or password.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is disabled.",
        )

    user.last_login_at = utcnow()
    await db.commit()
    await db.refresh(user)

    tokens = await _issue_session_tokens(db, user, ip_address=ip_address, user_agent=user_agent)
    await record_audit_log(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        user_id=user.id,
        ip_address=ip_address,
    )
    return tokens


async def refresh_session(
    db: AsyncSession,
    refresh_token: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    """Validate and rotate an active refresh token."""
    try:
        payload = jwt.decode(
            refresh_token,
            get_settings().secret_key,
            algorithms=["HS256"],
        )
        if payload.get("type") != "refresh":
            raise jwt.InvalidTokenError("Invalid token type.")
        session_id = payload.get("sid")
        user_id = payload.get("sub")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token.",
        ) from exc

    token_digest = hash_token(refresh_token)
    res = await db.execute(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == user_id,
            UserSession.refresh_token_hash == token_digest,
        )
    )
    session = res.scalar_one_or_none()
    if not session or session.is_revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been revoked or does not exist.",
        )
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utcnow():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session expired.",
        )

    user_res = await db.execute(select(User).where(User.id == user_id))
    user = user_res.scalar_one_or_none()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User unavailable.")

    session.is_revoked = True
    await db.commit()
    return await _issue_session_tokens(db, user, ip_address=ip_address, user_agent=user_agent)


async def logout_user(db: AsyncSession, user: User, refresh_token: str | None = None) -> None:
    """Revoke provided refresh session (or all active sessions for user if omitted)."""
    if refresh_token:
        digest = hash_token(refresh_token)
        res = await db.execute(
            select(UserSession).where(
                UserSession.user_id == user.id,
                UserSession.refresh_token_hash == digest,
            )
        )
        session = res.scalar_one_or_none()
        if session:
            session.is_revoked = True
    else:
        res = await db.execute(
            select(UserSession).where(UserSession.user_id == user.id, UserSession.is_revoked.is_(False))
        )
        for session in res.scalars().all():
            session.is_revoked = True
    await db.commit()
    await record_audit_log(
        db, action="auth.logout", resource_type="user", resource_id=user.id, user_id=user.id
    )


async def request_password_reset(db: AsyncSession, email: str) -> PasswordResetRequestResponse:
    """Create a password reset token without leaking account existence."""
    settings = get_settings()
    res = await db.execute(select(User).where(User.email == email.lower()))
    user = res.scalar_one_or_none()

    dev_token: str | None = None
    if user:
        raw_token = generate_secure_token(32)
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_expire_minutes),
        )
        db.add(reset_entry)
        await db.commit()
        if settings.environment != "production":
            dev_token = raw_token

    return PasswordResetRequestResponse(
        message="If an account matches that email, password reset instructions have been generated.",
        dev_reset_token=dev_token,
    )


async def confirm_password_reset(db: AsyncSession, payload: PasswordResetConfirm) -> None:
    """Validate reset token, update password hash, and revoke existing sessions."""
    digest = hash_token(payload.token)
    res = await db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == digest))
    entry = res.scalar_one_or_none()
    if not entry or entry.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")

    expires_at = entry.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < utcnow():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user_res = await db.execute(select(User).where(User.id == entry.user_id))
    user = user_res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    entry.used_at = utcnow()

    sess_res = await db.execute(select(UserSession).where(UserSession.user_id == user.id))
    for sess in sess_res.scalars().all():
        sess.is_revoked = True

    await db.commit()
    await record_audit_log(
        db, action="auth.password_reset", resource_type="user", resource_id=user.id, user_id=user.id
    )


async def update_user_profile(db: AsyncSession, user: User, payload: UserUpdateRequest) -> UserResponse:
    if payload.full_name is not None:
        user.full_name = payload.full_name.strip() or None
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


async def get_or_create_settings(db: AsyncSession, user: User) -> UserSettingsResponse:
    app_settings = get_settings()
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = res.scalar_one_or_none()
    if not cfg:
        cfg = UserSettings(user_id=user.id)
        db.add(cfg)
        await db.commit()
        await db.refresh(cfg)

    return UserSettingsResponse(
        theme=cfg.theme,
        preferred_ai_provider=cfg.preferred_ai_provider,
        preferred_model=cfg.preferred_model,
        email_notifications=cfg.email_notifications,
        auto_run_static_analysis=cfg.auto_run_static_analysis,
        ai_configured=app_settings.is_ai_configured,
        github_oauth_configured=app_settings.is_github_oauth_configured,
    )


async def update_user_settings(
    db: AsyncSession, user: User, payload: UserSettingsUpdate
) -> UserSettingsResponse:
    res = await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))
    cfg = res.scalar_one_or_none()
    if not cfg:
        cfg = UserSettings(user_id=user.id)
        db.add(cfg)

    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(cfg, field, value)

    await db.commit()
    return await get_or_create_settings(db, user)


async def _issue_session_tokens(
    db: AsyncSession,
    user: User,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> TokenResponse:
    settings = get_settings()
    session_id = new_uuid()
    refresh_token, expires_at = create_refresh_token(subject=user.id, session_id=session_id)
    session = UserSession(
        id=session_id,
        user_id=user.id,
        refresh_token_hash=hash_token(refresh_token),
        ip_address=ip_address,
        user_agent=user_agent[:255] if user_agent else None,
        expires_at=expires_at,
        is_revoked=False,
    )
    db.add(session)
    await db.commit()

    access_token = create_access_token(subject=user.id, role=user.role)
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.access_token_expire_minutes * 60,
        user=UserResponse.model_validate(user),
    )
