from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import decode_token
from app.modules.auth.models import User, UserRole
from app.core.exceptions import UnauthorizedError, ForbiddenError
from loguru import logger


# HTTP Bearer для получения токена из заголовка Authorization
security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    Зависимость для получения текущего пользователя из JWT токена
    """
    token = credentials.credentials
    
    # Декодируем токен
    payload = decode_token(token)
    
    # Проверяем тип токена
    if payload.get("type") != "access":
        raise UnauthorizedError("Invalid token type")
    
    # Получаем user_id
    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Invalid token payload")
    
    # Получаем пользователя из БД
    stmt = select(User).where(User.id == int(user_id))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    
    if not user:
        raise UnauthorizedError("User not found")
    
    if not user.is_active:
        raise UnauthorizedError("User account is disabled")
    
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Зависимость для проверки, что пользователь активен
    """
    if not current_user.is_active:
        raise UnauthorizedError("Inactive user")
    return current_user


def require_role(required_role: UserRole):
    """
    Зависимость для проверки роли пользователя
    
    Использование:
        @router.get("/admin-only", dependencies=[Depends(require_role(UserRole.ADMIN))])
    """
    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        # Иерархия ролей: admin > manager > user > viewer
        role_hierarchy = {
            UserRole.ADMIN: 4,
            UserRole.MANAGER: 3,
            UserRole.USER: 2,
            UserRole.VIEWER: 1,
        }
        
        user_level = role_hierarchy.get(current_user.role, 0)
        required_level = role_hierarchy.get(required_role, 0)
        
        if user_level < required_level:
            logger.warning(
                f"User {current_user.username} tried to access endpoint requiring {required_role}"
            )
            raise ForbiddenError(f"Requires {required_role} role or higher")
        
        return current_user
    
    return role_checker


async def check_ip_whitelist(request: Request, current_user: User = Depends(get_current_user)):
    """
    Зависимость для проверки IP whitelist пользователя
    
    Использование:
        @router.get("/sensitive", dependencies=[Depends(check_ip_whitelist)])
    """
    if not current_user.allowed_ips:
        # Если whitelist не настроен, разрешаем доступ
        return True
    
    client_ip = request.client.host if request.client else None
    
    if not client_ip:
        raise ForbiddenError("Could not determine client IP")
    
    allowed_ips = [ip.strip() for ip in current_user.allowed_ips.split(",")]
    
    if client_ip not in allowed_ips and "*" not in allowed_ips:
        logger.warning(
            f"User {current_user.username} tried to access from unauthorized IP: {client_ip}"
        )
        raise ForbiddenError(f"Access denied from IP: {client_ip}")
    
    return True