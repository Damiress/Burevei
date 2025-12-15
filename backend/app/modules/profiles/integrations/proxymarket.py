import httpx
from typing import Dict
from loguru import logger
from app.core.exceptions import ValidationError


class ProxymarketClient:
    """Клиент для Proxymarket API"""
    
    # ← ИСПРАВЛЕННЫЙ URL из твоего примера
    BASE_URL = "https://api.dashboard.proxy.market/dev-api"
    
    def __init__(self, api_key: str):
        self.api_key = api_key.strip()
        self.headers = {
            "X-Api-Key": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "curl/8.5.0"
        }
    
    async def buy_proxy(self, country: str = "RU", proxy_type: str = "http", duration_days: int = 30) -> Dict:
        """Купить прокси (на самом деле берём из списка существующих)"""
        logger.info(f"Fetching proxy from Proxymarket")
        
        # Используем endpoint list как в твоём примере
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                # Список прокси
                list_response = await client.post(
                    f"{self.BASE_URL}/list/{self.api_key}",
                    json={
                        "type": "ipv4",
                        "proxy_type": "server",
                        "page": 1,
                        "page_size": 50,
                        "sort": 0
                    },
                    headers=self.headers
                )
                
                list_response.raise_for_status()
                list_data = list_response.json()
                
                logger.debug(f"Proxymarket response: {list_data}")
                
                if not list_data.get("success"):
                    raise ValidationError("Proxymarket API returned success=false")
                
                # Извлекаем прокси
                proxy_list = list_data.get("list", {}).get("data", [])
                
                if not proxy_list:
                    raise ValidationError("No proxies available in Proxymarket")
                
                # Берём первый доступный
                proxy = proxy_list[0]
                
                host = str(proxy.get("ip") or "").strip()
                port = str(proxy.get("http_port") or "").strip()
                username = str(proxy.get("login") or "").strip()
                password = str(proxy.get("password") or "").strip()
                
                if not host or not port:
                    raise ValidationError("Invalid proxy data from Proxymarket")
                
                logger.info(f"Proxy fetched: {host}:{port}")
                
                return {
                    "id": str(proxy.get("id", "")),
                    "host": host,
                    "port": port,
                    "username": username,
                    "password": password,
                    "country": country
                }
                
            except httpx.HTTPStatusError as e:
                logger.error(f"Proxymarket API HTTP error: {e.response.text}")
                raise ValidationError(f"Proxymarket error: {e.response.text}")
            except Exception as e:
                logger.error(f"Proxymarket error: {e}")
                raise ValidationError(f"Proxymarket error: {str(e)}")
    
    async def check_proxy(self, proxy_id: str) -> Dict:
        """Проверить прокси (заглушка)"""
        return {"status": "active", "response_time_ms": 150}
    
    async def list_proxies(self) -> list:
        """Список всех прокси"""
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.BASE_URL}/list/{self.api_key}",
                    json={
                        "type": "ipv4",
                        "proxy_type": "server",
                        "page": 1,
                        "page_size": 100,
                        "sort": 0
                    },
                    headers=self.headers
                )
                response.raise_for_status()
                data = response.json()
                
                if data.get("success"):
                    return data.get("list", {}).get("data", [])
                return []
                
            except Exception as e:
                logger.error(f"Error listing proxies: {e}")
                return []