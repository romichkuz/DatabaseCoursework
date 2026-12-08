"""Обращения к базе данных.

Каждая функция соответствует строке таблицы в application/DATABASE_INTEGRATION.md:
чтение идёт через представления и функции схемы library, выдача и возврат — через
процедуры, правка каталога — через представление edition_cards (триггер INSTEAD OF).
Простые справочники (читатели, экземпляры, учётные записи) работают через ORM-модели.
"""
from datetime import date
from typing import Any

from sqlalchemy import delete, or_, select, text
from sqlalchemy.orm import Session

from .models import (
    Author, Copy, Edition, EditionAudit, EditionAuthor, Loan, Reader, User,
)

Row = dict[str, Any]


def _all(db: Session, sql: str, params: dict | None = None) -> list[Row]:
    return [dict(row) for row in db.execute(text(sql), params or {}).mappings()]


def _one(db: Session, sql: str, params: dict | None = None) -> Row | None:
    row = db.execute(text(sql), params or {}).mappings().first()
    return dict(row) if row else None


def like_pattern(term: str) -> str:
    """Подстрока для LIKE: служебные символы %, _ и \\ в запросе пользователя экранируются."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# ---------------------------------------------------------------- сводка

def dashboard_counts(db: Session) -> Row:
    return _one(db, """
        SELECT
            (SELECT count(*) FROM library.editions)         AS editions,
            (SELECT count(*) FROM library.copies)           AS copies,
            (SELECT count(*) FROM library.available_copies) AS available,
            (SELECT count(*) FROM library.readers)          AS readers,
            (SELECT count(*) FROM library.open_loans)       AS open_loans,
            (SELECT count(*) FROM library.overdue_loans)    AS overdue
    """) or {}


# ---------------------------------------------------------------- каталог

def search_catalog(db: Session, query: str) -> list[Row]:
    """Функция library.search_catalog; пустая строка возвращает весь каталог."""
    return _all(db, """
        SELECT s.edition_id, s.title, s.publication_year, s.available_count,
               coalesce((SELECT string_agg(a.full_name, ', ' ORDER BY a.full_name)
                         FROM library.edition_authors AS ea
                         JOIN library.authors AS a ON a.author_id = ea.author_id
                         WHERE ea.edition_id = s.edition_id), '') AS authors
        FROM library.search_catalog(CAST(:q AS text)) AS s
        ORDER BY s.title, s.edition_id
    """, {"q": query})


def get_edition_card(db: Session, edition_id: int) -> Row | None:
    return _one(db, """
        SELECT edition_id, title, publication_year, description, copy_count
        FROM library.edition_cards
        WHERE edition_id = :id
    """, {"id": edition_id})


def edition_author_names(db: Session, edition_id: int) -> list[str]:
    stmt = (
        select(Author.full_name)
        .join(EditionAuthor, EditionAuthor.author_id == Author.author_id)
        .where(EditionAuthor.edition_id == edition_id)
        .order_by(Author.full_name)
    )
    return list(db.scalars(stmt))


def set_edition_authors(db: Session, edition_id: int, names: list[str]) -> None:
    """Заменяет авторов издания; автор с таким именем создаётся, только если его ещё нет."""
    db.execute(delete(EditionAuthor).where(EditionAuthor.edition_id == edition_id))
    for name in names:
        author = db.scalars(
            select(Author).where(Author.full_name == name).order_by(Author.author_id).limit(1)
        ).first()
        if author is None:
            author = Author(full_name=name)
            db.add(author)
            db.flush()
        db.add(EditionAuthor(edition_id=edition_id, author_id=author.author_id))
    db.flush()


def create_edition_card(db: Session, values: dict) -> int:
    """INSERT в представление edition_cards: код издания возвращает триггер INSTEAD OF."""
    return db.execute(text("""
        INSERT INTO library.edition_cards (title, publication_year, description)
        VALUES (:title, :year, :description)
        RETURNING edition_id
    """), {"title": values["title"], "year": values["year"],
           "description": values["description"]}).scalar_one()


def update_edition_card(db: Session, edition_id: int, values: dict) -> bool:
    result = db.execute(text("""
        UPDATE library.edition_cards
        SET title = :title, publication_year = :year, description = :description
        WHERE edition_id = :id
    """), {"title": values["title"], "year": values["year"],
           "description": values["description"], "id": edition_id})
    return result.rowcount > 0


def delete_edition_card(db: Session, edition_id: int) -> bool:
    result = db.execute(
        text("DELETE FROM library.edition_cards WHERE edition_id = :id"), {"id": edition_id}
    )
    return result.rowcount > 0


# ---------------------------------------------------------------- экземпляры

def edition_copies(db: Session, edition_id: int) -> list[Row]:
    return _all(db, """
        SELECT c.copy_id, c.inventory_number,
               (ac.copy_id IS NOT NULL) AS is_available,
               ol.loan_id, ol.card_number, ol.full_name AS reader_name, ol.due_on
        FROM library.copies AS c
        LEFT JOIN library.available_copies AS ac ON ac.copy_id = c.copy_id
        LEFT JOIN library.open_loans AS ol ON ol.copy_id = c.copy_id
        WHERE c.edition_id = :id
        ORDER BY c.inventory_number, c.copy_id
    """, {"id": edition_id})


def get_copy(db: Session, copy_id: int) -> Copy | None:
    return db.get(Copy, copy_id)


def add_copy(db: Session, edition_id: int, inventory_number: str) -> None:
    db.add(Copy(edition_id=edition_id, inventory_number=inventory_number))
    db.flush()


def delete_copy(db: Session, copy_id: int) -> None:
    db.execute(delete(Copy).where(Copy.copy_id == copy_id))


def available_copy_groups(db: Session, edition_id: int | None = None) -> list[Row]:
    """Свободные экземпляры (представление available_copies), сгруппированные по изданию."""
    sql = "SELECT copy_id, edition_id, inventory_number, title FROM library.available_copies"
    params: dict = {}
    if edition_id is not None:
        sql += " WHERE edition_id = :edition_id"
        params["edition_id"] = edition_id
    sql += " ORDER BY title, edition_id, inventory_number"

    groups: dict[int, Row] = {}
    for row in _all(db, sql, params):
        group = groups.setdefault(row["edition_id"], {"title": row["title"], "copies": []})
        group["copies"].append(row)
    return list(groups.values())


# ---------------------------------------------------------------- читатели

def list_readers(db: Session, q: str = "") -> list[Row]:
    where, params = "", {}
    if q:
        where = "WHERE r.card_number ILIKE :pat OR r.full_name ILIKE :pat"
        params["pat"] = like_pattern(q)
    return _all(db, f"""
        SELECT r.reader_id, r.card_number, r.full_name,
               (SELECT count(*) FROM library.open_loans AS o
                WHERE o.reader_id = r.reader_id) AS open_loans
        FROM library.readers AS r
        {where}
        ORDER BY r.card_number, r.reader_id
    """, params)


def reader_options(db: Session) -> list[Reader]:
    return list(db.scalars(select(Reader).order_by(Reader.card_number)))


def get_reader(db: Session, reader_id: int) -> Reader | None:
    return db.get(Reader, reader_id)


def create_reader(db: Session, card_number: str, full_name: str) -> None:
    db.add(Reader(card_number=card_number, full_name=full_name))
    db.flush()


def update_reader(db: Session, reader: Reader, card_number: str, full_name: str) -> None:
    reader.card_number = card_number
    reader.full_name = full_name
    db.flush()


def delete_reader(db: Session, reader_id: int) -> None:
    db.execute(delete(Reader).where(Reader.reader_id == reader_id))


# ---------------------------------------------------------------- выдачи

def issue_copy(db: Session, copy_id: int, reader_id: int, due_on: date) -> None:
    """Процедура library.issue_copy. Проверки и защита от двойной выдачи — в самой базе."""
    db.execute(
        text("""CALL library.issue_copy(
                    CAST(:copy_id AS integer), CAST(:reader_id AS integer), CAST(:due_on AS date))"""),
        {"copy_id": copy_id, "reader_id": reader_id, "due_on": due_on},
    )


def return_copy(db: Session, loan_id: int) -> None:
    """Процедура library.return_copy ставит сегодняшнюю дату возврата."""
    db.execute(text("CALL library.return_copy(CAST(:loan_id AS integer))"), {"loan_id": loan_id})


def open_loans(db: Session, q: str = "") -> list[Row]:
    sql = """
        SELECT loan_id, copy_id, reader_id, inventory_number, title,
               card_number, full_name, issued_on, due_on
        FROM library.open_loans
    """
    params: dict = {}
    if q:
        sql += """ WHERE title ILIKE :pat OR inventory_number ILIKE :pat
                      OR card_number ILIKE :pat OR full_name ILIKE :pat"""
        params["pat"] = like_pattern(q)
    return _all(db, sql + " ORDER BY due_on, loan_id", params)


def overdue_loans(db: Session) -> list[Row]:
    return _all(db, """
        SELECT loan_id, copy_id, reader_id, inventory_number, title,
               card_number, full_name, issued_on, due_on, days_overdue
        FROM library.overdue_loans
        ORDER BY due_on, loan_id
    """)


def loan_history(db: Session, q: str = "", limit: int = 300) -> list[Row]:
    """Все выдачи, включая возвращённые (ORM: таблица loans и связанные справочники)."""
    stmt = (
        select(
            Loan.loan_id, Loan.issued_on, Loan.due_on, Loan.returned_on,
            Copy.inventory_number, Edition.title, Reader.card_number, Reader.full_name,
        )
        .select_from(Loan)
        .join(Copy, Copy.copy_id == Loan.copy_id)
        .join(Edition, Edition.edition_id == Copy.edition_id)
        .join(Reader, Reader.reader_id == Loan.reader_id)
        .order_by(Loan.issued_on.desc(), Loan.loan_id.desc())
        .limit(limit)
    )
    if q:
        pattern = like_pattern(q)
        stmt = stmt.where(or_(
            Edition.title.ilike(pattern), Copy.inventory_number.ilike(pattern),
            Reader.card_number.ilike(pattern), Reader.full_name.ilike(pattern),
        ))
    return [dict(row) for row in db.execute(stmt).mappings()]


# ---------------------------------------------------------------- отчёты

def loan_report(db: Session, date_from: date, date_to: date) -> list[Row]:
    """Функция library.loan_report: выдачи за период включительно."""
    return _all(db, """
        SELECT edition_id, title, issued_count, returned_count
        FROM library.loan_report(CAST(:date_from AS date), CAST(:date_to AS date))
    """, {"date_from": date_from, "date_to": date_to})


# ---------------------------------------------------------------- учётные записи

def list_users(db: Session) -> list[User]:
    return list(db.scalars(select(User).order_by(User.username)))


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def create_user(db: Session, username: str, password_hash: str, role: str) -> None:
    db.add(User(username=username, password_hash=password_hash, role=role))
    db.flush()


def delete_user(db: Session, user_id: int) -> None:
    db.execute(delete(User).where(User.user_id == user_id))


_FIELD_LABELS = {"title": "название", "publication_year": "год", "description": "описание"}


def audit_log(db: Session, limit: int = 200) -> list[Row]:
    """Журнал изменений каталога, который ведёт триггер editions_audit."""
    stmt = (
        select(EditionAudit)
        .order_by(EditionAudit.changed_at.desc(), EditionAudit.audit_id.desc())
        .limit(limit)
    )
    rows = []
    for entry in db.scalars(stmt):
        old, new = entry.old_data or {}, entry.new_data or {}
        changed = [label for key, label in _FIELD_LABELS.items() if old.get(key) != new.get(key)]
        rows.append({
            "changed_at": entry.changed_at,
            "operation": entry.operation,
            "edition_id": entry.edition_id,
            "title": (new or old).get("title", ""),
            "changed": ", ".join(changed) if entry.operation == "UPDATE" else "",
        })
    return rows
