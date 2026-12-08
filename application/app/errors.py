"""Понятные пользователю сообщения об ошибках базы данных.

PostgreSQL сообщает код ошибки (SQLSTATE). Приложение переводит его в короткую русскую
фразу, а технические подробности пишет только в журнал сервера.
"""
import logging
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError
from sqlalchemy.orm import Session

log = logging.getLogger("library.db")

DB_UNAVAILABLE = (
    "База данных недоступна. Проверьте, что PostgreSQL запущен, "
    "а DATABASE_URL в файле .env указан верно."
)

_GENERIC = {
    "23502": "Заполните все обязательные поля.",
    "23503": "Операция невозможна: запись связана с другими данными.",
    "23505": "Такая запись уже существует.",
    "23514": "Введённые данные не соответствуют ограничениям базы данных.",
    "22001": "Одно из значений слишком длинное.",
    "22003": "Число выходит за допустимые границы.",
    "22007": "Некорректная дата.",
    "22008": "Некорректная дата.",
    "22P02": "Некорректный формат значения.",
}

# Единственное уникальное поле (кроме ключа) в каждой таблице
_UNIQUE_BY_TABLE = {
    "copies": "Экземпляр с таким инвентарным номером уже есть.",
    "readers": "Читатель с таким номером билета уже есть.",
    "users": "Пользователь с таким логином уже существует.",
    "loans": "Этот экземпляр уже выдан.",
}


def explain(exc: DBAPIError, overrides: dict[str, str] | None = None) -> str:
    """Текст для пользователя по ошибке БД.

    overrides — сообщения конкретной операции по SQLSTATE, например
    {"23503": "Нельзя удалить издание: у него есть экземпляры."}.
    """
    orig = exc.orig
    diag = getattr(orig, "diag", None)
    state = getattr(orig, "sqlstate", None) or getattr(diag, "sqlstate", None)
    db_message = getattr(diag, "message_primary", None)

    if overrides and state in overrides:
        return overrides[state]
    if state == "22023" and db_message:
        # Процедуры и триггеры базы специально пишут такие сообщения для пользователя
        return db_message
    if state == "23505":
        table = getattr(diag, "table_name", None)
        if table in _UNIQUE_BY_TABLE:
            return _UNIQUE_BY_TABLE[table]
        if not table and db_message:  # RAISE EXCEPTION из процедуры issue_copy
            return db_message
    if state in _GENERIC:
        return _GENERIC[state]
    if state is None and isinstance(exc, (OperationalError, InterfaceError)):
        return DB_UNAVAILABLE

    log.error("Необработанная ошибка БД (SQLSTATE %s)", state, exc_info=exc)
    return "Не удалось выполнить операцию. Повторите попытку позже."


class Outcome:
    """Результат блока attempt: error is None — операция выполнена и зафиксирована."""

    def __init__(self) -> None:
        self.error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


@contextmanager
def attempt(db: Session, overrides: dict[str, str] | None = None) -> Iterator[Outcome]:
    """Выполняет блок как одну транзакцию.

    Успех — commit. Ошибка БД — rollback, а текст для пользователя попадает в outcome.error.
    Остальные исключения (ошибки программы) не скрываются.
    """
    outcome = Outcome()
    try:
        yield outcome
        db.commit()
    except DBAPIError as exc:
        db.rollback()
        outcome.error = explain(exc, overrides)
