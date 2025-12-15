from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List


class BaseBrowserClient(ABC):
    """Базовый класс для интеграции с браузерами"""
    
    def __init__(self, api_key: str, base_url: str = None):
        self.api_key = api_key
        self.base_url = base_url
    
    @abstractmethod
    async def create_profile(self, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        """Создать профиль браузера"""
        pass
    
    @abstractmethod
    async def delete_profile(self, profile_id: str) -> bool:
        """Удалить профиль браузера"""
        pass
    
    @abstractmethod
    async def update_profile(self, profile_id: str, profile_data: Dict[str, Any]) -> Dict[str, Any]:
        """Обновить профиль браузера"""
        pass
    
    @abstractmethod
    async def get_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        """Получить информацию о профиле"""
        pass
    
    @abstractmethod
    async def launch_profile(self, profile_id: str) -> Dict[str, Any]:
        """Запустить профиль браузера"""
        pass
    
    @abstractmethod
    async def close_profile(self, profile_id: str) -> bool:
        """Закрыть профиль браузера"""
        pass
    
    @abstractmethod
    async def get_profiles(self) -> List[Dict[str, Any]]:
        """Получить все профили"""
        pass
