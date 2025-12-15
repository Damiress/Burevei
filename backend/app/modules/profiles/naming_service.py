from typing import Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.modules.profiles.models import BrowserProfile
import re


class ProfileNamingService:
    """Сервис для генерации имён профилей"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def generate_name(
        self,
        user_id: int,
        profile_username: str,
        city: str,
        special_mark: Optional[str] = None
    ) -> Tuple[str, int]:
        """
        Генерирует имя профиля: Имя_Город_№_Пометка
        
        Пример: Vasiliy865_msk_5_X
        """
        # Валидация
        if not re.match(r'^[a-zA-Zа-яА-ЯёЁ0-9_-]+$', profile_username):
            raise ValueError("Invalid username format")
        
        if not re.match(r'^[a-zA-Zа-яА-ЯёЁ]+$', city):
            raise ValueError("Invalid city format")
        
        # Нормализуем город
        city = city.lower()
        
        # Получаем количество профилей с таким же username и городом
        stmt = select(func.count(BrowserProfile.id)).where(
            BrowserProfile.user_id == user_id,
            BrowserProfile.profile_username == profile_username,
            BrowserProfile.city == city
        )
        result = await self.db.execute(stmt)
        count = result.scalar()
        
        # Порядковый номер
        sequence_number = count + 1
        
        # Пометка
        mark = special_mark if special_mark else "X"
        
        # Собираем имя
        name = f"{profile_username}_{city}_{sequence_number}_{mark}"
        
        return name, sequence_number
    
    @staticmethod
    def parse_name(name: str) -> dict:
        """Парсит имя профиля обратно"""
        parts = name.split("_")
        
        if len(parts) < 4:
            raise ValueError("Invalid profile name format")
        
        return {
            "username": parts[0],
            "city": parts[1],
            "sequence": int(parts[2]),
            "mark": parts[3] if len(parts) == 4 else "_".join(parts[3:])
        }