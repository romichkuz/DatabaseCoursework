"""ORM-модели таблиц схемы library (см. database/scripts/001_create_schema.sql).

Таблицы создаёт SQL-скрипт, а не SQLAlchemy: модели только описывают готовую схему.
Идентификаторы формирует PostgreSQL (GENERATED ALWAYS AS IDENTITY), поэтому в INSERT
значения ключей не передаются.
"""
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, MetaData, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

ROLE_ADMIN = "admin"
ROLE_LIBRARIAN = "librarian"
ROLE_LABELS = {ROLE_ADMIN: "Администратор", ROLE_LIBRARIAN: "Библиотекарь"}


class Base(DeclarativeBase):
    metadata = MetaData(schema="library")


class Author(Base):
    __tablename__ = "authors"

    author_id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))


class Edition(Base):
    __tablename__ = "editions"

    edition_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    publication_year: Mapped[int | None]
    description: Mapped[str | None] = mapped_column(Text)


class EditionAuthor(Base):
    __tablename__ = "edition_authors"

    edition_id: Mapped[int] = mapped_column(
        ForeignKey("library.editions.edition_id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("library.authors.author_id"), primary_key=True
    )


class Copy(Base):
    __tablename__ = "copies"

    copy_id: Mapped[int] = mapped_column(primary_key=True)
    edition_id: Mapped[int] = mapped_column(ForeignKey("library.editions.edition_id"))
    inventory_number: Mapped[str] = mapped_column(String(30), unique=True)


class Reader(Base):
    __tablename__ = "readers"

    reader_id: Mapped[int] = mapped_column(primary_key=True)
    card_number: Mapped[str] = mapped_column(String(30), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(20))


class Loan(Base):
    __tablename__ = "loans"

    loan_id: Mapped[int] = mapped_column(primary_key=True)
    copy_id: Mapped[int] = mapped_column(ForeignKey("library.copies.copy_id"))
    reader_id: Mapped[int] = mapped_column(ForeignKey("library.readers.reader_id"))
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    returned_on: Mapped[date | None] = mapped_column(Date)


class EditionAudit(Base):
    __tablename__ = "edition_audit"

    audit_id: Mapped[int] = mapped_column(primary_key=True)
    edition_id: Mapped[int]
    operation: Mapped[str] = mapped_column(Text)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    old_data: Mapped[dict | None] = mapped_column(JSONB)
    new_data: Mapped[dict | None] = mapped_column(JSONB)
