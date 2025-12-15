from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.profiles.schemas import (
    BrowserProfileCreate,
    BrowserProfileResponse,
    BrowserProfileWithDetails,
    BrowserProfileUpdate
)
from app.modules.profiles.service import BrowserProfileService
from loguru import logger


router = APIRouter(prefix="/profiles", tags=["Browser Profiles"])


@router.post("/", response_model=BrowserProfileResponse, status_code=status.HTTP_201_CREATED)
async def create_profile(
    profile_data: BrowserProfileCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Создать профиль браузера
    
    Режимы нейминга:
    - **pc_hostname**: По сетевому имени ПК (старая система)
    - **db_with_pc**: БД + сетевое имя
    - **db_only**: Только БД (Имя_Город_№_Пометка)
    
    Если для вашей роли установлен enforced режим, ваш выбор будет проигнорирован.
    """
    service = BrowserProfileService(db)
    
    profile, error = await service.create_profile(current_user, profile_data)
    
    if error:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail=error)
    
    logger.info(f"Profile created by user {current_user.username}: {profile.id}")
    
    return BrowserProfileResponse.model_validate(profile)


@router.get("/", response_model=List[BrowserProfileResponse])
async def get_my_profiles(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить все свои профили"""
    service = BrowserProfileService(db)
    profiles = await service.get_user_profiles(current_user.id)
    
    return [BrowserProfileResponse.model_validate(p) for p in profiles]


@router.get("/{profile_id}", response_model=BrowserProfileResponse)
async def get_profile(
    profile_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Получить профиль по ID"""
    service = BrowserProfileService(db)
    profile = await service.get_profile_by_id(profile_id, current_user.id)
    
    return BrowserProfileResponse.model_validate(profile)