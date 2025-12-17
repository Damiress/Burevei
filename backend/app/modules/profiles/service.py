from typing import Optional, Tuple, Dict, List, Any
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from loguru import logger
import json
import inspect

import httpx

from app.modules.profiles.models import BrowserProfile, Fingerprint, Proxy, ProfileStatus
from app.modules.profiles.schemas import BrowserProfileCreate
from app.modules.profiles.naming_service import ProfileNamingService
from app.modules.profiles.fingerprint_generator import FingerprintGenerator
from app.modules.profiles.integrations.octo_browser import OctoBrowserClient
from app.modules.profiles.integrations.proxymarket import ProxymarketClient
from app.modules.settings.service import NamingSettingsService
from app.modules.auth.models import User
from app.core.config import settings
from app.core.security import encrypt_data, decrypt_data
from app.core.exceptions import NotFoundError, ForbiddenError
from sqlalchemy.orm import selectinload
from datetime import datetime
from app.core.exceptions import ValidationError


# --- Geo helpers -------------------------------------------------------------

EUROPE_ISO2 = {
    "se", "no", "fi", "dk", "de", "fr", "es", "pt", "it", "nl", "be", "at", "ch", "pl", "cz", "sk",
    "hu", "ro", "bg", "gr", "ie", "gb", "uk", "lt", "lv", "ee", "hr", "si", "rs", "ba", "me", "mk",
    "al", "is", "lu", "mt", "cy",
}

COUNTRY_LANGS: Dict[str, List[str]] = {
    "us": ["en-US", "en"],
    "gb": ["en-GB", "en"],
    "de": ["de-DE", "en"],
    "fr": ["fr-FR", "en"],
    "es": ["es-ES", "en"],
    "it": ["it-IT", "en"],
    "tr": ["tr-TR", "en"],
    "ua": ["uk-UA", "ru-RU", "en-US"],
    "kz": ["kk-KZ", "ru-RU", "en-US"],
    "br": ["pt-BR", "en-US"],
    "mx": ["es-MX", "en-US"],
    "jp": ["ja-JP", "en-US"],
    "kr": ["ko-KR", "en-US"],
    "cn": ["zh-CN", "en-US"],
    "in": ["en-IN", "hi-IN", "en-US"],
}

CITY_DB: Dict[str, Tuple[float, float]] = {
    "москва": (55.7558, 37.6173),
    "moscow": (55.7558, 37.6173),
    "санкт-петербург": (59.9343, 30.3351),
    "спб": (59.9343, 30.3351),
    "saint petersburg": (59.9343, 30.3351),
    "минск": (53.9006, 27.5590),
    "алматы": (43.2389, 76.8897),
    "астана": (51.1605, 71.4704),
    "краснодар": (45.0355, 38.9753),
    "новосибирск": (55.0084, 82.9357),
    "екатеринбург": (56.8389, 60.6057),
    "казань": (55.7961, 49.1064),
    "самара": (53.1959, 50.1002),
    "ростов-на-дону": (47.2357, 39.7015),
    "istanbul": (41.0082, 28.9784),
    "dubai": (25.2048, 55.2708),
    "london": (51.5074, -0.1278),
    "berlin": (52.5200, 13.4050),
    "paris": (48.8566, 2.3522),
    "rome": (41.9028, 12.4964),
    "new york": (40.7128, -74.0060),
    "los angeles": (34.0522, -118.2437),
}
DEFAULT_CITY = "москва"

def _parse_latlon(text: str) -> Optional[Tuple[float, float]]:
    s = (text or "").strip()
    if "," not in s:
        return None
    try:
        a, b = s.split(",", 1)
        return float(a.strip()), float(b.strip())
    except Exception:
        return None


def random_accuracy() -> int:
    import random
    return random.choice([10, 50, 100, 150])

