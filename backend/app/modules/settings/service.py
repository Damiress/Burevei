from typing import Optional, Tuple
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from loguru import logger

from app.modules.settings.models import NamingSetting, SettingLevel, NamingMode
from app.modules.auth.models import User, UserRole
from app.core.exceptions import ForbiddenError


class NamingSettingsService:
    """Сервис для работы с настройками нейминга"""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def resolve_naming_mode(self, user: User) -> Tuple[NamingMode, bool]:
        """
        Определить режим нейминга для пользователя
        
        Проверяет настройки в порядке приоритета:
        1. User level (если enforce=True)
        2. Team level
        3. Office level
        4. Organization level
        5. Global level
        6. Default (db_only)
        
        Returns:
            Tuple[NamingMode, enforced]: Режим и флаг принудительного применения
        """
        
        # 1. Настройки пользователя
        if user.id:
            setting = await self._get_setting(SettingLevel.USER, user.id)
            if setting:
                logger.debug(f"User {user.id} naming mode: {setting.naming_mode} (enforced={setting.enforce})")
                return setting.naming_mode, setting.enforce
        
        # 2. Настройки команды
        if user.team_id:
            setting = await self._get_setting(SettingLevel.TEAM, user.team_id)
            if setting:
                logger.debug(f"Team {user.team_id} naming mode: {setting.naming_mode}")
                return setting.naming_mode, setting.enforce
        
        # 3. Настройки офиса
        if user.team_id:
            # Получаем офис через команду
            stmt = select(User).where(User.id == user.id)
            result = await self.db.execute(stmt)
            user_obj = result.scalar_one_or_none()
            
            if user_obj and user_obj.team and user_obj.team.office_id:
                setting = await self._get_setting(SettingLevel.OFFICE, user_obj.team.office_id)
                if setting:
                    logger.debug(f"Office naming mode: {setting.naming_mode}")
                    return setting.naming_mode, setting.enforce
        
        # 4. Настройки организации
        if user.organization_id:
            setting = await self._get_setting(SettingLevel.ORGANIZATION, user.organization_id)
            if setting:
                logger.debug(f"Organization {user.organization_id} naming mode: {setting.naming_mode}")
                return setting.naming_mode, setting.enforce
        
        # 5. Глобальные настройки
        setting = await self._get_setting(SettingLevel.GLOBAL, None)
        if setting:
            logger.debug(f"Global naming mode: {setting.naming_mode}")
            return setting.naming_mode, setting.enforce
        
        # 6. Default
        logger.debug("Using default naming mode: db_only")
        return NamingMode.DB_ONLY, False
    
    async def set_naming_mode(
        self,
        requester: User,
        level: SettingLevel,
        entity_id: Optional[int],
        naming_mode: NamingMode,
        enforce: bool = True
    ) -> NamingSetting:
        """
        Установить режим нейминга для уровня
        
        Args:
            requester: Пользователь, устанавливающий настройку
            level: Уровень (global, organization, office, team, user)
            entity_id: ID сущности (для team, office, organization, user)
            naming_mode: Режим нейминга
            enforce: Принудительное применение
        
        Returns:
            NamingSetting: Созданная настройка
        """
        
        # Проверка прав
        if not await self._check_permission(requester, level, entity_id):
            raise ForbiddenError("Insufficient permissions to set naming mode")
        
        # Проверяем существующую настройку
        existing = await self._get_setting(level, entity_id)
        
        if existing:
            # Обновляем
            existing.naming_mode = naming_mode
            existing.enforce = enforce
            existing.set_by_user_id = requester.id
            await self.db.commit()
            await self.db.refresh(existing)
            
            logger.info(f"Updated naming setting: {level}:{entity_id} = {naming_mode} by user {requester.id}")
            return existing
        else:
            # Создаём новую
            setting = NamingSetting(
                level=level,
                entity_id=entity_id,
                naming_mode=naming_mode,
                enforce=enforce,
                set_by_user_id=requester.id
            )
            
            self.db.add(setting)
            await self.db.commit()
            await self.db.refresh(setting)
            
            logger.info(f"Created naming setting: {level}:{entity_id} = {naming_mode} by user {requester.id}")
            return setting
    
    async def _get_setting(
        self,
        level: SettingLevel,
        entity_id: Optional[int]
    ) -> Optional[NamingSetting]:
        """Получить настройку для уровня"""
        
        stmt = select(NamingSetting).where(
            NamingSetting.level == level
        )
        
        if entity_id is not None:
            stmt = stmt.where(NamingSetting.entity_id == entity_id)
        else:
            stmt = stmt.where(NamingSetting.entity_id.is_(None))
        
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def _check_permission(
        self,
        user: User,
        level: SettingLevel,
        entity_id: Optional[int]
    ) -> bool:
        """Проверить права на изменение настройки"""
        
        role_level = UserRole.get_hierarchy_level(user.role)
        
        # Owner может всё
        if user.role == UserRole.OWNER:
            return True
        
        # Super Admin может управлять своей организацией
        if user.role == UserRole.SUPER_ADMIN:
            if level == SettingLevel.GLOBAL:
                return False
            if level == SettingLevel.ORGANIZATION:
                return entity_id == user.organization_id
            # Для office/team нужна проверка принадлежности к организации
            return True
        
        # Admin может управлять своим офисом
        if user.role == UserRole.ADMIN:
            if level in (SettingLevel.GLOBAL, SettingLevel.ORGANIZATION):
                return False
            if level == SettingLevel.OFFICE:
                # Проверяем что это его офис
                stmt = select(User).where(User.id == user.id)
                result = await self.db.execute(stmt)
                user_obj = result.scalar_one_or_none()
                if user_obj and user_obj.managed_office:
                    return user_obj.managed_office.id == entity_id
                return False
            return True
        
        # Head может управлять своими командами
        if user.role == UserRole.HEAD:
            if level in (SettingLevel.GLOBAL, SettingLevel.ORGANIZATION, SettingLevel.OFFICE):
                return False
            if level == SettingLevel.TEAM:
                # Проверяем что он head этой команды
                stmt = select(User).where(User.id == user.id)
                result = await self.db.execute(stmt)
                user_obj = result.scalar_one_or_none()
                if user_obj:
                    headed_team_ids = [t.id for t in user_obj.headed_teams]
                    return entity_id in headed_team_ids
                return False
            return False
        
        # IT может управлять глобальными настройками
        if user.role in (UserRole.IT, UserRole.SENIOR_IT):
            return level == SettingLevel.GLOBAL
        
        # Остальные не могут менять настройки
        return False