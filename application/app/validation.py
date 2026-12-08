"""Проверка введённых данных на сервере.

Правила совпадают с атрибутами pattern/maxlength/min/max в HTML-формах («маски ввода»),
но решающее слово всегда за сервером: проверку в браузере можно обойти.
"""
import re
from collections.abc import Mapping
from datetime import date, timedelta

from .models import ROLE_LABELS

# Один и тот же шаблон используется в HTML (атрибут pattern) и в Python (re.fullmatch)
CODE_PATTERN = r"[A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9._\-]{0,29}"
USERNAME_PATTERN = r"[A-Za-z0-9_.\-]{3,80}"

MAX_TITLE = 200
MAX_NAME = 200
MAX_AUTHORS = 10
MAX_DESCRIPTION = 2000
MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_LOAN_DAYS = 365


def clean_line(value: str | None) -> str:
    """Обрезает пробелы по краям и сжимает повторяющиеся пробелы внутри строки."""
    return " ".join((value or "").split())


def parse_int(value: str | None) -> int | None:
    text = (value or "").strip()
    return int(text) if re.fullmatch(r"[0-9]{1,9}", text) else None


def parse_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat((value or "").strip())
    except ValueError:
        return None


def split_names(raw: str | None) -> list[str]:
    """Имена авторов через «;» или с новой строки, без повторов."""
    names: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[;\n]", raw or ""):
        name = clean_line(part)
        if name and name.casefold() not in seen:
            seen.add(name.casefold())
            names.append(name)
    return names


def validate_edition(form: Mapping[str, str]) -> tuple[dict, list[str]]:
    errors: list[str] = []

    title = clean_line(form.get("title"))
    if not title:
        errors.append("Укажите название издания.")
    elif len(title) > MAX_TITLE:
        errors.append(f"Название не должно быть длиннее {MAX_TITLE} символов.")

    year = None
    raw_year = (form.get("publication_year") or "").strip()
    if raw_year:
        last_year = date.today().year + 1
        year = parse_int(raw_year)
        if year is None or not 1 <= year <= last_year:
            errors.append(f"Год издания — целое число от 1 до {last_year}.")
            year = None

    authors = split_names(form.get("authors"))
    if len(authors) > MAX_AUTHORS:
        errors.append(f"У издания может быть не больше {MAX_AUTHORS} авторов.")
    if any(len(name) > MAX_NAME for name in authors):
        errors.append(f"Имя автора не должно быть длиннее {MAX_NAME} символов.")

    description = (form.get("description") or "").strip()
    if len(description) > MAX_DESCRIPTION:
        errors.append(f"Описание не должно быть длиннее {MAX_DESCRIPTION} символов.")

    values = {"title": title, "year": year, "authors": authors, "description": description or None}
    return values, errors


def validate_code(value: str | None, what: str) -> tuple[str, list[str]]:
    """Инвентарный номер или номер читательского билета."""
    code = (value or "").strip()
    if not re.fullmatch(CODE_PATTERN, code):
        return code, [
            f"{what}: до 30 символов, только буквы, цифры, точка, дефис и подчёркивание; "
            "начинается с буквы или цифры."
        ]
    return code, []


def validate_reader(form: Mapping[str, str]) -> tuple[dict, list[str]]:
    card_number, errors = validate_code(form.get("card_number"), "Номер билета")
    full_name = clean_line(form.get("full_name"))
    if len(full_name) < 2:
        errors.append("Укажите ФИО читателя (не короче 2 символов).")
    elif len(full_name) > MAX_NAME:
        errors.append(f"ФИО не должно быть длиннее {MAX_NAME} символов.")
    return {"card_number": card_number, "full_name": full_name}, errors


def validate_user(form: Mapping[str, str], *, creating: bool) -> tuple[dict, list[str]]:
    errors: list[str] = []

    username = (form.get("username") or "").strip()
    if creating and not re.fullmatch(USERNAME_PATTERN, username):
        errors.append("Логин: от 3 до 80 символов, латинские буквы, цифры, точка, дефис и подчёркивание.")

    role = (form.get("role") or "").strip()
    if role not in ROLE_LABELS:
        errors.append("Выберите роль из списка.")

    password = form.get("password") or ""
    if password or creating:
        if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
            errors.append(f"Пароль: от {MIN_PASSWORD} до {MAX_PASSWORD} символов.")
        elif password != (form.get("password2") or ""):
            errors.append("Пароли не совпадают.")

    return {"username": username, "role": role, "password": password}, errors


def validate_loan(form: Mapping[str, str]) -> tuple[dict, list[str]]:
    errors: list[str] = []
    copy_id = parse_int(form.get("copy_id"))
    reader_id = parse_int(form.get("reader_id"))
    due_on = parse_date(form.get("due_on"))
    today = date.today()

    if copy_id is None:
        errors.append("Выберите экземпляр.")
    if reader_id is None:
        errors.append("Выберите читателя.")
    if due_on is None:
        errors.append("Укажите срок возврата.")
    elif due_on < today:
        errors.append("Срок возврата не может быть раньше сегодняшней даты.")
    elif due_on > today + timedelta(days=MAX_LOAN_DAYS):
        errors.append(f"Срок возврата — не позже чем через {MAX_LOAN_DAYS} дней.")

    return {"copy_id": copy_id, "reader_id": reader_id, "due_on": due_on}, errors


def validate_period(raw_from: str | None, raw_to: str | None) -> tuple[date | None, date | None, list[str]]:
    date_from, date_to = parse_date(raw_from), parse_date(raw_to)
    errors: list[str] = []
    if date_from is None or date_to is None:
        errors.append("Укажите обе даты периода.")
    elif date_from > date_to:
        errors.append("Начало периода не может быть позже его конца.")
    return date_from, date_to, errors
