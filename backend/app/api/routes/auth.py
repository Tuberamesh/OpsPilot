from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import (
    CurrentUser,
    clear_session_cookie,
    set_session_cookie,
)
from app.core.config import get_settings
from app.core.security import create_session_token, hash_password, hash_session_token, verify_password
from app.database.connection import get_session
from app.models.user import AuthSession, User, UserRole
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserResponse
from app.services.audit import add_audit_event

router = APIRouter(prefix="/auth", tags=["authentication"])


def _create_session(
    session: Session,
    user: User,
) -> tuple[str, datetime]:
    token = create_session_token()
    expires_at = datetime.now(UTC) + timedelta(
        seconds=get_settings().auth_session_ttl_seconds
    )
    session.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_session_token(token),
            expires_at=expires_at,
        )
    )
    return token, expires_at


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    payload: RegisterRequest,
    response: Response,
    session: Session = Depends(get_session),
) -> AuthResponse:
    settings = get_settings()
    if not settings.auth_registration_enabled:
        raise HTTPException(status_code=403, detail="Registration is disabled.")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=UserRole.ENGINEER,
    )
    session.add(user)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with that email already exists.",
        ) from error

    token, expires_at = _create_session(session, user)
    add_audit_event(
        session,
        actor_id=user.id,
        action="user.registered",
        resource_type="user",
        resource_id=str(user.id),
    )
    session.commit()
    response.status_code = status.HTTP_201_CREATED
    set_session_cookie(response, token, expires_at)
    return AuthResponse(user=UserResponse.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    response: Response,
    session: Session = Depends(get_session),
) -> AuthResponse:
    user = session.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(
        payload.password,
        user.password_hash if user is not None else None,
    ) or not user.is_active:
        add_audit_event(
            session,
            actor_id=None,
            action="auth.login",
            resource_type="authentication",
            resource_id="login",
            outcome="failure",
            details={"reason": "invalid_credentials"},
        )
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Cookie"},
        )

    token, expires_at = _create_session(session, user)
    add_audit_event(
        session,
        actor_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=str(user.id),
    )
    session.commit()
    set_session_cookie(response, token, expires_at)
    return AuthResponse(user=UserResponse.model_validate(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    user: CurrentUser,
    session: Session = Depends(get_session),
) -> Response:
    auth_session: AuthSession = request.state.auth_session
    auth_session.revoked_at = datetime.now(UTC)
    add_audit_event(
        session,
        actor_id=user.id,
        action="auth.logout",
        resource_type="auth_session",
        resource_id=str(auth_session.id),
    )
    session.commit()
    clear_session_cookie(response)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserResponse)
def current_user(user: CurrentUser) -> UserResponse:
    return UserResponse.model_validate(user)