async def geocode_city_online_any(city: str, user_agent: str) -> Optional[Tuple[float, float, Optional[str]]]:
    """
    1) пробуем Nominatim
    2) если 403/ошибка — пробуем Photon (OSM) как запасной
    Возвращает (lat, lon, country_code)
    """
    q = (city or "").strip()
    if not q:
        return None

    headers = {"User-Agent": user_agent}

    # --- Nominatim
    try:
        params = {"q": q, "format": "json", "limit": 1, "addressdetails": 1}
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get("https://nominatim.openstreetmap.org/search", params=params, headers=headers)
            if r.status_code == 200:
                data = r.json()
                if data:
                    lat = float(data[0]["lat"])
                    lon = float(data[0]["lon"])
                    cc = None
                    addr = (data[0].get("address") or {})
                    cc = (addr.get("country_code") or "").lower() or None
                    return lat, lon, cc
            else:
                # важно: 403 просто пропускаем на fallback
                logger.warning("Nominatim failed: status={}, body={}", r.status_code, r.text[:200])
    except Exception as e:
        logger.warning("Nominatim exception: {}", e)

    # --- Photon fallback (без country_code чаще всего)
    try:
        params = {"q": q, "limit": 1}
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get("https://photon.komoot.io/api/", params=params, headers=headers)
            if r.status_code == 200:
                data = r.json()
                feats = (data.get("features") or [])
                if feats:
                    coords = feats[0].get("geometry", {}).get("coordinates", [])
                    if len(coords) >= 2:
                        lon = float(coords[0])
                        lat = float(coords[1])
                        props = feats[0].get("properties") or {}
                        cc = (props.get("countrycode") or props.get("countryCode") or "")
                        cc = cc.lower() or None
                        return lat, lon, cc
            else:
                logger.warning("Photon failed: status={}, body={}", r.status_code, r.text[:200])
    except Exception as e:
        logger.warning("Photon exception: {}", e)

    return None
async def resolve_city_async(text: Optional[str], user_agent: str) -> Tuple[float, float, Optional[str]]:
    """
    Возвращает lat, lon, country_code (если удалось).
    1) координаты "lat,lon"
    2) CITY_DB
    3) online (Nominatim/Photon)
    4) DEFAULT_CITY из базы
    """
    if not text:
        lat, lon = CITY_DB[DEFAULT_CITY]
        return lat, lon, None

    s = text.strip().lower()

    parsed = _parse_latlon(s)
    if parsed:
        return parsed[0], parsed[1], None

    if s in CITY_DB:
        lat, lon = CITY_DB[s]
        return lat, lon, None

    online = await geocode_city_online_any(s, user_agent=user_agent)
    if online:
        lat, lon, cc = online
        return lat, lon, cc

    lat, lon = CITY_DB[DEFAULT_CITY]
    return lat, lon, None

def _approx_utc_offset_hours(lon: float) -> int:
    off = int(round(lon / 15.0))
    return max(-12, min(14, off))


def _languages_for_country(country_iso2: Optional[str]) -> List[str]:
    if not country_iso2:
        return ["en-US", "en"]

    cc = country_iso2.lower()

    # РФ: русский + английский
    if cc == "ru":
        return ["ru-RU", "en-US"]

    # Европа: английский
    if cc in EUROPE_ISO2:
        return ["en-US", "en"]

    # Прочие: по стране (если нет — fallback на англ.)
    return COUNTRY_LANGS.get(cc, ["en-US", "en"])


async def _nominatim_geocode(city_query: str, user_agent: str) -> Dict[str, Any]:
    """
    Возвращает сырой ответ Nominatim (первый результат).
    ВАЖНО: public Nominatim требует вежливого использования (rate limit), лучше кешировать.
    """
    params = {"q": city_query, "format": "json", "limit": 1, "addressdetails": 1}
    headers = {"User-Agent": user_agent}
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get("https://nominatim.openstreetmap.org/search", params=params, headers=headers)
        r.raise_for_status()
        data = r.json()
        if not data:
            raise ValueError(f"City not found: {city_query}")
        return data[0]

async def _nominatim_geocode_best(city_query: str, user_agent: str) -> Dict[str, Any]:
    params = {
        "q": city_query,
        "format": "json",
        "limit": 5,
        "addressdetails": 1,
        "namedetails": 1,
    }
    headers = {
        "User-Agent": user_agent,
        "Accept-Language": "ru,en",
    }

    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get("https://nominatim.openstreetmap.org/search", params=params, headers=headers)
        r.raise_for_status()
        items = r.json()
        if not items:
            raise ValueError(f"City not found: {city_query}")

    q = city_query.strip().lower()

    expected_cc = None
    if q in ("париж", "paris"):
        expected_cc = "fr"
    elif q in ("лондон", "london"):
        expected_cc = "gb"
    elif q in ("берлин", "berlin"):
        expected_cc = "de"
    elif q in ("рим", "rome", "roma"):
        expected_cc = "it"

    def score(it: Dict[str, Any]) -> int:
        addr = it.get("address") or {}
        cc = (addr.get("country_code") or "").lower()
        cls = it.get("class") or ""
        typ = it.get("type") or ""

        s = 0
        if cls == "place":
            s += 5
        if typ in ("city", "town"):
            s += 5
        if typ in ("village",):
            s += 2

        if expected_cc and cc == expected_cc:
            s += 50

        imp = it.get("importance")
        if isinstance(imp, (int, float)):
            s += int(imp * 10)

        return s

    items.sort(key=score, reverse=True)
    return items[0]

