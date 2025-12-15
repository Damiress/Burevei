from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional
from pathlib import Path


class Settings(BaseSettings):
    """Конфигурация приложения"""
    
    # Application
    APP_NAME: str = "Multi-Account Automation System"
    VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"
    
    # Security (сделаем опциональными с defaults для тестов)
    SECRET_KEY: str = "dev-secret-key-32-chars-minimum"
    JWT_SECRET_KEY: str = "dev-jwt-secret-32-chars-minimum"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ENCRYPTION_KEY: str = "rKZXOWt-Qn2vK7qL5pJ8mF9sC3wB6xY4tH1aD0eR2gT="
    
    # Database (default для тестов)
    DATABASE_URL: str = "postgresql://postgres:password@localhost:5432/multi_account_db"
    PROXYMARKET_API_KEY: str | None = None

    PROXYMARKET_API_URL: str = "https://api.dashboard.proxy.market/dev-api"
    OCTO_BROWSER_API_TOKEN: str | None = None

    # Redis (default для тестов)
    REDIS_URL: str = "redis://localhost:6379/0"
    
    # Telegram API
    TELEGRAM_API_ID: int = 0
    TELEGRAM_API_HASH: str = ""
    
    # Browser APIs
    DOLPHIN_ANTY_API_KEY: Optional[str] = None
    ADSPOWER_API_KEY: Optional[str] = None
    MULTILOGIN_API_KEY: Optional[str] = None
    
    # Proxy Providers
    PROXY6_API_KEY: Optional[str] = None
    
    # Storage
    STORAGE_PATH: Path = Path("./storage")
    TDATA_PATH: Path = Path("./storage/tdata")
    LOGS_PATH: Path = Path("./storage/logs")
    
    # Whitelist
    WHITELISTED_IPS: str = "127.0.0.1,localhost"
    
    # CORS
    CORS_ORIGINS: List[str] = ["http://localhost:3000", "http://localhost:5173"]
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"  # Игнорируем лишние поля
    )
    
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        # Создаём директории если их нет
        self.STORAGE_PATH.mkdir(parents=True, exist_ok=True)
        self.TDATA_PATH.mkdir(parents=True, exist_ok=True)
        self.LOGS_PATH.mkdir(parents=True, exist_ok=True)
    
    @property
    def whitelisted_ips_list(self) -> List[str]:
        """Получить список IP из строки"""
        return [ip.strip() for ip in self.WHITELISTED_IPS.split(",") if ip.strip()]
    
    # Telegram Bot
    TELEGRAM_BOT_TOKEN: Optional[str] = None


# Глобальный экземпляр настроек
settings = Settings()