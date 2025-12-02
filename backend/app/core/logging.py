import sys
from loguru import logger
from pathlib import Path
from app.core.config import settings


def setup_logging():
    """Настройка логирования для всего приложения"""
    
    # Удаляем стандартный handler
    logger.remove()
    
    # Console handler (stdout)
    logger.add(
        sys.stdout,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        level="DEBUG" if settings.DEBUG else "INFO",
        colorize=True,
    )
    
    # File handler (все логи)
    logger.add(
        settings.LOGS_PATH / "app_{time:YYYY-MM-DD}.log",
        rotation="00:00",  # Новый файл каждый день
        retention="30 days",  # Хранить 30 дней
        compression="zip",  # Сжимать старые логи
        level="DEBUG",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
    )
    
    # Error handler (только ошибки)
    logger.add(
        settings.LOGS_PATH / "errors_{time:YYYY-MM-DD}.log",
        rotation="00:00",
        retention="90 days",
        compression="zip",
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}\n{exception}",
    )
    
    logger.info(f"Logging initialized. Environment: {settings.ENVIRONMENT}")


# Вызываем при импорте
setup_logging()