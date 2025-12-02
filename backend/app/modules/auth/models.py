from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel
import enum


class UserRole(str, enum.Enum):
    """Роли пользователей"""
    ADMIN = "admin"
    MANAGER = "manager"
    USER = "user"
    VIEWER = "viewer"


class User(BaseModel):
    """Модель пользователя"""
    
    __tablename__ = "users"
    
    # Основная информация
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    hashed_password = Column(String(255), nullable=False)
    
    # Профиль
    full_name = Column(String(255), nullable=True)
    phone = Column(String(20), nullable=True)
    
    # Статус и роль
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    role = Column(String(50), default='user', nullable=False)  # Use String instead of Enum for compatibility
    
    # IP whitelist для доступа
    allowed_ips = Column(String(500), nullable=True)  # Comma-separated IPs
    
    # Лимиты (для тарифных планов)
    max_telegram_accounts = Column(Integer, default=10, nullable=False)
    max_email_accounts = Column(Integer, default=10, nullable=False)
    max_profiles = Column(Integer, default=10, nullable=False)
    
    # Отношения
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<User {self.username}>"


class RefreshToken(BaseModel):
    """Модель refresh токенов"""
    
    __tablename__ = "refresh_tokens"
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    token = Column(String(500), unique=True, nullable=False, index=True)
    expires_at = Column(String(50), nullable=False)  # ISO format datetime
    is_revoked = Column(Boolean, default=False, nullable=False)
    
    # Метаданные
    user_agent = Column(String(500), nullable=True)
    ip_address = Column(String(50), nullable=True)
    
    # Отношения
    user = relationship("User", back_populates="refresh_tokens")
    
    def __repr__(self):
        return f"<RefreshToken user_id={self.user_id}>"