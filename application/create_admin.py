"""Создание учётной записи администратора (или сброс её пароля).

Запуск из папки application:
    python create_admin.py admin
Пароль вводится в терминале и в базу попадает только в виде хеша Argon2id.
"""
import getpass
import re
import sys

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal
from app.models import ROLE_ADMIN, User
from app.security import hash_password
from app.validation import MAX_PASSWORD, MIN_PASSWORD, USERNAME_PATTERN


def main() -> int:
    username = (sys.argv[1] if len(sys.argv) > 1 else input("Логин администратора: ")).strip()
    if not re.fullmatch(USERNAME_PATTERN, username):
        print("Логин: от 3 до 80 символов, латинские буквы, цифры, точка, дефис и подчёркивание.")
        return 1

    password = getpass.getpass(f"Пароль ({MIN_PASSWORD}–{MAX_PASSWORD} символов): ")
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        print(f"Пароль должен быть длиной от {MIN_PASSWORD} до {MAX_PASSWORD} символов.")
        return 1
    if password != getpass.getpass("Повторите пароль: "):
        print("Пароли не совпадают.")
        return 1

    try:
        with SessionLocal() as db:
            user = db.scalar(select(User).where(User.username == username))
            if user is None:
                db.add(User(username=username, password_hash=hash_password(password), role=ROLE_ADMIN))
                result = "создана"
            else:
                user.password_hash = hash_password(password)
                user.role = ROLE_ADMIN
                result = "обновлена (пароль сброшен, роль — администратор)"
            db.commit()
    except SQLAlchemyError as exc:
        print("Не удалось записать в базу данных. Проверьте, что PostgreSQL запущен, "
              "база восстановлена, а DATABASE_URL в .env указан верно.")
        print(f"Подробности: {exc.__class__.__name__}")
        return 1

    print(f"Учётная запись «{username}» {result}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
