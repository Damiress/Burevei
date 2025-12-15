import asyncio
from typing import Optional, Tuple
from telethon import TelegramClient
from telethon.errors import (
    PhoneCodeInvalidError,
    PhoneCodeExpiredError,
    SessionPasswordNeededError,
    PasswordHashInvalidError,
)
from telethon.sessions import StringSession
from loguru import logger

from app.core.config import settings
from app.core.exceptions import ValidationError, UnauthorizedError


class TelethonService:
    """Сервис для работы с Telegram через Telethon"""
    
    def __init__(self, api_id: Optional[int] = None, api_hash: Optional[str] = None):
        """
        Инициализация Telethon клиента
        
        Args:
            api_id: Telegram API ID (если None, используется из settings)
            api_hash: Telegram API Hash (если None, используется из settings)
        """
        self.api_id = api_id or settings.TELEGRAM_API_ID
        self.api_hash = api_hash or settings.TELEGRAM_API_HASH
        
        if not self.api_id or not self.api_hash:
            raise ValueError("Telegram API credentials not configured")
    
    async def send_code(self, phone_number: str) -> Tuple[str, str]:
        """
        Отправить код авторизации на номер телефона
        
        Args:
            phone_number: Номер телефона в международном формате (+1234567890)
        
        Returns:
            Tuple[session_string, phone_code_hash]: Строка сессии и хэш кода
        """
        logger.info(f"Sending code to {phone_number}")
        
        # Создаём клиента с новой сессией
        client = TelegramClient(StringSession(), self.api_id, self.api_hash)
        
        try:
            await client.connect()
            
            # Отправляем код
            result = await client.send_code_request(phone_number)
            
            # Получаем строку сессии
            session_string = client.session.save()
            phone_code_hash = result.phone_code_hash
            
            logger.info(f"Code sent successfully to {phone_number}")
            
            return session_string, phone_code_hash
            
        except Exception as e:
            logger.error(f"Error sending code to {phone_number}: {e}")
            raise ValidationError(f"Failed to send code: {str(e)}")
        finally:
            await client.disconnect()
    
    async def verify_code(
        self,
        phone_number: str,
        phone_code: str,
        phone_code_hash: str,
        session_string: str,
        password_2fa: Optional[str] = None
    ) -> Tuple[str, dict]:
        """
        Проверить код авторизации и завершить авторизацию
        
        Args:
            phone_number: Номер телефона
            phone_code: Код из SMS/Telegram
            phone_code_hash: Хэш кода (получен при send_code)
            session_string: Строка сессии (получена при send_code)
            password_2fa: Пароль 2FA (если включен)
        
        Returns:
            Tuple[session_string, user_data]: Финальная строка сессии и данные пользователя
        """
        logger.info(f"Verifying code for {phone_number}")
        
        # Создаём клиента с существующей сессией
        client = TelegramClient(StringSession(session_string), self.api_id, self.api_hash)
        
        try:
            await client.connect()
            
            try:
                # Пробуем авторизоваться с кодом
                await client.sign_in(
                    phone=phone_number,
                    code=phone_code,
                    phone_code_hash=phone_code_hash
                )
                
            except SessionPasswordNeededError:
                # Требуется 2FA пароль
                if not password_2fa:
                    raise UnauthorizedError("2FA password required")
                
                try:
                    await client.sign_in(password=password_2fa)
                except PasswordHashInvalidError:
                    raise UnauthorizedError("Invalid 2FA password")
            
            except PhoneCodeInvalidError:
                raise ValidationError("Invalid phone code")
            
            except PhoneCodeExpiredError:
                raise ValidationError("Phone code expired, request a new one")
            
            # Получаем информацию о пользователе
            me = await client.get_me()
            
            user_data = {
                "telegram_id": str(me.id),
                "username": me.username,
                "first_name": me.first_name,
                "last_name": me.last_name,
                "phone": me.phone,
                "is_premium": me.premium if hasattr(me, 'premium') else False,
            }
            
            # Получаем финальную строку сессии
            final_session_string = client.session.save()
            
            logger.info(f"Successfully authorized {phone_number} (TG ID: {me.id})")
            
            return final_session_string, user_data
            
        except Exception as e:
            logger.error(f"Error verifying code for {phone_number}: {e}")
            raise
        finally:
            await client.disconnect()
    
    async def check_session_valid(self, session_string: str) -> bool:
        """
        Проверить валидность сессии
        
        Args:
            session_string: Строка сессии
        
        Returns:
            bool: True если сессия валидна
        """
        client = TelegramClient(StringSession(session_string), self.api_id, self.api_hash)
        
        try:
            await client.connect()
            
            # Пробуем получить информацию о себе
            me = await client.get_me()
            
            if me:
                logger.info(f"Session valid for TG ID: {me.id}")
                return True
            
            return False
            
        except Exception as e:
            logger.warning(f"Session validation failed: {e}")
            return False
        finally:
            await client.disconnect()
    
    async def export_session_to_tdata(self, session_string: str) -> bytes:
        """
        Экспортировать сессию в формат TDATA
        
        NOTE: Telethon не поддерживает прямой экспорт в TDATA.
        TDATA - это формат Telegram Desktop.
        
        Для полноценной работы с TDATA нужно использовать:
        - opentele (библиотека для конвертации)
        - или напрямую работать с Telegram Desktop
        
        Пока возвращаем session_string как есть.
        """
        # TODO: Реализовать экспорт в TDATA через opentele
        logger.warning("TDATA export not fully implemented, returning session string")
        return session_string.encode('utf-8')