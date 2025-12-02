from fastapi import HTTPException, status


class BaseAPIException(HTTPException):
    """Базовое исключение для API"""
    def __init__(self, detail: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail=detail)


class NotFoundError(BaseAPIException):
    """Ресурс не найден"""
    def __init__(self, detail: str = "Resource not found"):
        super().__init__(detail=detail, status_code=status.HTTP_404_NOT_FOUND)


class UnauthorizedError(BaseAPIException):
    """Не авторизован"""
    def __init__(self, detail: str = "Not authenticated"):
        super().__init__(detail=detail, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(BaseAPIException):
    """Нет доступа"""
    def __init__(self, detail: str = "Forbidden"):
        super().__init__(detail=detail, status_code=status.HTTP_403_FORBIDDEN)


class ValidationError(BaseAPIException):
    """Ошибка валидации"""
    def __init__(self, detail: str = "Validation error"):
        super().__init__(detail=detail, status_code=status.HTTP_422_UNPROCESSABLE_ENTITY)


class AccountAlreadyExistsError(BaseAPIException):
    """Аккаунт уже существует"""
    def __init__(self, detail: str = "Account already exists"):
        super().__init__(detail=detail, status_code=status.HTTP_409_CONFLICT)


class InsufficientBalanceError(BaseAPIException):
    """Недостаточно средств/лимитов"""
    def __init__(self, detail: str = "Insufficient balance"):
        super().__init__(detail=detail, status_code=status.HTTP_402_PAYMENT_REQUIRED)