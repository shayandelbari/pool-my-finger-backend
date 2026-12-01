"""Encrypt a refresh token before it is stored. Access tokens are never stored."""

from cryptography.fernet import Fernet, InvalidToken

from app.calendar.port import NeedsReconnect


def encrypt_token(token: str, key: str) -> str:
    return Fernet(key.encode()).encrypt(token.encode()).decode()


def decrypt_token(stored: str, key: str) -> str:
    try:
        return Fernet(key.encode()).decrypt(stored.encode()).decode()
    except InvalidToken as error:
        raise NeedsReconnect from error
