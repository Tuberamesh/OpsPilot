import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import AdminUser
from app.core.security import hash_password
from app.database.connection import get_session
from app.models.user import AuthSession, User
from app.schemas.auth import AdminUserCreate, AdminUserUpdate, UserResponse
from app.services.audit import add_audit_event

router = APIRouter(prefix="/admin/users", tags=["administration"])


@router.get("", response_model=list[UserResponse])
def list_users(
    _admin: User = Depends(AdminUser),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_session),
) -> list[UserResponse]:
    users = session.scalars(
        select(User)
        .order_by(User.created_at, User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return [UserResponse.model_validate(user) for user in users]


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: AdminUserCreate,
    admin: User = Depends(AdminUser),
    session: Session = Depends(get_session),
) -> UserResponse:
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        role=payload.role,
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
    add_audit_event(
        session,
        actor_id=admin.id,
        action="user.created",
        resource_type="user",
        resource_id=str(user.id),
        details={"role": user.role.value},
    )
    session.commit()
    return UserResponse.model_validate(user)


@router.patch("/{user_id}", response_model=UserResponse)
def update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdate,
    admin: User = Depends(AdminUser),
    session: Session = Depends(get_session),
) -> UserResponse:
    changes = payload.model_dump(exclude_unset=True)
    if user_id == admin.id and ("role" in changes or changes.get("is_active") is False):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Administrators cannot change their own role or deactivate their account.",
        )
    user = session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    before = {"role": user.role.value, "is_active": user.is_active}
    for field, value in changes.items():
        setattr(user, field, value)
    if changes:
        session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=func.now())
        )
    add_audit_event(
        session,
        actor_id=admin.id,
        action="user.role_changed" if "role" in changes else "user.updated",
        resource_type="user",
        resource_id=str(user.id),
        details={
            "before": before,
            "after": {"role": user.role.value, "is_active": user.is_active},
        },
    )
    session.commit()
    return UserResponse.model_validate(user)
