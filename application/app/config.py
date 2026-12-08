"""Настройки приложения.

Значения читаются из переменных окружения, а при локальном запуске — из файла
application/.env (шаблон — .env.example). Файл .env в репозиторий не попадает.
"""
from pathlib import Path

from pydantic import ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent  # application/app
PROJECT_DIR = BASE_DIR.parent  # application


class Settings(BaseSettings):
    database_url: str
    secret_key: str
    session_https_only: bool = False
    session_hours: int = 8
    default_loan_days: int = 14

    model_config = SettingsConfigDict(
        env_file=PROJECT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("database_url")
    @classmethod
    def use_psycopg3(cls, value: str) -> str:
        # SQLAlchemy по умолчанию ищет psycopg2, а в проекте используется psycopg 3
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator("secret_key")
    @classmethod
    def secret_must_be_random(cls, value: str) -> str:
        if len(value) < 16 or value.upper().startswith("CHANGE_ME"):
            raise ValueError("SECRET_KEY must be a random string of 16+ characters")
        return value


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as exc:
        problems = ", ".join(str(err["loc"][0]).upper() for err in exc.errors())
        raise SystemExit(
            f"Не удалось прочитать настройки ({problems}).\n"
            "Скопируйте application/.env.example в application/.env "
            "и заполните DATABASE_URL и SECRET_KEY."
        ) from exc


settings = load_settings()
