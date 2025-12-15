from sqlalchemy import Column, String, Boolean, Integer, ForeignKey, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel
import enum


class UserRole(str, enum.Enum):
    """Иерархия ролей"""
    OWNER = "owner"              # Всё
    SUPER_ADMIN = "super_admin"  # Почти всё
    ADMIN = "admin"              # Управление пользователями своей команды
    HEAD = "head"                # Руководитель команды
    IT = "it"                    # ИТ специалист (все технические)
    SENIOR_IT = "senior_it"      # Старший ИТ
    USER = "user"                # Обычный сотрудник
    VIEWER = "viewer"            # Только просмотр

    @classmethod
    def get_hierarchy_level(cls, role: 'UserRole') -> int:
        """Получить уровень в иерархии (чем больше = выше)"""
        hierarchy = {
            cls.OWNER: 100,
            cls.SUPER_ADMIN: 90,
            cls.ADMIN: 70,
            cls.HEAD: 60,
            cls.IT: 50,
            cls.SENIOR_IT: 45,
            cls.USER: 10,
            cls.VIEWER: 1,
        }
        return hierarchy.get(role, 0)
    
    def can_manage(self, target_role: 'UserRole') -> bool:
        """Может ли эта роль управлять целевой ролью"""
        return self.get_hierarchy_level(self) > self.get_hierarchy_level(target_role)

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
    
    # Telegram 
    telegram_id = Column(String(50), unique=True, nullable=True, index=True)
    telegram_username = Column(String(50), nullable=True)

    # Организационная структура
    organization_id = Column(Integer, ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    team_id = Column(Integer, ForeignKey("teams.id", ondelete="SET NULL"), nullable=True)
    manager_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    
    # Сетевое имя ПК (для старой системы)
    pc_hostname = Column(String(100), nullable=True, index=True)
    
    # Отношения
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    telegram_accounts = relationship("TelegramAccount", back_populates="user", cascade="all, delete-orphan")
    browser_profiles = relationship("BrowserProfile", back_populates="user", cascade="all, delete-orphan")
    proxies = relationship("Proxy", back_populates="user", cascade="all, delete-orphan")
    
    organization = relationship("Organization", back_populates="super_admins")
    team = relationship("Team", back_populates="members", foreign_keys=[team_id])
    managed_office = relationship("Office", back_populates="admin", foreign_keys="Office.admin_user_id")
    headed_teams = relationship("Team", back_populates="head", foreign_keys="Team.head_user_id")
    subordinates = relationship("User", backref="manager", remote_side="User.id")
    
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