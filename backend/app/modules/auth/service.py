from datetime import datetime, timedelta
from typing import Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi import Request
from loguru import logger

from app.modules.auth.models import User, RefreshToken
from app.modules.auth.schemas import UserCreate
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.core.config import settings
from app.core.exceptions import (
    NotFoundError,
    UnauthorizedError,
    ValidationError,
    AccountAlreadyExistsError,
)


class AuthService:
    """Сервис для работы с аутентификацией"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def register_user(self, user_data: UserCreate) -> User:
        """Регистрация нового пользователя"""
        
        logger.info(f"=== REGISTERING USER ===")
        logger.info(f"Username: {user_data.username}")
        logger.info(f"Password from request: {user_data.password[:10]}...")
        
        # Проверяем, существует ли пользователь
        existing_user = await self._get_user_by_username(user_data.username)
        if existing_user:
            raise AccountAlreadyExistsError("Username already exists")
        
        existing_email = await self._get_user_by_email(user_data.email)
        if existing_email:
            raise AccountAlreadyExistsError("Email already exists")
        
        logger.info("About to hash password...")
        
        # Создаём пользователя
        user = User(
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            phone=user_data.phone,
            hashed_password=hash_password(user_data.password),
        )
        
        logger.info("User object created, adding to DB...")
        
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        
        logger.info(f"User registered successfully: {user.username}")
        return user
        
    async def login(
        self, username: str, password: str, request: Request
    ) -> Tuple[str, str, int]:
        """
        Логин пользователя
        Возвращает: (access_token, refresh_token, expires_in)
        """
        
        # Находим пользователя
        user = await self._get_user_by_username(username)
        if not user:
            raise UnauthorizedError("Invalid username or password")
        
        # Проверяем пароль
        if not verify_password(password, user.hashed_password):
            raise UnauthorizedError("Invalid username or password")
        
        # Проверяем, активен ли пользователь
        if not user.is_active:
            raise UnauthorizedError("User account is disabled")
        
        # Создаём токены
        access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
        refresh_token_str = create_refresh_token(data={"sub": str(user.id)})
        
        # Сохраняем refresh token в БД
        refresh_token = RefreshToken(
            user_id=user.id,
            token=refresh_token_str,
            expires_at=(datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).isoformat(),
            user_agent=request.headers.get("user-agent"),
            ip_address=request.client.host if request.client else None,
        )
        
        self.db.add(refresh_token)
        await self.db.commit()
        
        logger.info(f"User logged in: {user.username}")
        
        return (
            access_token,
            refresh_token_str,
            settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
    
    async def refresh_access_token(self, refresh_token: str) -> Tuple[str, int]:
        """
        Обновление access token по refresh token
        Возвращает: (new_access_token, expires_in)
        """
        
        # Декодируем refresh token
        payload = decode_token(refresh_token)
        
        if payload.get("type") != "refresh":
            raise UnauthorizedError("Invalid token type")
        
        user_id = payload.get("sub")
        if not user_id:
            raise UnauthorizedError("Invalid token")
        
        # Проверяем, существует ли токен в БД и не отозван ли он
        stmt = select(RefreshToken).where(
            RefreshToken.token == refresh_token,
            RefreshToken.is_revoked == False,
        )
        result = await self.db.execute(stmt)
        db_token = result.scalar_one_or_none()
        
        if not db_token:
            raise UnauthorizedError("Invalid or revoked refresh token")
        
        # Проверяем, не истёк ли токен
        expires_at = datetime.fromisoformat(db_token.expires_at)
        if expires_at < datetime.utcnow():
            raise UnauthorizedError("Refresh token expired")
        
        # Получаем пользователя
        user = await self._get_user_by_id(int(user_id))
        if not user or not user.is_active:
            raise UnauthorizedError("User not found or disabled")
        
        # Создаём новый access token
        access_token = create_access_token(data={"sub": str(user.id), "role": user.role})
        
        logger.info(f"Access token refreshed for user: {user.username}")
        
        return access_token, settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    
    async def logout(self, refresh_token: str) -> bool:
        """Выход из системы (отзыв refresh token)"""
        
        stmt = select(RefreshToken).where(RefreshToken.token == refresh_token)
        result = await self.db.execute(stmt)
        db_token = result.scalar_one_or_none()
        
        if db_token:
            db_token.is_revoked = True
            await self.db.commit()
            logger.info(f"Refresh token revoked for user_id: {db_token.user_id}")
            return True
        
        return False
    
    async def change_password(
        self, user_id: int, old_password: str, new_password: str
    ) -> bool:
        """Смена пароля пользователя"""
        
        user = await self._get_user_by_id(user_id)
        if not user:
            raise NotFoundError("User not found")
        
        # Проверяем старый пароль
        if not verify_password(old_password, user.hashed_password):
            raise ValidationError("Invalid old password")
        
        # Обновляем пароль
        user.hashed_password = hash_password(new_password)
        await self.db.commit()
        
        logger.info(f"Password changed for user: {user.username}")
        return True
    
    # ============ PRIVATE METHODS ============
    
    async def _get_user_by_username(self, username: str) -> Optional[User]:
        """Получить пользователя по username"""
        stmt = select(User).where(User.username == username)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _get_user_by_email(self, email: str) -> Optional[User]:
        """Получить пользователя по email"""
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _get_user_by_id(self, user_id: int) -> Optional[User]:
        """Получить пользователя по ID"""
        stmt = select(User).where(User.id == user_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()