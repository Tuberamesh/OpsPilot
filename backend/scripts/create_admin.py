from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.database.connection import get_session_factory
from app.models.user import User, UserRole
from app.schemas.auth import Credentials
from app.services.audit import add_audit_event


def main() -> None:
    email = input("Admin email: ")
    password = getpass("Admin password (12+ characters): ")
    confirmation = getpass("Confirm admin password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    credentials = Credentials(email=email, password=password)
    session = get_session_factory()()
    try:
        if session.scalar(select(User.id).where(User.email == credentials.email)) is not None:
            raise SystemExit("An account with that email already exists.")
        admin = User(
            email=credentials.email,
            password_hash=hash_password(credentials.password),
            role=UserRole.ADMIN,
        )
        session.add(admin)
        session.flush()
        add_audit_event(
            session,
            actor_id=None,
            action="user.bootstrapped",
            resource_type="user",
            resource_id=str(admin.id),
            details={"role": "admin"},
        )
        session.commit()
        print(f"Admin account created: {admin.email} ({admin.id})")
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


if __name__ == "__main__":
    main()
