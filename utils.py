"""
Utility функції для роботи симулятора
"""
import uuid
import hashlib
import secrets


def generate_uuid() -> str:
    """Генерує UUID v4"""
    return str(uuid.uuid4())


def generate_short_id(length: int = 16) -> str:
    """Генерує короткий випадковий ID"""
    return secrets.token_hex(length // 2)


def generate_correlation_id(prefix: str = "sim") -> str:
    """Генерує correlation ID для tracking"""
    return f"{prefix}.{int(uuid.uuid4().int >> 64)}"
