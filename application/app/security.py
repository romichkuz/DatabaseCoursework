"""Пароли и проверка входа. В базе хранится только хеш Argon2id."""
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import User

_hasher = PasswordHasher()
# Проверка «вхолостую» для несуществующего логина: время ответа не выдаёт, есть ли такой пользователь
_DUMMY_HASH = _hasher.hash("timing-protection-only")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def authenticate(db: Session, username: str, password: str) -> User | None:
    """SELECT ... FROM library.users WHERE username = ...; затем проверка хеша."""
    user = db.scalar(select(User).where(User.username == username))
    password_ok = verify_password(user.password_hash if user else _DUMMY_HASH, password)
    return user if (user is not None and password_ok) else None
