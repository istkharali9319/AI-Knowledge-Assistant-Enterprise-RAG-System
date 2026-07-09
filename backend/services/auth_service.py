from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from core.config import get_settings
from core.database import get_db
from core.logging import get_logger
from core.security import (
    create_access_token,
    create_refresh_token,
    decode_access_token,
    decode_refresh_token,
    hash_password,
    verify_password,
)
from models.role import Role
from models.session import Session
from models.user import User
from repositories.user_repo import UserRepository
from schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse

logger = get_logger(__name__)
settings = get_settings()
_bearer = HTTPBearer(auto_error=False)


class AuthService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.user_repo = UserRepository(db)

    async def register(self, data: RegisterRequest) -> UserResponse:
        if await self.user_repo.email_exists(data.email):
            raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
        if await self.user_repo.username_exists(data.username):
            raise HTTPException(status.HTTP_409_CONFLICT, "Username already taken")

        # Fetch default 'user' role
        from sqlalchemy import select
        result = await self.db.execute(select(Role).where(Role.name == "user"))
        role = result.scalar_one_or_none()

        user = User(
            email=data.email.lower(),
            username=data.username.lower(),
            password_hash=hash_password(data.password),
            full_name=data.full_name,
            role_id=role.id if role else None,
        )
        await self.user_repo.create(user)
        logger.info("user_registered", email=user.email)

        return UserResponse(
            id=user.id,
            email=user.email,
            username=user.username,
            full_name=user.full_name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            role=role.name if role else None,
        )

    async def login(self, data: LoginRequest, ip: str = "", user_agent: str = "") -> TokenResponse:
        user = await self.user_repo.get_by_email(data.email)
        if not user or not verify_password(data.password, user.password_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")
        if not user.is_active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")

        access_token = create_access_token(user.id, user.role.name if user.role else "user")
        refresh_token = create_refresh_token(user.id)

        # Persist session
        session = Session(
            user_id=user.id,
            refresh_token_hash=_hash_token(refresh_token),
            expires_at=datetime.now(UTC) + timedelta(days=settings.jwt.refresh_token_expire_days),
            ip_address=ip,
            user_agent=user_agent,
        )
        self.db.add(session)

        logger.info("user_login", user_id=user.id, ip=ip)
        return TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=settings.jwt.access_token_expire_minutes * 60,
        )

    async def refresh(self, refresh_token: str) -> TokenResponse:
        try:
            payload = decode_refresh_token(refresh_token)
        except JWTError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

        user_id = payload.get("sub")
        user = await self.user_repo.get_with_role(user_id)
        if not user or not user.is_active:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")

        # Verify session exists and is not revoked
        from sqlalchemy import select
        result = await self.db.execute(
            select(Session).where(
                Session.refresh_token_hash == _hash_token(refresh_token),
                Session.is_revoked == False,
            )
        )
        session = result.scalar_one_or_none()
        if not session or session.expires_at < datetime.now(UTC):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")

        new_access = create_access_token(user.id, user.role.name if user.role else "user")
        new_refresh = create_refresh_token(user.id)

        session.refresh_token_hash = _hash_token(new_refresh)
        session.expires_at = datetime.now(UTC) + timedelta(days=settings.jwt.refresh_token_expire_days)

        return TokenResponse(
            access_token=new_access,
            refresh_token=new_refresh,
            expires_in=settings.jwt.access_token_expire_minutes * 60,
        )

    async def logout(self, refresh_token: str) -> None:
        from sqlalchemy import select
        result = await self.db.execute(
            select(Session).where(Session.refresh_token_hash == _hash_token(refresh_token))
        )
        session = result.scalar_one_or_none()
        if session:
            session.is_revoked = True


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not credentials:
        raise credentials_exception
    try:
        payload = decode_access_token(credentials.credentials)
        user_id: str = payload.get("sub", "")
    except JWTError:
        raise credentials_exception

    repo = UserRepository(db)
    user = await repo.get_with_role(user_id)
    if not user or not user.is_active:
        raise credentials_exception
    return user


async def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin access required")
    return current_user
