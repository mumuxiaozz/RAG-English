import secrets
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import User
from ..session_store import SessionStoreUnavailable, get_session_store


password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def create_access_token(user_id: int, session_id: str) -> str:
    settings = get_settings()
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    return jwt.encode(
        {
            "sub": str(user_id),
            "sid": session_id,
            "jti": secrets.token_urlsafe(12),
            "exp": expires,
        },
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def user_from_token(token: str, db: Session) -> User:
    from fastapi import HTTPException, status

    settings = get_settings()
    credentials_error = HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已失效，请重新登录")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
        user_id = payload.get("sub")
        if not user_id:
            raise credentials_error
        user_id = int(user_id)
    except (JWTError, ValueError) as exc:
        raise credentials_error from exc

    session_id = payload.get("sid")
    if session_id is not None:
        if not isinstance(session_id, str):
            raise credentials_error
        try:
            session_user_id = get_session_store().user_id_for_session(session_id)
        except SessionStoreUnavailable as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="登录服务暂不可用，请稍后重试",
            ) from exc
        if session_user_id != user_id:
            raise credentials_error

    try:
        user = db.get(User, user_id)
    except (TypeError, ValueError) as exc:
        raise credentials_error from exc
    if user is None:
        raise credentials_error
    return user
