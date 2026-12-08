"""Помощники веб-слоя: шаблоны, всплывающие сообщения, защита форм (CSRF), редиректы."""
import secrets
from datetime import date, datetime

from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .config import BASE_DIR
from .models import ROLE_LABELS
from .validation import CODE_PATTERN, USERNAME_PATTERN

templates = Jinja2Templates(directory=BASE_DIR / "templates")


def ru_date(value: date | None) -> str:
    return value.strftime("%d.%m.%Y") if value else "—"


def ru_datetime(value: datetime | None) -> str:
    return value.strftime("%d.%m.%Y %H:%M") if value else "—"


templates.env.filters["ru_date"] = ru_date
templates.env.filters["ru_datetime"] = ru_datetime
templates.env.globals.update(
    ROLE_LABELS=ROLE_LABELS, CODE_PATTERN=CODE_PATTERN, USERNAME_PATTERN=USERNAME_PATTERN
)


# ---- CSRF: скрытое поле в каждой форме POST должно совпасть с токеном в сессии ----

def csrf_token(request: Request) -> str:
    if "session" not in request.scope:
        return ""
    token = request.session.get("csrf")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token
    return token


async def verify_csrf(request: Request) -> None:
    form = await request.form()
    sent = str(form.get("csrf_token", "")).encode()
    expected = str(request.session.get("csrf", "")).encode()
    if not expected or not secrets.compare_digest(sent, expected):
        raise HTTPException(
            status_code=403,
            detail="Не удалось подтвердить запрос. Обновите страницу и повторите действие.",
        )


CSRF = Depends(verify_csrf)  # использование: @router.post("/...", dependencies=[CSRF])


# ---- Всплывающие сообщения (хранятся в сессии до следующего показа) ----

def flash(request: Request, message: str, kind: str = "ok") -> None:
    request.session.setdefault("flash", []).append([kind, message])


def pop_flashes(request: Request) -> list[list[str]]:
    if "session" not in request.scope:
        return []
    return request.session.pop("flash", [])


# ---- Ответы ----

def render(request: Request, template: str, user=None, status: int = 200, **context):
    context.update(
        user=user,
        csrf_token=csrf_token(request),
        flashes=pop_flashes(request),
        today=date.today(),
    )
    return templates.TemplateResponse(request, template, context, status_code=status)


def redirect(url: str) -> RedirectResponse:
    """303 See Other: после POST браузер загружает следующую страницу методом GET."""
    return RedirectResponse(url, status_code=303)


def safe_next(url: str | None, default: str = "/") -> str:
    """Разрешает возврат только на страницы этого же сайта."""
    if url and url.startswith("/") and not url.startswith("//") and "\\" not in url:
        return url
    return default
