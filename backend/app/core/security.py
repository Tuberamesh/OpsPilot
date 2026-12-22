import hashlib
import secrets

from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()
_DUMMY_PASSWORD_HASH = password_hasher.hash("opspilot-invalid-account-dummy-password")


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    selected_hash = password_hash or _DUMMY_PASSWORD_HASH
    try:
        verified, _updated_hash = password_hasher.verify_and_update(password, selected_hash)
    except (ValueError, TypeError):
        return False
    return verified and password_hash is not None


def create_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
