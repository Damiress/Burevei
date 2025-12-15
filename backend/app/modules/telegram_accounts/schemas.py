from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime
from app.modules.telegram_accounts.models import TelegramAccountStatus


# ============ TELEGRAM ACCOUNT SCHEMAS ============

class TelegramAccountBase(BaseModel):
    """Базовая схема Telegram аккаунта"""
    phone_number: str = Field(..., pattern=r'^\+?[1-9]\d{1,14}$')  # E.164 формат
    notes: Optional[str] = Field(None, max_length=1000)


class TelegramAccountCreate(TelegramAccountBase):
    """Схема для создания Telegram аккаунта"""
    api_id: Optional[int] = None
    api_hash: Optional[str] = None
    
    @field_validator('phone_number')
    @classmethod
    def validate_phone(cls, v: str) -> str:
        """Валидация номера телефона"""
        # Убираем пробелы и дефисы
        v = v.replace(" ", "").replace("-", "")
        
        # Добавляем + если нет
        if not v.startswith("+"):
            v = "+" + v
        
        return v


class TelegramAccountUpdate(BaseModel):
    """Схема для обновления Telegram аккаунта"""
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[TelegramAccountStatus] = None


class TelegramAccountResponse(TelegramAccountBase):
    """Схема ответа с данными Telegram аккаунта"""
    id: int
    user_id: int
    username: Optional[str]
    first_name: Optional[str]
    last_name: Optional[str]
    telegram_id: Optional[str]
    status: TelegramAccountStatus
    is_premium: bool
    is_2fa_enabled: bool
    last_activity: Optional[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class TelegramAccountWithTDATA(TelegramAccountResponse):
    """Схема с расшифрованным TDATA (только для владельца)"""
    tdata_decrypted: Optional[str] = None


# ============ TELEGRAM SESSION SCHEMAS ============

class TelegramSessionCreate(BaseModel):
    """Схема для создания сессии"""
    account_id: int
    phone_code: str = Field(..., min_length=5, max_length=6)
    password_2fa: Optional[str] = None


class TelegramSessionResponse(BaseModel):
    """Ответ после создания сессии"""
    success: bool
    message: str
    account_id: int


# ============ TDATA EXPORT ============

class TDATAExportRequest(BaseModel):
    """Запрос на экспорт TDATA"""
    account_id: int


class TDATAExportResponse(BaseModel):
    """Ответ с TDATA"""
    account_id: int
    phone_number: str
    tdata_base64: str  # TDATA в base64
    exported_at: datetime