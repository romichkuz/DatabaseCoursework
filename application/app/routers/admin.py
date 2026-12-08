"""Раздел администратора: учётные записи и журнал изменений каталога."""
from fastapi import APIRouter, Form, HTTPException, Request

from .. import queries
from ..database import DbSession
from ..dependencies import CurrentAdmin
from ..errors import attempt
from ..security import hash_password
from ..validation import validate_user
from ..web import CSRF, flash, redirect, render

router = APIRouter()

NOT_FOUND = "Учётная запись не найдена."


def _form_page(request, admin, account_id, username, form, errors=None, status=200):
    return render(
        request, "user_form.html", admin, status=status,
        account_id=account_id, account_username=username,
        is_self=account_id is not None and account_id == admin.user_id,
        form=form, errors=errors or [],
    )


@router.get("/users")
def users_list(request: Request, db: DbSession, admin: CurrentAdmin):
    return render(request, "users.html", admin, rows=queries.list_users(db))


@router.get("/users/new")
def user_new(request: Request, admin: CurrentAdmin):
    return _form_page(request, admin, None, "", {"username": "", "role": "librarian"})


@router.post("/users/new", dependencies=[CSRF])
def user_create(
    request: Request, db: DbSession, admin: CurrentAdmin,
    username: str = Form(""), role: str = Form(""),
    password: str = Form(""), password2: str = Form(""),
):
    form = {"username": username, "role": role, "password": password, "password2": password2}
    values, errors = validate_user(form, creating=True)
    if not errors:
        with attempt(db) as op:
            queries.create_user(db, values["username"], hash_password(values["password"]), values["role"])
        if op.ok:
            flash(request, f"Учётная запись «{values['username']}» создана.")
            return redirect("/users")
        errors.append(op.error)
    return _form_page(request, admin, None, "", {"username": username, "role": role}, errors, 400)


@router.get("/users/{user_id:int}/edit")
def user_edit_form(request: Request, db: DbSession, admin: CurrentAdmin, user_id: int):
    account = queries.get_user(db, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return _form_page(request, admin, user_id, account.username, {"role": account.role})


@router.post("/users/{user_id:int}/edit", dependencies=[CSRF])
def user_update(
    request: Request, db: DbSession, admin: CurrentAdmin, user_id: int,
    role: str = Form(""), password: str = Form(""), password2: str = Form(""),
):
    account = queries.get_user(db, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    username = account.username
    if user_id == admin.user_id:
        role = account.role  # свою роль менять нельзя: иначе можно остаться без администратора
    form = {"role": role, "password": password, "password2": password2}
    values, errors = validate_user(form, creating=False)
    if not errors:
        with attempt(db) as op:
            account.role = values["role"]
            if values["password"]:
                account.password_hash = hash_password(values["password"])
            db.flush()
        if op.ok:
            flash(request, f"Данные «{username}» сохранены.")
            return redirect("/users")
        errors.append(op.error)
    return _form_page(request, admin, user_id, username, {"role": role}, errors, 400)


@router.post("/users/{user_id:int}/delete", dependencies=[CSRF])
def user_delete(request: Request, db: DbSession, admin: CurrentAdmin, user_id: int):
    if user_id == admin.user_id:
        flash(request, "Нельзя удалить свою учётную запись.", "error")
        return redirect("/users")
    with attempt(db) as op:
        queries.delete_user(db, user_id)
    if op.ok:
        flash(request, "Учётная запись удалена.")
    else:
        flash(request, op.error, "error")
    return redirect("/users")


@router.get("/audit")
def audit(request: Request, db: DbSession, admin: CurrentAdmin):
    return render(request, "audit.html", admin, rows=queries.audit_log(db))
