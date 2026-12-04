"""Application configuration, loaded from environment variables when available."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


class Config:
    # Flask needs some key to sign the login cookie and CSRF tokens. This site is only for a few
    # friends, so a fixed default is enough; set SECRET_KEY in .env if you ever want your own.
    SECRET_KEY = os.getenv("SECRET_KEY") or "exalted-chronicle"  # an empty SECRET_KEY= in .env also falls back
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    TIMEZONE = os.getenv("TIMEZONE", "America/Sao_Paulo")
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL", f"sqlite:///{(BASE_DIR / 'instance' / 'exalted.db').as_posix()}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    WTF_CSRF_TIME_LIMIT = None
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
