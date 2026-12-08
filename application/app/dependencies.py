"""Зависимости FastAPI: текущий пользователь и проверка роли."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from .database import DbSession
from .models import ROLE_ADMIN, User


class NotAuthenticated(Exception):
    """Нет действующей сессии: нужно отправить человека на страницу входа."""


def get_current_user(request: Request, db: DbSession) -> User:
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if isinstance(user_id, int) else None
    if user is None:  # сессии нет или учётную запись удалили
        request.session.clear()
        raise NotAuthenticated()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    if user.role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Этот раздел доступен только администратору.")
    return user


CurrentAdmin = Annotated[User, Depends(require_admin)]
