"""Выдачи: текущие, история, оформление выдачи и приём возврата."""
from datetime import date, timedelta

from fastapi import APIRouter, Form, Request

from .. import queries
from ..config import settings
from ..database import DbSession
from ..dependencies import CurrentUser
from ..errors import attempt
from ..validation import MAX_LOAN_DAYS, parse_int, validate_loan
from ..web import CSRF, flash, redirect, render, safe_next

router = APIRouter(prefix="/loans")

ISSUE_ERRORS = {"23505": "Этот экземпляр уже выдан."}


@router.get("")
def loans_open(request: Request, db: DbSession, user: CurrentUser, q: str = ""):
    q = q.strip()[:100]
    return render(request, "loans.html", user, mode="open", rows=queries.open_loans(db, q), q=q)


@router.get("/history")
def loans_history(request: Request, db: DbSession, user: CurrentUser, q: str = ""):
    q = q.strip()[:100]
    return render(request, "loans.html", user, mode="history", rows=queries.loan_history(db, q), q=q)


def _issue_page(request, db, user, form, errors=None, edition_id=None, status=200):
    today = date.today()
    return render(
        request, "loan_form.html", user, status=status,
        groups=queries.available_copy_groups(db, edition_id),
        readers=queries.reader_options(db),
        form=form, errors=errors or [], filtered=edition_id is not None,
        min_date=today.isoformat(),
        max_date=(today + timedelta(days=MAX_LOAN_DAYS)).isoformat(),
    )


@router.get("/new")
def issue_form(
    request: Request, db: DbSession, user: CurrentUser,
    copy_id: str = "", reader_id: str = "", edition_id: str = "",
):
    form = {
        "copy_id": parse_int(copy_id),
        "reader_id": parse_int(reader_id),
        "due_on": (date.today() + timedelta(days=settings.default_loan_days)).isoformat(),
    }
    return _issue_page(request, db, user, form, edition_id=parse_int(edition_id))


@router.post("/new", dependencies=[CSRF])
def issue_create(
    request: Request, db: DbSession, user: CurrentUser,
    copy_id: str = Form(""), reader_id: str = Form(""), due_on: str = Form(""),
):
    values, errors = validate_loan({"copy_id": copy_id, "reader_id": reader_id, "due_on": due_on})
    if not errors:
        with attempt(db, ISSUE_ERRORS) as op:
            queries.issue_copy(db, values["copy_id"], values["reader_id"], values["due_on"])
        if op.ok:
            flash(request, "Книга выдана.")
            return redirect("/loans")
        errors.append(op.error)
    form = {"copy_id": values["copy_id"], "reader_id": values["reader_id"], "due_on": due_on}
    return _issue_page(request, db, user, form, errors, status=400)


@router.post("/{loan_id:int}/return", dependencies=[CSRF])
def loan_return(
    request: Request, db: DbSession, user: CurrentUser, loan_id: int,
    next_url: str = Form("/loans", alias="next"),
):
    with attempt(db) as op:
        queries.return_copy(db, loan_id)
    if op.ok:
        flash(request, "Возврат принят.")
    else:
        flash(request, op.error, "error")
    return redirect(safe_next(next_url, "/loans"))
