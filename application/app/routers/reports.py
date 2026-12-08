"""Просрочки и отчёт по выдачам."""
from datetime import date

from fastapi import APIRouter, Request
from sqlalchemy.exc import DBAPIError

from .. import queries
from ..database import DbSession
from ..dependencies import CurrentUser
from ..errors import explain
from ..validation import validate_period
from ..web import render

router = APIRouter()


@router.get("/overdue")
def overdue(request: Request, db: DbSession, user: CurrentUser):
    return render(request, "overdue.html", user, rows=queries.overdue_loans(db))


@router.get("/reports/loans")
def loans_report(
    request: Request, db: DbSession, user: CurrentUser,
    date_from: str = "", date_to: str = "",
):
    today = date.today()
    if not date_from and not date_to:  # первое открытие: с начала месяца по сегодня
        period_from, period_to, errors = today.replace(day=1), today, []
    else:
        period_from, period_to, errors = validate_period(date_from, date_to)

    rows, totals = None, None
    if not errors:
        try:
            rows = queries.loan_report(db, period_from, period_to)
            totals = {
                "issued": sum(r["issued_count"] for r in rows),
                "returned": sum(r["returned_count"] for r in rows),
            }
        except DBAPIError as exc:
            db.rollback()
            errors.append(explain(exc))

    form = {
        "date_from": period_from.isoformat() if period_from else date_from,
        "date_to": period_to.isoformat() if period_to else date_to,
    }
    return render(
        request, "report.html", user, status=400 if errors else 200,
        form=form, errors=errors, rows=rows, totals=totals,
        period_from=period_from, period_to=period_to,
    )
