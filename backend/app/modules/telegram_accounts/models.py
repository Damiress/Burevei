from sqlalchemy import Column, String, Integer, ForeignKey, Boolean, Text, Enum as SQLEnum
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel
import enum


class TelegramAccountStatus(str, enum.Enum):
    """Статусы Telegram аккаунта"""
    ACTIVE = "active"           # Активен
    BANNED = "banned"           # Забанен
    RESTRICTED = "restricted"   # Ограничен
    CREATING = "creating"       # В процессе создания
    ERROR = "error"             # Ошибка при создании


class TelegramAccount(BaseModel):
    """Модель Telegram аккаунта"""
    
    __tablename__ = "telegram_accounts"
    
    # Владелец аккаунта
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Информация об аккаунте
    phone_number = Column("phone", String(20), unique=True, nullable=False)
    username = Column(String(50), nullable=True)  # Telegram username (@username)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    
    # Telegram ID (получаем после успешной авторизации)
    telegram_id = Column(String(50), nullable=True, index=True)
    
    # Статус аккаунта
    status = Column(SQLEnum(TelegramAccountStatus), default=TelegramAccountStatus.CREATING, nullable=False)
    
    # Session data (зашифрованная)
    session_string = Column(Text, nullable=True)  # Telethon session string (зашифрованная)
    
    # TDATA (зашифрованная, путь к файлам или base64)
    tdata_encrypted = Column(Text, nullable=True)
    
    # API credentials (если пользователь предоставил свои)
    api_id = Column(Integer, nullable=True)
    api_hash = Column(String(100), nullable=True)
    
    # Метаданные
    notes = Column(Text, nullable=True)  # Заметки пользователя
    last_activity = Column(String(50), nullable=True)  # ISO datetime последней активности
    
    # Флаги
    is_premium = Column(Boolean, default=False, nullable=False)
    is_2fa_enabled = Column(Boolean, default=False, nullable=False)
    
    # Отношения
    user = relationship("User", back_populates="telegram_accounts")
    
    def __repr__(self):
        return f"<TelegramAccount {self.phone_number}>"


# Добавляем relationship к User модели
# Это нужно добавить в backend/app/modules/auth/models.py
# В классе User добавь:
# telegram_accounts = relationship("TelegramAccount", back_populates="user", cascade="all, delete-orphan")