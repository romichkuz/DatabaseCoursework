"""Читатели: список, добавление, изменение, удаление."""
from fastapi import APIRouter, Form, HTTPException, Request

from .. import queries
from ..database import DbSession
from ..dependencies import CurrentUser
from ..errors import attempt
from ..validation import validate_reader
from ..web import CSRF, flash, redirect, render

router = APIRouter(prefix="/readers")

NOT_FOUND = "Читатель не найден."
READER_FK = {"23503": "Нельзя удалить читателя: история его выдач хранится в базе."}


def _form_page(request, user, reader_id, form, errors=None, status=200):
    return render(request, "reader_form.html", user, status=status,
                  reader_id=reader_id, form=form, errors=errors or [])


@router.get("")
def readers_list(request: Request, db: DbSession, user: CurrentUser, q: str = ""):
    q = q.strip()[:100]
    return render(request, "readers.html", user, rows=queries.list_readers(db, q), q=q)


@router.get("/new")
def reader_new(request: Request, user: CurrentUser):
    return _form_page(request, user, None, {"card_number": "", "full_name": ""})


@router.post("/new", dependencies=[CSRF])
def reader_create(
    request: Request, db: DbSession, user: CurrentUser,
    card_number: str = Form(""), full_name: str = Form(""),
):
    form = {"card_number": card_number, "full_name": full_name}
    values, errors = validate_reader(form)
    if not errors:
        with attempt(db) as op:
            queries.create_reader(db, values["card_number"], values["full_name"])
        if op.ok:
            flash(request, "Читатель добавлен.")
            return redirect("/readers")
        errors.append(op.error)
    return _form_page(request, user, None, form, errors, 400)


@router.get("/{reader_id:int}/edit")
def reader_edit_form(request: Request, db: DbSession, user: CurrentUser, reader_id: int):
    reader = queries.get_reader(db, reader_id)
    if reader is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    form = {"card_number": reader.card_number, "full_name": reader.full_name}
    return _form_page(request, user, reader_id, form)


@router.post("/{reader_id:int}/edit", dependencies=[CSRF])
def reader_update(
    request: Request, db: DbSession, user: CurrentUser, reader_id: int,
    card_number: str = Form(""), full_name: str = Form(""),
):
    reader = queries.get_reader(db, reader_id)
    if reader is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    form = {"card_number": card_number, "full_name": full_name}
    values, errors = validate_reader(form)
    if not errors:
        with attempt(db) as op:
            queries.update_reader(db, reader, values["card_number"], values["full_name"])
        if op.ok:
            flash(request, "Изменения сохранены.")
            return redirect("/readers")
        errors.append(op.error)
    return _form_page(request, user, reader_id, form, errors, 400)


@router.post("/{reader_id:int}/delete", dependencies=[CSRF])
def reader_delete(request: Request, db: DbSession, user: CurrentUser, reader_id: int):
    with attempt(db, READER_FK) as op:
        queries.delete_reader(db, reader_id)
    if op.ok:
        flash(request, "Читатель удалён.")
    else:
        flash(request, op.error, "error")
    return redirect("/readers")
