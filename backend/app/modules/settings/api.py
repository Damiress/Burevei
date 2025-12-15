from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.settings.schemas import (
    NamingSettingCreate,
    NamingSettingResponse,
    UserNamingModeResponse
)
from app.modules.settings.service import NamingSettingsService
from loguru import logger


router = APIRouter(prefix="/settings", tags=["Settings"])


@router.get("/naming/my-mode", response_model=UserNamingModeResponse)
async def get_my_naming_mode(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить режим нейминга для текущего пользователя
    
    Возвращает режим, который применяется к пользователю с учётом иерархии.
    """
    service = NamingSettingsService(db)
    naming_mode, enforced = await service.resolve_naming_mode(current_user)
    
    return UserNamingModeResponse(
        naming_mode=naming_mode,
        enforced=enforced,
        source_level="calculated"
    )


@router.post("/naming", response_model=NamingSettingResponse, status_code=status.HTTP_201_CREATED)
async def set_naming_mode(
    setting_data: NamingSettingCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Установить режим нейминга для уровня
    
    Требуемые права:
    - **Owner**: может устанавливать для любого уровня
    - **Super Admin**: для своей организации и ниже
    - **Admin**: для своего офиса и ниже
    - **Head**: для своих команд
    - **IT/Senior IT**: только глобальные настройки
    """
    service = NamingSettingsService(db)
    
    setting = await service.set_naming_mode(
        requester=current_user,
        level=setting_data.level,
        entity_id=setting_data.entity_id,
        naming_mode=setting_data.naming_mode,
        enforce=setting_data.enforce
    )
    
    logger.info(
        f"User {current_user.username} set naming mode: "
        f"{setting_data.level}:{setting_data.entity_id} = {setting_data.naming_mode}"
    )
    
    return NamingSettingResponse.model_validate(setting)