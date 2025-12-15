from typing import List, Optional, Tuple
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from loguru import logger
import base64

from app.modules.telegram_accounts.models import TelegramAccount, TelegramAccountStatus
from app.modules.telegram_accounts.schemas import TelegramAccountCreate, TelegramAccountUpdate
from app.modules.telegram_accounts.integrations.telethon_client import TelethonService
from app.core.security import encrypt_data, decrypt_data
from app.core.exceptions import NotFoundError, ValidationError, ForbiddenError


class TelegramAccountService:
    """Сервис для работы с Telegram аккаунтами"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_account(
        self, 
        user_id: int, 
        account_data: TelegramAccountCreate
    ) -> Tuple[TelegramAccount, str]:
        """
        Создать новый Telegram аккаунт и отправить код
        
        Args:
            user_id: ID пользователя
            account_data: Данные для создания аккаунта
        
        Returns:
            Tuple[TelegramAccount, phone_code_hash]: Аккаунт и хэш кода для верификации
        """
        logger.info(f"Creating TG account for user {user_id}, phone: {account_data.phone_number}")
        
        # Проверяем что номер не занят
        existing = await self._get_by_phone(account_data.phone_number)
        if existing:
            raise ValidationError("Phone number already registered")
        
        # Создаём Telethon сервис
        telethon = TelethonService(
            api_id=account_data.api_id,
            api_hash=account_data.api_hash
        )
        
        try:
            # Отправляем код
            session_string, phone_code_hash = await telethon.send_code(account_data.phone_number)
            
            # Создаём запись в БД
            account = TelegramAccount(
                user_id=user_id,
                phone_number=account_data.phone_number,
                status=TelegramAccountStatus.CREATING,
                notes=account_data.notes,
                api_id=account_data.api_id,
                api_hash=account_data.api_hash,
                # Временно храним session_string (зашифрованный)
                session_string=encrypt_data(session_string),
            )
            
            self.db.add(account)
            await self.db.commit()
            await self.db.refresh(account)
            
            logger.info(f"TG account created with ID: {account.id}")
            
            return account, phone_code_hash
            
        except Exception as e:
            logger.error(f"Failed to create TG account: {e}")
            raise
    
    async def verify_code_and_complete(
        self,
        account_id: int,
        user_id: int,
        phone_code: str,
        phone_code_hash: str,
        password_2fa: Optional[str] = None
    ) -> TelegramAccount:
        """
        Проверить код и завершить создание аккаунта
        
        Args:
            account_id: ID аккаунта
            user_id: ID пользователя (для проверки владельца)
            phone_code: Код из SMS/Telegram
            phone_code_hash: Хэш кода
            password_2fa: Пароль 2FA (если есть)
        
        Returns:
            TelegramAccount: Обновлённый аккаунт
        """
        logger.info(f"Verifying code for account {account_id}")
        
        # Получаем аккаунт
        account = await self.get_by_id(account_id, user_id)
        
        if account.status != TelegramAccountStatus.CREATING:
            raise ValidationError("Account is not in CREATING status")
        
        # Расшифровываем session_string
        session_string = decrypt_data(account.session_string)
        
        # Создаём Telethon сервис
        telethon = TelethonService(
            api_id=account.api_id,
            api_hash=account.api_hash
        )
        
        try:
            # Верифицируем код
            final_session, user_data = await telethon.verify_code(
                phone_number=account.phone_number,
                phone_code=phone_code,
                phone_code_hash=phone_code_hash,
                session_string=session_string,
                password_2fa=password_2fa
            )
            
            # Обновляем аккаунт
            account.session_string = encrypt_data(final_session)
            account.telegram_id = user_data["telegram_id"]
            account.username = user_data.get("username")
            account.first_name = user_data.get("first_name")
            account.last_name = user_data.get("last_name")
            account.is_premium = user_data.get("is_premium", False)
            account.is_2fa_enabled = password_2fa is not None
            account.status = TelegramAccountStatus.ACTIVE
            account.last_activity = datetime.utcnow().isoformat()
            
            await self.db.commit()
            await self.db.refresh(account)
            
            logger.info(f"Account {account_id} verified successfully")
            
            return account
            
        except Exception as e:
            # Обновляем статус на ERROR
            account.status = TelegramAccountStatus.ERROR
            await self.db.commit()
            
            logger.error(f"Failed to verify code for account {account_id}: {e}")
            raise
    
    async def export_tdata(self, account_id: int, user_id: int) -> str:
        """
        Экспортировать TDATA аккаунта (в base64)
        
        Args:
            account_id: ID аккаунта
            user_id: ID пользователя (для проверки владельца)
        
        Returns:
            str: TDATA в base64
        """
        logger.info(f"Exporting TDATA for account {account_id}")
        
        # Получаем аккаунт
        account = await self.get_by_id(account_id, user_id)
        
        if account.status != TelegramAccountStatus.ACTIVE:
            raise ValidationError("Account must be ACTIVE to export TDATA")
        
        # Расшифровываем session
        session_string = decrypt_data(account.session_string)
        
        # Создаём Telethon сервис
        telethon = TelethonService(
            api_id=account.api_id,
            api_hash=account.api_hash
        )
        
        try:
            # Экспортируем в TDATA
            tdata_bytes = await telethon.export_session_to_tdata(session_string)
            
            # Шифруем и конвертируем в base64
            tdata_encrypted = encrypt_data(tdata_bytes.decode('utf-8'))
            tdata_base64 = base64.b64encode(tdata_encrypted.encode('utf-8')).decode('utf-8')
            
            # Сохраняем в БД
            account.tdata_encrypted = tdata_encrypted
            await self.db.commit()
            
            logger.info(f"TDATA exported for account {account_id}")
            
            return tdata_base64
            
        except Exception as e:
            logger.error(f"Failed to export TDATA for account {account_id}: {e}")
            raise
    
    async def get_by_id(self, account_id: int, user_id: int) -> TelegramAccount:
        """
        Получить аккаунт по ID
        
        Args:
            account_id: ID аккаунта
            user_id: ID пользователя (для проверки владельца)
        
        Returns:
            TelegramAccount
        """
        stmt = select(TelegramAccount).where(TelegramAccount.id == account_id)
        result = await self.db.execute(stmt)
        account = result.scalar_one_or_none()
        
        if not account:
            raise NotFoundError("Telegram account not found")
        
        # Проверяем что пользователь владелец
        if account.user_id != user_id:
            raise ForbiddenError("Access denied to this account")
        
        return account
    
    async def get_user_accounts(self, user_id: int) -> List[TelegramAccount]:
        """
        Получить все аккаунты пользователя
        
        Args:
            user_id: ID пользователя
        
        Returns:
            List[TelegramAccount]
        """
        stmt = select(TelegramAccount).where(TelegramAccount.user_id == user_id)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def update_account(
        self, 
        account_id: int, 
        user_id: int, 
        update_data: TelegramAccountUpdate
    ) -> TelegramAccount:
        """
        Обновить аккаунт
        
        Args:
            account_id: ID аккаунта
            user_id: ID пользователя
            update_data: Данные для обновления
        
        Returns:
            TelegramAccount
        """
        account = await self.get_by_id(account_id, user_id)
        
        # Обновляем поля
        update_dict = update_data.model_dump(exclude_unset=True)
        for field, value in update_dict.items():
            setattr(account, field, value)
        
        await self.db.commit()
        await self.db.refresh(account)
        
        logger.info(f"Account {account_id} updated")
        
        return account
    
    async def delete_account(self, account_id: int, user_id: int) -> bool:
        """
        Удалить аккаунт
        
        Args:
            account_id: ID аккаунта
            user_id: ID пользователя
        
        Returns:
            bool: True если удалён
        """
        account = await self.get_by_id(account_id, user_id)
        
        await self.db.delete(account)
        await self.db.commit()
        
        logger.info(f"Account {account_id} deleted")
        
        return True
    
    # ============ PRIVATE METHODS ============
    
    async def _get_by_phone(self, phone_number: str) -> Optional[TelegramAccount]:
        """Получить аккаунт по номеру телефона"""
        stmt = select(TelegramAccount).where(TelegramAccount.phone_number == phone_number)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()