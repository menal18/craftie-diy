import os
import ssl
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def env_bool(name, default):
    value = os.getenv(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be a boolean value")


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY")

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL")
    if not SQLALCHEMY_DATABASE_URI:
        raise RuntimeError("DATABASE_URL must be set in the backend .env file")

    FLASK_ENV = os.getenv("FLASK_ENV", "development").strip().lower()
    if FLASK_ENV != "production":
        database_host = make_url(SQLALCHEMY_DATABASE_URI).host
        if database_host and database_host.lower() not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise RuntimeError(
                "Local development DATABASE_URL must point to localhost. "
                "Update backend/.env instead of using a cloud database URL."
            )

    DATABASE_SSL = env_bool(
        "DATABASE_SSL",
        FLASK_ENV == "production",
    )
    SQLALCHEMY_ENGINE_OPTIONS = (
        {
            "connect_args": {
                "ssl": ssl.create_default_context(
                    cafile=os.getenv("DATABASE_SSL_CA") or None
                )
            }
        }
        if DATABASE_SSL
        else {}
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173",
        ).split(",")
        if origin.strip()
    ]

    MAIL_SERVER = os.getenv("MAIL_SERVER")
    MAIL_PORT = int(os.getenv("MAIL_PORT", "587"))
    MAIL_USERNAME = os.getenv("MAIL_USERNAME")
    MAIL_PASSWORD = os.getenv("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.getenv("MAIL_DEFAULT_SENDER")
    MAIL_USE_TLS = env_bool("MAIL_USE_TLS", True)
    MAIL_TIMEOUT = int(os.getenv("MAIL_TIMEOUT", "20"))

    if not JWT_SECRET_KEY:
        raise RuntimeError(
            "JWT_SECRET_KEY must be set in the backend .env file"
        )