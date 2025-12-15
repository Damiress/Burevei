from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from app.modules.settings.models import SettingLevel, NamingMode


class NamingSettingCreate(BaseModel):
    """Создание настройки нейминга"""
    level: SettingLevel
    entity_id: Optional[int] = None
    naming_mode: NamingMode
    enforce: bool = True
    notes: Optional[str] = None


class NamingSettingResponse(BaseModel):
    """Ответ с настройкой"""
    id: int
    level: SettingLevel
    entity_id: Optional[int]
    naming_mode: NamingMode
    enforce: bool
    set_by_user_id: Optional[int]
    notes: Optional[str]
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class UserNamingModeResponse(BaseModel):
    """Режим нейминга для пользователя"""
    naming_mode: NamingMode
    enforced: bool
    source_level: str  # Откуда взята настройка