def _try_timezone_name(lat: float, lon: float) -> Optional[str]:
    """
    Пытаемся получить IANA timezone (Europe/Moscow). Если timezonefinder не установлен — вернём None.
    """
    try:
        from timezonefinder import TimezoneFinder  # pip install timezonefinder
        tf = TimezoneFinder()
        return tf.timezone_at(lat=lat, lng=lon)
    except Exception:
        return None


# --- Service -----------------------------------------------------------------


class BrowserProfileService:
    """Сервис для работы с профилями браузеров"""

    def __init__(self, db: AsyncSession):
        self.db = db
        self.naming = ProfileNamingService(db)
        self.fingerprint_gen = FingerprintGenerator(db)
        self.naming_settings = NamingSettingsService(db)

    async def create_profile(
        self,
        user: User,
        profile_data: BrowserProfileCreate
    ) -> Tuple[Optional[BrowserProfile], Optional[str]]:
        """Создать профиль браузера"""

        logger.info("Creating profile for user {}, mode: {}", user.id, profile_data.naming_mode)
        logger.critical("🚨 OCTO DOCS VERSION ACTIVE: payload v2, fingerprint builder v4 (geo/lang/tz/webrtc/screen) 🚨")
        logger.warning("CREATE_PROFILE SOURCE FILE: {}", inspect.getfile(BrowserProfileService.create_profile))

        # Определяем режим нейминга
        naming_mode, enforced = await self.naming_settings.resolve_naming_mode(user)
        if enforced:
            profile_data.naming_mode = naming_mode.value
            logger.info("Using enforced naming mode: {}", naming_mode)

        # 1. Имя профиля
        profile_name, sequence_number = await self._generate_profile_name(user.id, profile_data)

        # 2. Fingerprint
        fingerprint = await self.fingerprint_gen.generate()

        # 3. Прокси
        proxy = await self._get_or_create_proxy(user.id, profile_data)
        if not proxy:
            return None, "Failed to get proxy"

        # 4. Geo/Lang/TZ: либо вручную, либо авто по городу
        geo: Optional[Dict[str, Any]] = None
        languages: Optional[List[str]] = None
        timezone_value: Optional[str] = None
        timezone_offset: Optional[int] = None

        # 4.1 Если пользователь вручную дал координаты — используем их
        if profile_data.geo_lat and profile_data.geo_lon:
            geo = {
                "lat": float(profile_data.geo_lat),
                "lon": float(profile_data.geo_lon),
                "accuracy": int(profile_data.geo_accuracy or 100),
            }

        # 4.2 Иначе — пытаемся геокодить по введённому городу (любая строка)
        elif profile_data.city:
            try:
                ua = getattr(settings, "GEO_USER_AGENT", None) or \
                    "Burevei/1.0.5 (geo; admin@yourdomain.com)"

                lat, lon, country_code = await resolve_city_async(
                    profile_data.city,
                    user_agent=ua
                )

                geo = {
                    "lat": float(lat),
                    "lon": float(lon),
                    "accuracy": int(profile_data.geo_accuracy or random_accuracy()),
                }

                languages = _languages_for_country(country_code)
                timezone_value = _try_timezone_name(lat, lon)
                timezone_offset = _approx_utc_offset_hours(lon)

            except Exception as e:
                logger.warning("Auto-geo failed for '{}': {}", profile_data.city, e)
                geo = None
                languages = None
                timezone_value = None
                timezone_offset = None




        # 5. Создаём профиль в Octo
        octo_client = OctoBrowserClient(settings.OCTO_BROWSER_API_TOKEN)

        octo_payload = {
            "title": profile_name,
            "description": profile_data.notes or "",
            "tags": profile_data.tags.split(",") if profile_data.tags else [],
            "proxy": {
                "type": "http",  # или socks5
                "host": proxy.host,
                "port": int(proxy.port),
                "login": proxy.username or "",
                "password": decrypt_data(proxy.password_encrypted) if proxy.password_encrypted else "",
            },
            
            "storage_options": {
                "cookies": True,
                "passwords": True,
                "extensions": True,
                "localstorage": False,
                "history": False,
                "bookmarks": True,
                "serviceworkers": False,
            },
            "fingerprint": self._build_octo_fingerprint(
                fingerprint=fingerprint,
                geo=geo,
                languages=languages,
                timezone_name=timezone_value,
                timezone_offset_hours=timezone_offset,
            ),
        }
        # ===== DEBUG FINAL FINGERPRINT =====
        logger.warning(
            "🛰️ GEOLOC FP FINAL (payload): {}",
            octo_payload["fingerprint"].get("geolocation")
        )


        try:
            logger.info("🔥 OCTO PAYLOAD (FINAL):\n{}", json.dumps(octo_payload, indent=2, ensure_ascii=False))
            external_id = await octo_client.create_profile(octo_payload)

        except Exception as e:
            logger.error("Failed to create Octo profile: {}", e)
            return None, f"Octo API error: {str(e)}"

        # 6. Сохраняем в БД
        profile = BrowserProfile(
            user_id=user.id,
            name=profile_name,
            browser_type=profile_data.browser_type,
            external_id=external_id,
            profile_username=profile_data.profile_username or profile_data.pc_hostname or "user",
            city=profile_data.city or "unknown",
            city_sequence_number=sequence_number,
            special_mark=profile_data.special_mark or "X",
            fingerprint_id=fingerprint.id,
            proxy_id=proxy.id,
            status=ProfileStatus.ACTIVE,
            notes=profile_data.notes,
            tags=profile_data.tags,
        )

        self.db.add(profile)
        await self.db.commit()
        await self.db.refresh(profile)

        logger.info("Profile created: {} ({})", profile.id, profile.name)
        return profile, None

    async def _generate_profile_name(self, user_id: int, profile_data: BrowserProfileCreate) -> Tuple[str, int]:
        """Генерирует имя профиля в зависимости от режима"""
        mode = profile_data.naming_mode

        if mode == "pc_hostname":
            name = profile_data.pc_hostname or "PC"
            return name, 1

        if mode == "db_with_pc":
            username = f"{profile_data.profile_username}_{profile_data.pc_hostname}"
            name, seq = await self.naming.generate_name(
                user_id, username, profile_data.city, profile_data.special_mark
            )
            return name, seq

        name, seq = await self.naming.generate_name(
            user_id, profile_data.profile_username, profile_data.city, profile_data.special_mark
        )
        return name, seq

    async def _get_or_create_proxy(self, user_id: int, profile_data: BrowserProfileCreate) -> Optional[Proxy]:
        """Получить существующий или создать новый прокси"""

        if profile_data.proxy_id:
            stmt = select(Proxy).where(Proxy.id == profile_data.proxy_id, Proxy.user_id == user_id)
            result = await self.db.execute(stmt)
            proxy = result.scalar_one_or_none()
            if proxy:
                return proxy

        if profile_data.auto_buy_proxy:
            return await self._buy_proxy(user_id, profile_data.proxy_country or "US")

        return None

    async def _buy_proxy(self, user_id: int, country: str) -> Optional[Proxy]:
        """Купить прокси через Proxymarket"""

        if not settings.PROXYMARKET_API_KEY:
            return None

        client = ProxymarketClient(settings.PROXYMARKET_API_KEY)

        try:
            proxy_data = await client.buy_proxy(country=country)

            proxy = Proxy(
                user_id=user_id,
                proxy_type="http",
                host=proxy_data["host"],
                port=int(proxy_data["port"]),
                username=proxy_data.get("username"),
                password_encrypted=encrypt_data(proxy_data.get("password", "")) if proxy_data.get("password") else None,
                country=country,
                provider="proxymarket",
                external_id=proxy_data.get("id"),
                status="active",
            )

            self.db.add(proxy)
            await self.db.commit()
            await self.db.refresh(proxy)

            logger.info("Proxy purchased: {}", proxy.id)
            return proxy

        except Exception as e:
            logger.error("Failed to buy proxy: {}", e)
            return None

    def _build_octo_fingerprint(
        self,
        fingerprint: Fingerprint,
        geo: Optional[Dict[str, Any]] = None,
        languages: Optional[List[str]] = None,
        timezone_name: Optional[str] = None,
        timezone_offset_hours: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        ВАЖНО по факту твоих ошибок Octo:
        - screen должен быть СТРОКОЙ "1920x1080"
        - webrtc type допустимы: ip/real/disable_non_proxied_udp -> ставим disable_non_proxied_udp
        - geolocation manual НЕ через data, а плоско: latitude/longitude/accuracy
        """

        fp: Dict[str, Any] = {
            "os": "win",
            "os_version": "11",
            "os_arch": "x86",
            "screen": f"{fingerprint.screen_width}x{fingerprint.screen_height}",

            "languages": {"type": "ip"},
            "timezone": {"type": "ip"},
            "geolocation": {"type": "ip"},

            "cpu": fingerprint.hardware_concurrency,
            "ram": fingerprint.device_memory,

            # ✅ правильный enum для "выключить утечки WebRTC"
            "webrtc": {"type": "disable_non_proxied_udp"},

            "dns": "1.1.1.1",
            "noise": {"webgl": True, "canvas": True, "audio": True, "client_rects": True},
            "media_devices": {"video_in": 1, "audio_in": 1, "audio_out": 1},
        }

        if languages:
            fp["languages"] = {"type": "manual", "data": languages}

        if timezone_name:
            fp["timezone"] = {"type": "manual", "data": timezone_name}
        elif timezone_offset_hours is not None:
            fp["timezone"] = {"type": "manual", "data": f"UTC{int(timezone_offset_hours):+d}"}


        # geolocation: manual, если есть координаты
        if geo and isinstance(geo, dict):
            fp["geolocation"] = {
                "type": "manual",
                "data": {
                    "latitude": float(geo["lat"]),
                    "longitude": float(geo["lon"]),
                    "accuracy": int(geo.get("accuracy", 100)),
                },
            }
        else:
            fp["geolocation"] = {"type": "ip"}


        return fp

    async def get_user_profiles(self, user_id: int) -> List[BrowserProfile]:
        stmt = select(BrowserProfile).where(BrowserProfile.user_id == user_id)
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_profile_by_id(self, profile_id: int, user_id: int) -> BrowserProfile:
        stmt = select(BrowserProfile).where(BrowserProfile.id == profile_id)
        result = await self.db.execute(stmt)
        profile = result.scalar_one_or_none()

        if not profile:
            raise NotFoundError("Profile not found")
        if profile.user_id != user_id:
            raise ForbiddenError("Access denied")

        return profile
    # Добавь эти методы в класс BrowserProfileService

    async def sync_profile_status(self, profile_id: int, user_id: int) -> BrowserProfile:
        """
        Синхронизировать статус профиля с Octo Browser
        
        Проверяет реальный статус в Octo и обновляет БД если нужно
        """
        # Получаем профиль из БД
        profile = await self.get_profile_by_id(profile_id, user_id)
        
        if not profile.external_id:
            logger.warning(f"Profile {profile_id} has no external_id, cannot sync")
            return profile
        
        # Получаем статус из Octo
        octo_client = OctoBrowserClient(settings.OCTO_BROWSER_API_TOKEN)
        octo_status = await octo_client.get_profile_status(profile.external_id)
        
        if octo_status is None:
            logger.error(f"Failed to get status for profile {profile_id}")
            return profile
        
        # Маппинг статусов Octo -> наш ProfileStatus
        status_map = {
            "active": ProfileStatus.ACTIVE,
            "running": ProfileStatus.ACTIVE,  # запущен = активен (не сохраняем в БД)
            "deleted": ProfileStatus.ERROR,    # удален в Octo = ошибка
        }
        
        new_status = status_map.get(octo_status, ProfileStatus.ACTIVE)
        
        # Обновляем статус в БД только если изменился
        if profile.status != new_status and octo_status == "deleted":
            profile.status = new_status
            profile.notes = f"Deleted from Octo Browser at {datetime.utcnow().isoformat()}"
            await self.db.commit()
            await self.db.refresh(profile)
            logger.info(f"Profile {profile_id} status synced: {new_status}")
        
        # Возвращаем профиль с актуальным runtime статусом
        # (не сохраняем "running" в БД, но возвращаем в API)
        profile._runtime_status = octo_status  # временный атрибут
        
        return profile


    async def get_profile_with_details(self, profile_id: int, user_id: int) -> dict:
        """
        Получить профиль с полной детальной информацией
        
        Включает:
        - Данные профиля
        - Прокси (расшифрованный)
        - Fingerprint
        - Актуальный статус из Octo
        """
        # Синхронизируем статус
        profile = await self.sync_profile_status(profile_id, user_id)
        
        # Получаем связанные данные
        stmt = select(BrowserProfile).where(
            BrowserProfile.id == profile_id
        ).options(
            selectinload(BrowserProfile.proxy),
            selectinload(BrowserProfile.fingerprint)
        )
        result = await self.db.execute(stmt)
        profile_with_relations = result.scalar_one_or_none()
        
        if not profile_with_relations:
            raise NotFoundError("Profile not found")
        
        # Формируем детальный ответ
        details = {
            "id": profile.id,
            "name": profile.name,
            "browser_type": profile.browser_type.value,
            "external_id": profile.external_id,
            "status": getattr(profile, '_runtime_status', profile.status.value),
            "profile_username": profile.profile_username,
            "city": profile.city,
            "city_sequence_number": profile.city_sequence_number,
            "special_mark": profile.special_mark,
            "notes": profile.notes,
            "tags": profile.tags,
            "last_used_at": profile.last_used_at.isoformat() if profile.last_used_at else None,
            "total_usage_time": profile.total_usage_time,
            "launch_count": profile.launch_count,
            "created_at": profile.created_at.isoformat(),
            "updated_at": profile.updated_at.isoformat(),
        }
        
        # Добавляем прокси
        if profile_with_relations.proxy:
            proxy = profile_with_relations.proxy
            details["proxy"] = {
                "id": proxy.id,
                "type": proxy.proxy_type.value,
                "host": proxy.host,
                "port": proxy.port,
                "username": proxy.username,
                "country": proxy.country,
                "city": proxy.city,
                "provider": proxy.provider,
                "status": proxy.status.value,
                "response_time_ms": proxy.response_time_ms,
            }
        else:
            details["proxy"] = None
        
        # Добавляем fingerprint (краткую версию)
        if profile_with_relations.fingerprint:
            fp = profile_with_relations.fingerprint
            details["fingerprint"] = {
                "id": fp.id,
                "screen": f"{fp.screen_width}x{fp.screen_height}",
                "timezone": fp.timezone,
                "languages": fp.languages,
                "user_agent": fp.user_agent[:80] + "..." if len(fp.user_agent) > 80 else fp.user_agent,
                "platform": fp.platform,
            }
        else:
            details["fingerprint"] = None
        
        return details


    async def start_profile(self, profile_id: int, user_id: int) -> dict:
        """Запустить профиль в Octo Browser"""
        profile = await self.get_profile_by_id(profile_id, user_id)
        
        if not profile.external_id:
            raise ValidationError("Profile has no external_id")
        
        if profile.status != ProfileStatus.ACTIVE:
            raise ValidationError(f"Cannot start profile with status: {profile.status}")
        
        octo_client = OctoBrowserClient(settings.OCTO_BROWSER_API_TOKEN)
        result = await octo_client.start_profile(profile.external_id)
        
        if result["success"]:
            # Обновляем статистику
            profile.launch_count += 1
            profile.last_used_at = datetime.utcnow()
            await self.db.commit()
            
            logger.info(f"Profile {profile_id} started successfully")
        
        return result


    async def stop_profile(self, profile_id: int, user_id: int) -> bool:
        """Остановить профиль в Octo Browser"""
        profile = await self.get_profile_by_id(profile_id, user_id)
        
        if not profile.external_id:
            raise ValidationError("Profile has no external_id")
        
        octo_client = OctoBrowserClient(settings.OCTO_BROWSER_API_TOKEN)
        success = await octo_client.stop_profile(profile.external_id)
        
        if success:
            logger.info(f"Profile {profile_id} stopped successfully")
        
        return success


    async def delete_profile(self, profile_id: int, user_id: int) -> bool:
        """
        Удалить профиль
        
        1. Удаляет из Octo Browser
        2. Удаляет из БД
        """
        profile = await self.get_profile_by_id(profile_id, user_id)
        
        # Удаляем из Octo если есть external_id
        if profile.external_id:
            octo_client = OctoBrowserClient(settings.OCTO_BROWSER_API_TOKEN)
            await octo_client.delete_profile(profile.external_id)
            logger.info(f"Profile {profile.external_id} deleted from Octo")
        
        # Удаляем из БД
        await self.db.delete(profile)
        await self.db.commit()
        
        logger.info(f"Profile {profile_id} deleted from database")
        
        return True


# Не забудь добавить импорты в начало файла:
