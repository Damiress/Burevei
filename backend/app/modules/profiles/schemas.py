from pydantic import BaseModel, Field, field_validator
from typing import Optional, List
from datetime import datetime
from app.modules.profiles.models import BrowserType, ProfileStatus


class ProfileNamingMode(str):
    """Режимы нейминга профилей"""
    PC_HOSTNAME = "pc_hostname"     # По сетевому имени ПК (без БД)
    DB_WITH_PC = "db_with_pc"       # По БД + сетевое имя
    DB_ONLY = "db_only"             # Только по БД (Имя_Город_№_Пометка)


# ============ PROXY SCHEMAS ============

class ProxyCreate(BaseModel):
    """Создание прокси"""
    proxy_type: str = Field("http", pattern="^(http|https|socks5)$")
    host: str
    port: int = Field(..., ge=1, le=65535)
    username: Optional[str] = None
    password: Optional[str] = None
    country: Optional[str] = None
    city: Optional[str] = None
    provider: Optional[str] = "manual"
    notes: Optional[str] = None


class ProxyResponse(BaseModel):
    """Ответ с прокси"""
    id: int
    user_id: int
    proxy_type: str
    host: str
    port: int
    country: Optional[str]
    city: Optional[str]
    provider: Optional[str]
    status: str
    response_time_ms: Optional[int]
    success_rate: float
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


# ============ PROFILE SCHEMAS ============

class BrowserProfileCreate(BaseModel):
    """Создание профиля"""
    # Режим нейминга
    naming_mode: str = Field("db_only", pattern="^(pc_hostname|db_with_pc|db_only)$")
    
    # Для pc_hostname режима
    pc_hostname: Optional[str] = None
    
    # Для db_only и db_with_pc
    profile_username: Optional[str] = None
    city: Optional[str] = None
    special_mark: Optional[str] = None
    
    # Geo для fingerprint
    geo_lat: Optional[float] = None
    geo_lon: Optional[float] = None
    geo_accuracy: Optional[int] = 100
    
    # Прокси
    proxy_id: Optional[int] = None  # Существующий
    auto_buy_proxy: bool = False    # Автопокупка
    proxy_country: Optional[str] = None  # Для автопокупки
    
    # Браузер
    browser_type: BrowserType = BrowserType.OCTO
    
    # Метаданные
    notes: Optional[str] = None
    tags: Optional[str] = None
    
    @field_validator('profile_username')
    @classmethod
    def validate_username(cls, v, info):
        mode = info.data.get('naming_mode')
        if mode in ('db_only', 'db_with_pc') and not v:
            raise ValueError('profile_username required for db modes')
        return v
    
    @field_validator('city')
    @classmethod
    def validate_city(cls, v, info):
        mode = info.data.get('naming_mode')
        if mode in ('db_only', 'db_with_pc') and not v:
            raise ValueError('city required for db modes')
        return v


class BrowserProfileUpdate(BaseModel):
    """Обновление профиля"""
    name: Optional[str] = None
    status: Optional[ProfileStatus] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    proxy_id: Optional[int] = None


class BrowserProfileResponse(BaseModel):
    """Ответ с профилем"""
    id: int
    user_id: int
    name: str
    browser_type: BrowserType
    external_id: Optional[str]
    status: ProfileStatus
    profile_username: str
    city: str
    city_sequence_number: int
    special_mark: Optional[str]
    fingerprint_id: Optional[int]
    proxy_id: Optional[int]
    notes: Optional[str]
    tags: Optional[str]
    last_used_at: Optional[datetime]
    total_usage_time: int
    launch_count: int
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class BrowserProfileWithDetails(BrowserProfileResponse):
    """Профиль с деталями (прокси, fingerprint)"""
    proxy: Optional[ProxyResponse] = None
    # fingerprint: Optional[FingerprintResponse] = None  # Можно добавить