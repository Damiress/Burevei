import random
from typing import Dict
from app.modules.profiles.models import Fingerprint
from app.core.database import AsyncSession
from loguru import logger


class FingerprintGenerator:
    """Генератор уникальных отпечатков браузера"""
    
    WEBGL_VENDORS = [
        "Google Inc. (NVIDIA)",
        "Google Inc. (Intel)",
        "Google Inc. (AMD)",
    ]
    
    WEBGL_RENDERERS = {
        "NVIDIA": [
            "ANGLE (NVIDIA GeForce GTX 1660 Ti Direct3D11 vs_5_0 ps_5_0)",
            "ANGLE (NVIDIA GeForce RTX 3060 Direct3D11 vs_5_0 ps_5_0)",
        ],
        "Intel": [
            "ANGLE (Intel(R) UHD Graphics 630 Direct3D11 vs_5_0 ps_5_0)",
        ],
        "AMD": [
            "ANGLE (AMD Radeon RX 6700 XT Direct3D11 vs_5_0 ps_5_0)",
        ],
    }
    
    SCREEN_RESOLUTIONS = [
        (1920, 1080), (1366, 768),
    ]
    
    TIMEZONES = [
        "Europe/Moscow", "Europe/London", "America/New_York",
    ]
    
    LANGUAGES = [
        "en-US,en", "ru-RU,ru", "de-DE,de",
    ]
    
    USER_AGENTS = [
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    ]
    
    PLATFORMS = ["Win32", "MacIntel"]
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def generate(self) -> Fingerprint:
        """Генерирует fingerprint"""
        
        webgl_vendor = random.choice(self.WEBGL_VENDORS)
        vendor_type = "NVIDIA"
        webgl_renderer = random.choice(self.WEBGL_RENDERERS.get(vendor_type, ["Default"]))
        
        screen_width, screen_height = random.choice(self.SCREEN_RESOLUTIONS)
        
        fingerprint = Fingerprint(
            canvas_noise=",".join([str(random.uniform(-0.0001, 0.0001)) for _ in range(10)]),
            webgl_vendor=webgl_vendor,
            webgl_renderer=webgl_renderer,
            webgl_noise=",".join([str(random.uniform(-0.0001, 0.0001)) for _ in range(10)]),
            audio_noise=str(random.uniform(0, 0.0001)),
            fonts='["Arial", "Verdana", "Times New Roman"]',
            screen_width=screen_width,
            screen_height=screen_height,
            screen_color_depth=random.choice([24, 32]),
            timezone=random.choice(self.TIMEZONES),
            languages=random.choice(self.LANGUAGES),
            user_agent=random.choice(self.USER_AGENTS),
            platform=random.choice(self.PLATFORMS),
            webrtc_enabled=True,
            hardware_concurrency=random.choice([4, 8]),
            device_memory=random.choice([8, 16]),
        )
        
        self.db.add(fingerprint)
        await self.db.commit()
        await self.db.refresh(fingerprint)
        
        logger.info(f"Fingerprint created: {fingerprint.id}")
        
        return fingerprint