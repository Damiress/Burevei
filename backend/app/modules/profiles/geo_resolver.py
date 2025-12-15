from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Dict, List, Tuple
import math
import httpx
from loguru import logger

from timezonefinder import TimezoneFinder  # pip install timezonefinder

@dataclass
class GeoResult:
    city: str
    country_code: Optional[str]   # ISO2 lower, e.g. "ru"
    lat: float
    lon: float
    timezone_name: Optional[str]  # e.g. "Europe/Moscow"
    utc_offset_hours: Optional[int]
    languages: List[str]          # e.g. ["ru-RU", "en-US"]

EUROPE_ISO2 = {
    # минимальный набор, расширишь при необходимости
    "se","no","fi","dk","de","fr","es","pt","it","nl","be","at","ch","pl","cz","sk",
    "hu","ro","bg","gr","ie","gb","uk","lt","lv","ee","hr","si","rs","ba","me","mk",
    "al","is","lu","mt","cy",
}

COUNTRY_LANGS: Dict[str, List[str]] = {
    "us": ["en-US", "en"],
    "gb": ["en-GB", "en"],
    "de": ["de-DE", "en"],
    "fr": ["fr-FR", "en"],
    "es": ["es-ES", "en"],
    "it": ["it-IT", "en"],
    "tr": ["tr-TR", "en"],
    "ua": ["uk-UA", "ru-RU", "en"],
    "kz": ["kk-KZ", "ru-RU", "en"],
    "br": ["pt-BR", "en"],
    "mx": ["es-MX", "en"],
    "jp": ["ja-JP", "en"],
    "kr": ["ko-KR", "en"],
    "cn": ["zh-CN", "en"],
    "in": ["en-IN", "hi-IN", "en"],
}

def approx_utc_offset_hours(lon: float) -> int:
    # примерно: 15° = 1 час
    off = int(round(lon / 15.0))
    return max(-12, min(14, off))

def languages_for_country(country_iso2: Optional[str]) -> List[str]:
    if not country_iso2:
        return ["en-US", "en"]
    cc = country_iso2.lower()

    if cc == "ru":
        return ["ru-RU", "en-US"]

    if cc in EUROPE_ISO2:
        return ["en-US", "en"]

    return COUNTRY_LANGS.get(cc, ["en-US", "en"])

class GeoResolver:
    def __init__(self, user_agent: str):
        self.user_agent = user_agent
        self.tzf = TimezoneFinder()

    async def geocode_city(self, city_query: str) -> Tuple[float, float, Optional[str], Optional[str]]:
        """
        Возвращает: lat, lon, country_code(ISO2 lower), display_name
        """
        params = {
            "q": city_query,
            "format": "json",
            "limit": 1,
            "addressdetails": 1,
        }
        headers = {"User-Agent": self.user_agent}
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get("https://nominatim.openstreetmap.org/search", params=params, headers=headers)
            r.raise_for_status()
            data = r.json()
            if not data:
                raise ValueError(f"City not found: {city_query}")

            item = data[0]
            lat = float(item["lat"])
            lon = float(item["lon"])
            address = item.get("address") or {}
            country_code = (address.get("country_code") or "").lower() or None
            display_name = item.get("display_name")
            return lat, lon, country_code, display_name

    def resolve_timezone(self, lat: float, lon: float) -> Tuple[Optional[str], int]:
        tz = self.tzf.timezone_at(lat=lat, lng=lon)  # may be None
        off = approx_utc_offset_hours(lon)
        return tz, off

    async def resolve(self, city_query: str) -> GeoResult:
        lat, lon, cc, display_name = await self.geocode_city(city_query)
        tz_name, off = self.resolve_timezone(lat, lon)
        langs = languages_for_country(cc)

        return GeoResult(
            city=display_name or city_query,
            country_code=cc,
            lat=lat,
            lon=lon,
            timezone_name=tz_name,
            utc_offset_hours=off,
            languages=langs,
        )
