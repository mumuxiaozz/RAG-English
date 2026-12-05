from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User
from ..schemas import LoginRequest, RefreshRequest, Token, UserCreate, UserRead
from ..services.auth_service import create_access_token, get_user_by_username, hash_password, verify_password
from ..session_store import SessionStoreUnavailable, get_session_store
from .dependencies import get_current_user


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=status.HTTP_201_CREATED)
def register(payload: UserCreate, db: Session = Depends(get_db)) -> User:
    if get_user_by_username(db, payload.username):
        raise HTTPException(status_code=409, detail="用户名已存在")
    user = User(username=payload.username, password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> Token:
    user = get_user_by_username(db, payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    try:
        session_id, refresh_token = get_session_store().create_session(user.id)
    except SessionStoreUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="登录服务暂不可用，请稍后重试",
        ) from exc
    return Token(
        access_token=create_access_token(user.id, session_id),
        refresh_token=refresh_token,
        user=user,
    )


@router.post("/refresh", response_model=Token)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> Token:
    try:
        rotated = get_session_store().rotate_refresh_token(payload.refresh_token)
    except SessionStoreUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="登录服务暂不可用，请稍后重试",
        ) from exc
    if rotated is None:
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")

    user_id, session_id, refresh_token = rotated
    user = db.get(User, user_id)
    if user is None:
        get_session_store().revoke_refresh_token(refresh_token)
        raise HTTPException(status_code=401, detail="登录已过期，请重新登录")
    return Token(
        access_token=create_access_token(user.id, session_id),
        refresh_token=refresh_token,
        user=user,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(payload: RefreshRequest) -> Response:
    try:
        get_session_store().revoke_refresh_token(payload.refresh_token)
    except SessionStoreUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="登录服务暂不可用，请稍后重试",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserRead)
def me(user: User = Depends(get_current_user)) -> User:
    return user
