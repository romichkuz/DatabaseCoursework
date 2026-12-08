"""Вход и выход."""
from fastapi import APIRouter, Form, Query, Request

from ..database import DbSession
from ..security import authenticate
from ..web import CSRF, redirect, render, safe_next

router = APIRouter()


@router.get("/login")
def login_form(request: Request, next_url: str = Query("/", alias="next")):
    if request.session.get("user_id"):
        return redirect("/")
    return render(request, "login.html", username="", error=None, next_url=safe_next(next_url))


@router.post("/login", dependencies=[CSRF])
def login(
    request: Request,
    db: DbSession,
    username: str = Form(""),
    password: str = Form(""),
    next_url: str = Form("/", alias="next"),
):
    user = authenticate(db, username.strip(), password)
    if user is None:
        return render(
            request, "login.html", status=401, username=username,
            error="Неверный логин или пароль.", next_url=safe_next(next_url),
        )
    request.session.clear()  # новая сессия после входа
    request.session["user_id"] = user.user_id
    return redirect(safe_next(next_url))


@router.post("/logout", dependencies=[CSRF])
def logout(request: Request):
    request.session.clear()
    return redirect("/login")
