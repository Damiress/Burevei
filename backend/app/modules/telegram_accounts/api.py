from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
from datetime import datetime

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.telegram_accounts.schemas import (
    TelegramAccountCreate,
    TelegramAccountUpdate,
    TelegramAccountResponse,
    TelegramSessionCreate,
    TelegramSessionResponse,
    TDATAExportRequest,
    TDATAExportResponse,
)
from app.modules.telegram_accounts.service import TelegramAccountService
from loguru import logger


router = APIRouter(prefix="/telegram-accounts", tags=["Telegram Accounts"])


@router.post("/", response_model=TelegramAccountResponse, status_code=status.HTTP_201_CREATED)
async def create_telegram_account(
    account_data: TelegramAccountCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Создать новый Telegram аккаунт (шаг 1: отправка кода)
    
    - **phone_number**: Номер телефона в международном формате (+1234567890)
    - **api_id**: (опционально) Свой Telegram API ID
    - **api_hash**: (опционально) Свой Telegram API Hash
    - **notes**: (опционально) Заметки об аккаунте
    
    После создания вам придёт SMS/Telegram с кодом.
    Используйте endpoint POST /verify для завершения регистрации.
    """
    service = TelegramAccountService(db)
    
    # Создаём аккаунт и отправляем код
    account, phone_code_hash = await service.create_account(
        user_id=current_user.id,
        account_data=account_data
    )
    
    logger.info(
        f"TG account created for user {current_user.username}, "
        f"account_id: {account.id}, phone_code_hash stored in session"
    )
    
    # NOTE: phone_code_hash нужно где-то сохранить для следующего запроса
    # Варианты:
    # 1. Временно в Redis с TTL 5 минут
    # 2. В session_string (зашифрованно)
    # 3. Вернуть клиенту и клиент отправит обратно
    
    # Пока для простоты возвращаем в response (в продакшне лучше использовать Redis)
    response = TelegramAccountResponse.model_validate(account)
    
    # Добавляем phone_code_hash в notes (временно, для упрощения)
    # В продакшне: храните в Redis с ключом f"tg_code_hash:{account.id}"
    account.notes = f"PHONE_CODE_HASH:{phone_code_hash}"
    await db.commit()
    
    return response


@router.post("/verify", response_model=TelegramSessionResponse)
async def verify_telegram_code(
    session_data: TelegramSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Завершить создание аккаунта (шаг 2: верификация кода)
    
    - **account_id**: ID аккаунта (из предыдущего запроса)
    - **phone_code**: Код из SMS/Telegram (5-6 цифр)
    - **password_2fa**: (опционально) Пароль 2FA если включен
    
    После успешной верификации аккаунт станет ACTIVE.
    """
    service = TelegramAccountService(db)
    
    # Получаем аккаунт
    account = await service.get_by_id(session_data.account_id, current_user.id)
    
    # Извлекаем phone_code_hash из notes (временное решение)
    if not account.notes or not account.notes.startswith("PHONE_CODE_HASH:"):
        raise ValueError("Phone code hash not found. Please create account again.")
    
    phone_code_hash = account.notes.replace("PHONE_CODE_HASH:", "")
    
    # Верифицируем код
    verified_account = await service.verify_code_and_complete(
        account_id=session_data.account_id,
        user_id=current_user.id,
        phone_code=session_data.phone_code,
        phone_code_hash=phone_code_hash,
        password_2fa=session_data.password_2fa,
    )
    
    # Очищаем notes
    verified_account.notes = None
    await db.commit()
    
    logger.info(f"TG account {verified_account.id} verified successfully")
    
    return TelegramSessionResponse(
        success=True,
        message="Account verified successfully",
        account_id=verified_account.id,
    )


@router.get("/", response_model=List[TelegramAccountResponse])
async def get_my_telegram_accounts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить все свои Telegram аккаунты
    
    Возвращает список всех аккаунтов текущего пользователя.
    """
    service = TelegramAccountService(db)
    accounts = await service.get_user_accounts(current_user.id)
    
    return [TelegramAccountResponse.model_validate(acc) for acc in accounts]


@router.get("/{account_id}", response_model=TelegramAccountResponse)
async def get_telegram_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить информацию об аккаунте
    
    - **account_id**: ID аккаунта
    """
    service = TelegramAccountService(db)
    account = await service.get_by_id(account_id, current_user.id)
    
    return TelegramAccountResponse.model_validate(account)


@router.patch("/{account_id}", response_model=TelegramAccountResponse)
async def update_telegram_account(
    account_id: int,
    update_data: TelegramAccountUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Обновить информацию об аккаунте
    
    - **account_id**: ID аккаунта
    - **username**: Новый username (опционально)
    - **first_name**: Новое имя (опционально)
    - **last_name**: Новая фамилия (опционально)
    - **notes**: Новые заметки (опционально)
    - **status**: Новый статус (опционально)
    """
    service = TelegramAccountService(db)
    account = await service.update_account(account_id, current_user.id, update_data)
    
    return TelegramAccountResponse.model_validate(account)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_telegram_account(
    account_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Удалить Telegram аккаунт
    
    - **account_id**: ID аккаунта
    
    ВНИМАНИЕ: Это действие необратимо!
    """
    service = TelegramAccountService(db)
    await service.delete_account(account_id, current_user.id)
    
    logger.info(f"TG account {account_id} deleted by user {current_user.username}")
    
    return None


@router.post("/export-tdata", response_model=TDATAExportResponse)
async def export_tdata(
    export_request: TDATAExportRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Экспортировать TDATA аккаунта
    
    - **account_id**: ID аккаунта
    
    Возвращает TDATA в base64 формате.
    Расшифруйте на клиенте и сохраните в папку tdata.
    """
    service = TelegramAccountService(db)
    
    # Получаем аккаунт
    account = await service.get_by_id(export_request.account_id, current_user.id)
    
    # Экспортируем TDATA
    tdata_base64 = await service.export_tdata(export_request.account_id, current_user.id)
    
    logger.info(f"TDATA exported for account {account.id} by user {current_user.username}")
    
    return TDATAExportResponse(
        account_id=account.id,
        phone_number=account.phone_number,
        tdata_base64=tdata_base64,
        exported_at=datetime.utcnow(),
    )