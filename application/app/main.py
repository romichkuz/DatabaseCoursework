"""Точка входа: приложение FastAPI «Библиотека».

Запуск (из папки application):  uvicorn app.main:app --reload
"""
import logging
from contextlib import asynccontextmanager
from http import HTTPStatus
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from .config import BASE_DIR, settings
from .database import engine
from .dependencies import NotAuthenticated
from .errors import DB_UNAVAILABLE
from .routers import admin, auth, catalog, dashboard, loans, readers, reports
from .web import redirect, render

log = logging.getLogger("library")

_DEFAULT_MESSAGES = {
    403: "Недостаточно прав для этого действия.",
    404: "Страница не найдена.",
    405: "Такое действие здесь недоступно.",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    engine.dispose()


# Автодокументация API отключена: сайт состоит из HTML-страниц
app = FastAPI(title="Библиотека", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=settings.secret_key,
    session_cookie="library_session",
    max_age=settings.session_hours * 3600,
    same_site="lax",
    https_only=settings.session_https_only,
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; frame-ancestors 'none'; form-action 'self'",
    )
    return response


app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

for module in (auth, dashboard, catalog, readers, loans, reports, admin):
    app.include_router(module.router)


# ---- обработчики ошибок: пользователь видит страницу сайта, а не JSON или трассировку ----

@app.exception_handler(NotAuthenticated)
async def login_required(request: Request, exc: NotAuthenticated):
    if request.method == "GET":
        target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        return redirect(f"/login?next={quote(target, safe='')}")
    return redirect("/login")


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    try:
        phrase = HTTPStatus(exc.status_code).phrase
    except ValueError:
        phrase = ""
    if exc.detail and exc.detail != phrase:
        message = str(exc.detail)
    else:
        message = _DEFAULT_MESSAGES.get(exc.status_code, "Не удалось выполнить запрос.")
    return render(request, "error.html", status=exc.status_code, code=exc.status_code, message=message)


@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, exc: RequestValidationError):
    return render(request, "error.html", status=400, code=400, message="Некорректный запрос.")


@app.exception_handler(OperationalError)
async def db_unavailable(request: Request, exc: OperationalError):
    log.error("База данных недоступна: %s", exc.orig)
    return render(request, "error.html", status=503, code=503, message=DB_UNAVAILABLE)
