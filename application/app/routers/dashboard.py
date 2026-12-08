"""Главная страница: сводка по библиотеке."""
from fastapi import APIRouter, Request

from .. import queries
from ..database import DbSession
from ..dependencies import CurrentUser
from ..web import render

router = APIRouter()


@router.get("/")
def home(request: Request, db: DbSession, user: CurrentUser):
    return render(request, "home.html", user, stats=queries.dashboard_counts(db))
