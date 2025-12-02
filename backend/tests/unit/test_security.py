import pytest
from datetime import datetime, timedelta

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    decode_token,
    encrypt_data,
    decrypt_data,
)
from app.core.exceptions import UnauthorizedError


@pytest.mark.unit
class TestPasswordHashing:
    """Тесты хэширования паролей"""
    
    def test_hash_password(self):
        """Тест что пароль хэшируется"""
        password = "MySecurePassword123"
        hashed = hash_password(password)
        
        assert hashed != password
        assert len(hashed) > 0
        assert hashed.startswith("$2b$")  # bcrypt prefix
    
    def test_verify_password_correct(self):
        """Тест проверки правильного пароля"""
        password = "MySecurePassword123"
        hashed = hash_password(password)
        
        assert verify_password(password, hashed) is True
    
    def test_verify_password_incorrect(self):
        """Тест проверки неправильного пароля"""
        password = "MySecurePassword123"
        wrong_password = "WrongPassword456"
        hashed = hash_password(password)
        
        assert verify_password(wrong_password, hashed) is False
    
    def test_same_password_different_hashes(self):
        """Тест что один пароль даёт разные хэши (salt)"""
        password = "MySecurePassword123"
        hash1 = hash_password(password)
        hash2 = hash_password(password)
        
        assert hash1 != hash2
        assert verify_password(password, hash1)
        assert verify_password(password, hash2)


@pytest.mark.unit
class TestJWTTokens:
    """Тесты JWT токенов"""
    
    def test_create_access_token(self):
        """Тест создания access token"""
        data = {"sub": "123", "role": "user"}
        token = create_access_token(data)
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_create_refresh_token(self):
        """Тест создания refresh token"""
        data = {"sub": "123"}
        token = create_refresh_token(data)
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_decode_valid_token(self):
        """Тест декодирования валидного токена"""
        data = {"sub": "123", "role": "admin"}
        token = create_access_token(data)
        
        decoded = decode_token(token)
        
        assert decoded["sub"] == "123"
        assert decoded["role"] == "admin"
        assert decoded["type"] == "access"
        assert "exp" in decoded
        assert "iat" in decoded
    
    def test_decode_invalid_token(self):
        """Тест декодирования невалидного токена"""
        with pytest.raises(UnauthorizedError):
            decode_token("invalid.token.here")
    
    def test_token_expiration(self):
        """Тест что токен имеет срок действия"""
        data = {"sub": "123"}
        token = create_access_token(data, expires_delta=timedelta(seconds=1))
        
        # Токен валиден сразу
        decoded = decode_token(token)
        assert decoded["sub"] == "123"
        
        # Ждём истечения срока (в реальных условиях)
        # В тесте просто проверяем что exp есть
        assert "exp" in decoded
        exp_timestamp = decoded["exp"]
        exp_datetime = datetime.fromtimestamp(exp_timestamp)
        
        assert exp_datetime > datetime.utcnow()


@pytest.mark.unit
class TestDataEncryption:
    """Тесты шифрования данных"""
    
    def test_encrypt_data(self):
        """Тест шифрования данных"""
        original = "sensitive_data_12345"
        encrypted = encrypt_data(original)
        
        assert encrypted != original
        assert len(encrypted) > 0
    
    def test_decrypt_data(self):
        """Тест расшифровки данных"""
        original = "sensitive_data_12345"
        encrypted = encrypt_data(original)
        decrypted = decrypt_data(encrypted)
        
        assert decrypted == original
    
    def test_encrypt_decrypt_round_trip(self):
        """Тест что шифрование/расшифровка работает в обе стороны"""
        test_data = [
            "simple_string",
            "complex@email.com",
            "password_with_special!@#$%",
            "unicode_данные_🔥",
        ]
        
        for data in test_data:
            encrypted = encrypt_data(data)
            decrypted = decrypt_data(encrypted)
            assert decrypted == data