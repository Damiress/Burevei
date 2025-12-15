from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional
from datetime import datetime
from app.modules.auth.models import UserRole


# ============ USER SCHEMAS ============

class UserBase(BaseModel):
    """Базовая схема пользователя"""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: Optional[str] = Field(None, max_length=255)
    phone: Optional[str] = Field(None, max_length=20)


class UserCreate(UserBase):
    """Схема для создания пользователя"""
    password: str = Field(..., min_length=8, max_length=72)  # ← ИСПРАВЛЕНО
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Валидация пароля"""
        if not any(char.isdigit() for char in v):
            raise ValueError('Password must contain at least one digit')
        if not any(char.isupper() for char in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(char.islower() for char in v):
            raise ValueError('Password must contain at least one lowercase letter')
        return v


class UserUpdate(BaseModel):
    """Схема для обновления пользователя"""
    full_name: Optional[str] = None
    phone: Optional[str] = None
    password: Optional[str] = Field(None, min_length=8, max_length=72)  # ← ИСПРАВЛЕНО


class UserResponse(UserBase):
    """Схема ответа с данными пользователя"""
    id: int
    is_active: bool
    is_verified: bool
    role: UserRole
    max_telegram_accounts: int
    max_email_accounts: int
    max_profiles: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# ============ AUTH SCHEMAS ============

class LoginRequest(BaseModel):
    """Схема запроса на логин"""
    username: str
    password: str


class TokenResponse(BaseModel):
    """Схема ответа с токенами"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class RefreshTokenRequest(BaseModel):
    """Схема запроса на обновление токена"""
    refresh_token: str


class AccessTokenResponse(BaseModel):
    """Схема ответа с новым access token"""
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# ============ CHANGE PASSWORD ============

class ChangePasswordRequest(BaseModel):
    """Схема для смены пароля"""
    old_password: str
    new_password: str = Field(..., min_length=8, max_length=72)  # ← ИСПРАВЛЕНО
    
    @field_validator('new_password')
    @classmethod
    def validate_password(cls, v: str) -> str:
        if not any(char.isdigit() for char in v):
            raise ValueError('Password must contain at least one digit')
        if not any(char.isupper() for char in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(char.islower() for char in v):
            raise ValueError('Password must contain at least one lowercase letter')
        return v