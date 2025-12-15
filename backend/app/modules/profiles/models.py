from sqlalchemy import Column, String, Integer, ForeignKey, Boolean, Text, Float, Enum as SQLEnum, DateTime
from sqlalchemy.orm import relationship
from app.shared.base_model import BaseModel
from datetime import datetime
import enum


class BrowserType(str, enum.Enum):
    """Типы браузеров"""
    OCTO = "octo"
    DOLPHIN = "dolphin"
    ADSPOWER = "adspower"


class ProfileStatus(str, enum.Enum):
    """Статусы профиля"""
    ACTIVE = "active"
    PAUSED = "paused"
    BANNED = "banned"
    CREATING = "creating"
    ERROR = "error"


class ProxyType(str, enum.Enum):
    """Типы прокси"""
    HTTP = "http"
    HTTPS = "https"
    SOCKS5 = "socks5"


class ProxyStatus(str, enum.Enum):
    """Статусы прокси"""
    ACTIVE = "active"
    INACTIVE = "inactive"
    CHECKING = "checking"
    FAILED = "failed"


class BrowserProfile(BaseModel):
    """Профиль браузера"""
    
    __tablename__ = "browser_profiles"
    
    # Владелец
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Основная информация
    name = Column(String(255), nullable=False, index=True)  # Vasiliy865_msk_5_X
    browser_type = Column(SQLEnum(BrowserType), default=BrowserType.OCTO, nullable=False)
    
    # ID в браузере (Octo UUID)
    external_id = Column(String(100), nullable=True, unique=True, index=True)
    
    # Нейминг компоненты
    profile_username = Column(String(100), nullable=False)  # Vasiliy865
    city = Column(String(50), nullable=False)  # msk
    city_sequence_number = Column(Integer, nullable=False)  # 5
    special_mark = Column(String(100), nullable=True)  # X или Мамба
    
    # Fingerprint
    fingerprint_id = Column(Integer, ForeignKey("fingerprints.id", ondelete="SET NULL"), nullable=True)
    
    # Прокси
    proxy_id = Column(Integer, ForeignKey("proxies.id", ondelete="SET NULL"), nullable=True)
    
    # Статус
    status = Column(SQLEnum(ProfileStatus), default=ProfileStatus.CREATING, nullable=False)
    
    # Метаданные
    notes = Column(Text, nullable=True)
    tags = Column(String(500), nullable=True)  # JSON: ["crypto", "trading"]
    
    # Статистика
    last_used_at = Column(DateTime, nullable=True)
    total_usage_time = Column(Integer, default=0)  # секунды
    launch_count = Column(Integer, default=0)
    
    # Отношения
    user = relationship("User", back_populates="browser_profiles")
    fingerprint = relationship("Fingerprint", back_populates="profiles")
    proxy = relationship("Proxy", back_populates="profiles")
    
    def __repr__(self):
        return f"<BrowserProfile {self.name}>"


class Fingerprint(BaseModel):
    """Уникальный отпечаток браузера"""
    
    __tablename__ = "fingerprints"
    
    # Canvas
    canvas_noise = Column(Text, nullable=True)
    
    # WebGL
    webgl_vendor = Column(String(100), nullable=True)
    webgl_renderer = Column(String(100), nullable=True)
    webgl_noise = Column(Text, nullable=True)
    
    # Audio
    audio_noise = Column(Text, nullable=True)
    
    # Fonts
    fonts = Column(Text, nullable=True)  # JSON массив
    
    # Screen
    screen_width = Column(Integer, nullable=False)
    screen_height = Column(Integer, nullable=False)
    screen_color_depth = Column(Integer, default=24)
    
    # Timezone
    timezone = Column(String(50), nullable=False)
    
    # Languages
    languages = Column(String(200), nullable=False)  # "en-US,en"
    
    # User Agent
    user_agent = Column(String(500), nullable=False)
    
    # Platform
    platform = Column(String(50), nullable=False)  # "Win32", "MacIntel"
    
    # WebRTC
    webrtc_enabled = Column(Boolean, default=True)
    webrtc_public_ip = Column(String(50), nullable=True)
    webrtc_local_ip = Column(String(50), nullable=True)
    
    # Hardware
    hardware_concurrency = Column(Integer, default=8)  # CPU cores
    device_memory = Column(Integer, default=8)  # GB
    
    # Отношения
    profiles = relationship("BrowserProfile", back_populates="fingerprint")
    
    def __repr__(self):
        return f"<Fingerprint {self.id}>"


class Proxy(BaseModel):
    """Прокси"""
    
    __tablename__ = "proxies"
    
    # Владелец
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Тип и данные
    proxy_type = Column(SQLEnum(ProxyType), default=ProxyType.HTTP, nullable=False)
    host = Column(String(255), nullable=False)
    port = Column(Integer, nullable=False)
    username = Column(String(100), nullable=True)
    password_encrypted = Column(Text, nullable=True)
    
    # Геолокация
    country = Column(String(2), nullable=True)  # "US"
    city = Column(String(100), nullable=True)
    
    # Провайдер
    provider = Column(String(50), nullable=True)  # "proxy6", "brightdata", "manual"
    external_id = Column(String(100), nullable=True)
    
    # Статус
    status = Column(SQLEnum(ProxyStatus), default=ProxyStatus.CHECKING, nullable=False)
    last_check_at = Column(DateTime, nullable=True)
    
    # Статистика
    response_time_ms = Column(Integer, nullable=True)
    success_rate = Column(Float, default=100.0)
    
    # Метаданные
    notes = Column(Text, nullable=True)
    
    # Отношения
    user = relationship("User", back_populates="proxies")
    profiles = relationship("BrowserProfile", back_populates="proxy")
    
    def __repr__(self):
        return f"<Proxy {self.host}:{self.port}>"