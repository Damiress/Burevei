import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.modules.auth.models import User, RefreshToken


@pytest.mark.integration
class TestAuthRegistration:
    """Тесты регистрации"""
    
    async def test_register_success(self, client: AsyncClient, db_session: AsyncSession):
        """Тест успешной регистрации"""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePass123",
                "full_name": "Test User",
            }
        )
        
        assert response.status_code == 201
        data = response.json()
        
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"
        assert data["full_name"] == "Test User"
        assert "id" in data
        assert "hashed_password" not in data  # Пароль не должен возвращаться
        
        # Проверяем что пользователь создан в БД
        stmt = select(User).where(User.username == "testuser")
        result = await db_session.execute(stmt)
        user = result.scalar_one_or_none()
        
        assert user is not None
        assert user.email == "test@example.com"
    
    async def test_register_duplicate_username(self, client: AsyncClient):
        """Тест регистрации с существующим username"""
        # Первая регистрация
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test1@example.com",
                "password": "SecurePass123",
            }
        )
        
        # Повторная регистрация с тем же username
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test2@example.com",
                "password": "SecurePass123",
            }
        )
        
        assert response.status_code == 409
        assert "already exists" in response.json()["detail"].lower()
    
    async def test_register_duplicate_email(self, client: AsyncClient):
        """Тест регистрации с существующим email"""
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser1",
                "email": "test@example.com",
                "password": "SecurePass123",
            }
        )
        
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser2",
                "email": "test@example.com",
                "password": "SecurePass123",
            }
        )
        
        assert response.status_code == 409
    
    async def test_register_invalid_password(self, client: AsyncClient):
        """Тест регистрации с невалидным паролем"""
        # Пароль без цифр
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "NoDigitsHere",
            }
        )
        
        assert response.status_code == 422
    
    async def test_register_short_password(self, client: AsyncClient):
        """Тест регистрации с коротким паролем"""
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "Short1",
            }
        )
        
        assert response.status_code == 422


@pytest.mark.integration
class TestAuthLogin:
    """Тесты входа"""
    
    async def test_login_success(self, client: AsyncClient):
        """Тест успешного входа"""
        # Сначала регистрируемся
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePass123",
            }
        )
        
        # Логинимся
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "testuser",
                "password": "SecurePass123",
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] > 0
    
    async def test_login_wrong_password(self, client: AsyncClient):
        """Тест входа с неправильным паролем"""
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePass123",
            }
        )
        
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "testuser",
                "password": "WrongPassword123",
            }
        )
        
        assert response.status_code == 401
        assert "invalid" in response.json()["detail"].lower()
    
    async def test_login_nonexistent_user(self, client: AsyncClient):
        """Тест входа несуществующего пользователя"""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "nonexistent",
                "password": "SomePassword123",
            }
        )
        
        assert response.status_code == 401


@pytest.mark.integration
class TestAuthTokenRefresh:
    """Тесты обновления токена"""
    
    async def test_refresh_token_success(self, client: AsyncClient):
        """Тест успешного обновления токена"""
        # Регистрация и логин
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePass123",
            }
        )
        
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "testuser",
                "password": "SecurePass123",
            }
        )
        
        refresh_token = login_response.json()["refresh_token"]
        
        # Обновляем токен
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert "access_token" in data
        assert data["token_type"] == "bearer"
    
    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Тест обновления с невалидным токеном"""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid.token.here"}
        )
        
        assert response.status_code == 401


@pytest.mark.integration
class TestProtectedEndpoints:
    """Тесты защищённых endpoints"""
    
    async def test_get_current_user_success(self, client: AsyncClient):
        """Тест получения информации о текущем пользователе"""
        # Регистрация и логин
        await client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "SecurePass123",
                "full_name": "Test User",
            }
        )
        
        login_response = await client.post(
            "/api/v1/auth/login",
            json={
                "username": "testuser",
                "password": "SecurePass123",
            }
        )
        
        access_token = login_response.json()["access_token"]
        
        # Запрашиваем информацию о пользователе
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        
        assert data["username"] == "testuser"
        assert data["email"] == "test@example.com"
        assert data["full_name"] == "Test User"
    
    async def test_get_current_user_no_token(self, client: AsyncClient):
        """Тест доступа к защищённому endpoint без токена"""
        response = await client.get("/api/v1/auth/me")
        
        assert response.status_code == 403  # Forbidden (no Authorization header)
    
    async def test_get_current_user_invalid_token(self, client: AsyncClient):
        """Тест доступа с невалидным токеном"""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer invalid.token.here"}
        )
        
        assert response.status_code == 401