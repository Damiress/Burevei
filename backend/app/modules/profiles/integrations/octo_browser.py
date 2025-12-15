import httpx
from typing import Dict, Optional, List, Any

from loguru import logger
from app.modules.profiles.integrations.base import BaseBrowserClient
from app.core.exceptions import ValidationError


class OctoBrowserClient(BaseBrowserClient):
    """Клиент для Octo Browser API"""

    BASE_URL = "https://app.octobrowser.net/api/v2/automation"

    def __init__(self, api_token: str):
        self.api_token = api_token
        self.headers = {
            "X-Octo-Api-Token": api_token.strip(),
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "Burevei/1.0.5",
        }

    # ---------------- Normalizers ----------------
    def _normalize_geolocation(self, profile_data: Dict) -> Dict:
        fp = profile_data.setdefault("fingerprint", {})
        geo = fp.get("geolocation")

        if not isinstance(geo, dict):
            return profile_data

        if geo.get("type") != "manual":
            return profile_data

        # уже правильный формат
        if isinstance(geo.get("data"), dict):
            return profile_data

        # если вдруг пришёл плоский manual — упакуем в data
        if all(k in geo for k in ("latitude", "longitude")):
            fp["geolocation"] = {
                "type": "manual",
                "data": {
                    "latitude": float(geo["latitude"]),
                    "longitude": float(geo["longitude"]),
                    "accuracy": int(geo.get("accuracy", 100)),
                },
            }
            return profile_data

        return profile_data

    def _normalize_languages(self, profile_data: Dict) -> Dict:
        fp = profile_data.setdefault("fingerprint", {})
        raw = fp.get("languages")

        # В Octo languages должен быть объект {"type":"ip"} или {"type":"manual","data":[...]}
        if isinstance(raw, dict):
            # фикс старого {"type":"manual","value":[...]}
            if raw.get("type") == "manual" and "value" in raw and "data" not in raw:
                fp["languages"] = {"type": "manual", "data": raw["value"]}
            return profile_data

        if isinstance(raw, str):
            langs = [x.strip() for x in raw.split(",") if x.strip()]
            fp["languages"] = {"type": "manual", "data": langs} if langs else {"type": "ip"}
            return profile_data

        if isinstance(raw, list):
            fp["languages"] = {"type": "manual", "data": raw} if raw else {"type": "ip"}
            return profile_data

        fp["languages"] = {"type": "ip"}
        return profile_data

    def _normalize_timezone(self, profile_data: Dict) -> Dict:
        fp = profile_data.setdefault("fingerprint", {})
        raw = fp.get("timezone")

        # В Octo timezone: {"type":"ip"} или {"type":"manual","data":"Europe/Moscow"}
        if isinstance(raw, dict):
            # фикс старого {"type":"manual","value":"..."}
            if raw.get("type") == "manual" and "value" in raw and "data" not in raw:
                fp["timezone"] = {"type": "manual", "data": raw["value"]}
            return profile_data

        if isinstance(raw, str) and raw.strip():
            fp["timezone"] = {"type": "manual", "data": raw.strip()}
            return profile_data

        fp["timezone"] = {"type": "ip"}
        return profile_data

    def _normalize_screen(self, profile_data: Dict) -> Dict:
        """
        ВАЖНО: В API v2 fingerprint.screen — СТРОКА вида "1920x1080".
        Никаких {"type":"ip"} / {"type":"manual"} тут быть не должно.

        Поэтому:
        - если screen уже строка -> оставляем как есть
        - если screen отсутствует -> ставим безопасный дефолт "1920x1080"
        """
        fp = profile_data.setdefault("fingerprint", {})

        scr = fp.get("screen")
        if isinstance(scr, str) and "x" in scr:
            fp["screen"] = scr.strip()
            return profile_data

        # иногда кто-то мог передать screen как dict — ломает Octo
        if isinstance(scr, dict):
            fp["screen"] = "1920x1080"
            return profile_data

        # если screen вообще нет
        fp["screen"] = "1920x1080"
        return profile_data

    def _normalize_webrtc(self, profile_data: Dict) -> Dict:
        """
        Допустимые значения по твоей ошибке:
        - ip
        - real
        - disable_non_proxied_udp   (то что тебе нужно)
        """
        fp = profile_data.setdefault("fingerprint", {})
        webrtc = fp.get("webrtc")

        # если уже корректно
        if isinstance(webrtc, dict) and webrtc.get("type") in {"ip", "real", "disable_non_proxied_udp"}:
            return profile_data

        # принудительно безопасный режим
        fp["webrtc"] = {"type": "disable_non_proxied_udp"}
        return profile_data

    # ---------------- API methods ----------------

    async def create_profile(self, profile_data: Dict) -> str:
        logger.info(f"Creating Octo profile: {profile_data.get('title')}")

        profile_data = self._normalize_languages(profile_data)
        profile_data = self._normalize_timezone(profile_data)
        profile_data = self._normalize_screen(profile_data)
        profile_data = self._normalize_webrtc(profile_data)
        profile_data = self._normalize_geolocation(profile_data)

        fp = profile_data.get("fingerprint", {})
        logger.debug(
            f"OCTO fingerprint.screen={fp.get('screen')}, "
            f"languages={fp.get('languages')}, timezone={fp.get('timezone')}, webrtc={fp.get('webrtc')}"
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.BASE_URL}/profiles",
                    json=profile_data,
                    headers=self.headers,
                )
                response.raise_for_status()
                data = response.json()

                logger.info(f"Octo response status: {response.status_code}")

                # вытащим UUID разными способами
                profile_uuid = None
                if isinstance(data, dict):
                    for key in ("uuid", "id", "profileUuid", "profile_id", "profileId"):
                        if key in data:
                            profile_uuid = str(data[key])
                            break

                if not profile_uuid and isinstance(data.get("data"), dict):
                    for key in ("uuid", "id", "profileUuid", "profile_id", "profileId"):
                        if key in data["data"]:
                            profile_uuid = str(data["data"][key])
                            break

                if not profile_uuid:
                    location = response.headers.get("Location") or response.headers.get("location")
                    if location:
                        tail = location.rstrip("/").split("/")[-1]
                        if tail and tail not in ("profiles",):
                            profile_uuid = tail

                if not profile_uuid:
                    logger.error(f"Cannot find profile UUID in response: {data}")
                    raise ValidationError(f"No profile UUID in Octo response. Status: {response.status_code}")

                logger.info(f"Octo profile created: {profile_uuid}")
                return profile_uuid

            except httpx.HTTPStatusError as e:
                logger.error(f"Octo API HTTP error: status={e.response.status_code}, body={e.response.text}")
                raise ValidationError(f"Octo API error {e.response.status_code}: {e.response.text}")
            except Exception as e:
                logger.error(f"Octo API error: {e}")
                raise ValidationError(f"Octo API error: {str(e)}")

    async def update_profile(self, profile_id: str, profile_data: Dict) -> bool:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.patch(
                    f"{self.BASE_URL}/profiles/{profile_id}",
                    json=profile_data,
                    headers=self.headers,
                )
                response.raise_for_status()
                return True
            except Exception as e:
                logger.error(f"Error updating Octo profile: {e}")
                return False

    async def delete_profile(self, profile_id: str) -> bool:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.delete(
                    f"{self.BASE_URL}/profiles/{profile_id}",
                    headers=self.headers,
                )
                response.raise_for_status()
                logger.info(f"Octo profile deleted: {profile_id}")
                return True
            except Exception as e:
                logger.error(f"Error deleting Octo profile: {e}")
                return False

    async def get_profile(self, profile_id: str) -> Optional[Dict]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f"{self.BASE_URL}/profiles/{profile_id}",
                    headers=self.headers,
                )
                response.raise_for_status()
                return response.json()
            except Exception:
                return None

    async def get_profiles(self) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.get(
                    f"{self.BASE_URL}/profiles",
                    headers=self.headers,
                )
                response.raise_for_status()
                data = response.json()

                if isinstance(data, dict):
                    for key in ("data", "list", "result", "items"):
                        if isinstance(data.get(key), list):
                            return data[key]
                if isinstance(data, list):
                    return data
                return []
            except Exception as e:
                logger.error(f"Error getting Octo profiles: {e}")
                return []

    async def start_profile(self, profile_id: str) -> bool:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.BASE_URL}/profiles/{profile_id}/start",
                    headers=self.headers,
                )
                response.raise_for_status()
                logger.info(f"Octo profile started: {profile_id}")
                return True
            except Exception as e:
                logger.error(f"Error starting Octo profile: {e}")
                return False

    async def stop_profile(self, profile_id: str) -> bool:
        async with httpx.AsyncClient(timeout=30.0) as client:
            try:
                response = await client.post(
                    f"{self.BASE_URL}/profiles/{profile_id}/stop",
                    headers=self.headers,
                )
                response.raise_for_status()
                logger.info(f"Octo profile stopped: {profile_id}")
                return True
            except Exception as e:
                logger.error(f"Error stopping Octo profile: {e}")
                return False

    async def launch_profile(self, profile_id: str) -> Dict[str, Any]:
        ok = await self.start_profile(profile_id)
        return {"success": ok, "profile_id": profile_id}

    async def close_profile(self, profile_id: str) -> bool:
        return await self.stop_profile(profile_id)
