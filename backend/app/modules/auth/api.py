from fastapi import APIRouter, Depends, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    UserCreate,
    UserResponse,
    LoginRequest,
    TokenResponse,
    RefreshTokenRequest,
    AccessTokenResponse,
    ChangePasswordRequest,
)
from app.modules.auth.service import AuthService
from loguru import logger


router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def register(
    user_data: UserCreate,
    db: AsyncSession = Depends(get_db),
):
    """
    Регистрация нового пользователя
    
    - **username**: Уникальное имя пользователя (3-50 символов)
    - **email**: Уникальный email
    - **password**: Пароль (мин. 8 символов, должен содержать цифры и буквы)
    - **full_name**: Полное имя (опционально)
    - **phone**: Телефон (опционально)
    """
    service = AuthService(db)
    user = await service.register_user(user_data)
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    login_data: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Вход в систему
    
    Возвращает access_token и refresh_token
    
    - **username**: Имя пользователя
    - **password**: Пароль
    """
    service = AuthService(db)
    access_token, refresh_token, expires_in = await service.login(
        username=login_data.username,
        password=login_data.password,
        request=request,
    )
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=expires_in,
    )


@router.post("/refresh", response_model=AccessTokenResponse)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Обновление access token по refresh token
    
    - **refresh_token**: Refresh token полученный при логине
    """
    service = AuthService(db)
    access_token, expires_in = await service.refresh_access_token(refresh_data.refresh_token)
    
    return AccessTokenResponse(
        access_token=access_token,
        expires_in=expires_in,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    refresh_data: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Выход из системы (отзыв refresh token)
    
    - **refresh_token**: Refresh token для отзыва
    """
    service = AuthService(db)
    await service.logout(refresh_data.refresh_token)
    return None


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: User = Depends(get_current_user),
):
    """
    Получить информацию о текущем пользователе
    
    Требует: Bearer token в заголовке Authorization
    """
    return current_user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    password_data: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Смена пароля текущего пользователя
    
    - **old_password**: Текущий пароль
    - **new_password**: Новый пароль
    """
    service = AuthService(db)
    await service.change_password(
        user_id=current_user.id,
        old_password=password_data.old_password,
        new_password=password_data.new_password,
    )
    return None