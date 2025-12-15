from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from jose import JWTError, jwt
import bcrypt
from cryptography.fernet import Fernet
from fastapi import HTTPException, status
from app.core.config import settings
from app.core.exceptions import UnauthorizedError
from loguru import logger

# Encryption для чувствительных данных (TDATA, etc)
cipher_suite = Fernet(settings.ENCRYPTION_KEY.encode())


# ============ PASSWORD FUNCTIONS ============
def hash_password(password: str) -> str:
    """Хэширование пароля с использованием bcrypt"""
    logger.info(f"=== HASHING PASSWORD ===")
    logger.info(f"Password type: {type(password)}")
    logger.info(f"Password length (chars): {len(password)}")
    
    # Bcrypt ограничен 72 байтами
    password_bytes = password.encode('utf-8')
    if len(password_bytes) > 72:
        logger.warning(f"Password truncated from {len(password_bytes)} to 72 bytes")
        password_bytes = password_bytes[:72]
    
    try:
        salt = bcrypt.gensalt(rounds=12)
        hashed = bcrypt.hashpw(password_bytes, salt)
        logger.info(f"Password hashed successfully")
        return hashed.decode('utf-8')
    except Exception as e:
        logger.error(f"Error hashing password: {e}")
        raise

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Проверка пароля"""
    plain_bytes = plain_password.encode('utf-8')
    if len(plain_bytes) > 72:
        plain_bytes = plain_bytes[:72]
    
    try:
        return bcrypt.checkpw(plain_bytes, hashed_password.encode('utf-8'))
    except Exception as e:
        logger.error(f"Error verifying password: {e}")
        return False


# ============ JWT FUNCTIONS ============

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None) -> str:
    """Создание access token"""
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "access"
    })
    
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def create_refresh_token(data: Dict[str, Any]) -> str:
    """Создание refresh token"""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    
    to_encode.update({
        "exp": expire,
        "iat": datetime.utcnow(),
        "type": "refresh"
    })
    
    encoded_jwt = jwt.encode(to_encode, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded_jwt


def decode_token(token: str) -> Dict[str, Any]:
    """Декодирование и валидация токена"""
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM]
        )
        return payload
    except JWTError as e:
        logger.error(f"JWT decode error: {e}")
        raise UnauthorizedError("Could not validate credentials")


# ============ DATA ENCRYPTION ============

def encrypt_data(data: str) -> str:
    """Шифрование данных (для TDATA, паролей прокси и т.д.)"""
    try:
        encrypted = cipher_suite.encrypt(data.encode())
        return encrypted.decode()
    except Exception as e:
        logger.error(f"Encryption error: {e}")
        raise HTTPException(status_code=500, detail="Encryption failed")


def decrypt_data(encrypted_data: str) -> str:
    """Расшифровка данных"""
    try:
        decrypted = cipher_suite.decrypt(encrypted_data.encode())
        return decrypted.decode()
    except Exception as e:
        logger.error(f"Decryption error: {e}")
        raise HTTPException(status_code=500, detail="Decryption failed")


# ============ WHITELIST CHECK ============

def check_ip_whitelist(client_ip: str) -> bool:
    """Проверка IP в whitelist"""
    return client_ip in settings.WHITELISTED_IPS or "*" in settings.WHITELISTED_IPS