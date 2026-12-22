import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_session_token
from app.database.connection import get_session
from app.models.user import AuthSession, User, UserRole
from app.services.audit import add_audit_event

SESSION_COOKIE_NAME = "opspilot_session"
SESSION_COOKIE_PATH = "/"


def _record_denied(
    session: Session,
    *,
    actor_id: uuid.UUID | None,
    resource_type: str,
    resource_id: str,
    action: str = "authorization.denied",
) -> None:
    add_audit_event(
        session,
        actor_id=actor_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome="denied",
    )
    session.commit()


def get_current_user(
    request: Request,
    session: Session = Depends(get_session),
) -> User:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        _record_denied(
            session,
            actor_id=None,
            resource_type="api",
            resource_id=request.url.path,
            action="authentication.required",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Cookie"},
        )

    auth_session = session.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(raw_token))
    )
    now = datetime.now(UTC)
    expires_at = auth_session.expires_at if auth_session else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    user = session.get(User, auth_session.user_id) if auth_session else None
    if (
        auth_session is None
        or auth_session.revoked_at is not None
        or expires_at is None
        or expires_at <= now
        or user is None
        or not user.is_active
    ):
        _record_denied(
            session,
            actor_id=auth_session.user_id if auth_session else None,
            resource_type="auth_session",
            resource_id=str(auth_session.id) if auth_session else "unknown",
            action="authentication.invalid_session",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication is required.",
            headers={"WWW-Authenticate": "Cookie"},
        )
    request.state.auth_session = auth_session
    return user


def require_roles(*roles: UserRole) -> Callable[..., User]:
    allowed = frozenset(roles)

    def authorize(
        request: Request,
        user: Annotated[User, Depends(get_current_user)],
        session: Session = Depends(get_session),
    ) -> User:
        if user.role not in allowed:
            _record_denied(
                session,
                actor_id=user.id,
                resource_type="api",
                resource_id=request.url.path,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not permitted to perform this operation.",
            )
        return user

    return authorize


CurrentUser = Annotated[User, Depends(get_current_user)]
AuthenticatedUser = require_roles(UserRole.ADMIN, UserRole.ENGINEER, UserRole.VIEWER)
EngineerOrAdmin = require_roles(UserRole.ADMIN, UserRole.ENGINEER)
AdminUser = require_roles(UserRole.ADMIN)


def set_session_cookie(response, token: str, expires_at: datetime) -> None:
    settings = get_settings()
    max_age = max(0, int((expires_at - datetime.now(UTC)).total_seconds()))
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=max_age,
        expires=expires_at,
        path=SESSION_COOKIE_PATH,
        secure=settings.secure_session_cookie,
        httponly=True,
        samesite="strict",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path=SESSION_COOKIE_PATH,
        secure=get_settings().secure_session_cookie,
        httponly=True,
        samesite="strict",
    )
