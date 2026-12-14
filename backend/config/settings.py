import os
from pathlib import Path
from urllib.parse import unquote, urlsplit

from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent

# No login or sessions, so a new key on each start is fine and none is stored in git.
SECRET_KEY = os.environ.get("SECRET_KEY") or get_random_secret_key()
DEBUG = False
ALLOWED_HOSTS = ["localhost", "127.0.0.1"]

# D4: minutes a node may sit idle. Used when a new simulation starts (first run or reset).
IDLE_MINUTES = int(os.environ.get("IDLE_MINUTES", "5"))
if IDLE_MINUTES < 0:
    raise ValueError("IDLE_MINUTES must be 0 or more")

TRACE_PATH = BASE_DIR.parent / "data" / "01a_trace.csv"

INSTALLED_APPS = ["broker"]
ROOT_URLCONF = "config.urls"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"

# No login (out of scope): JSON only, and no user or permission checks.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "UNAUTHENTICATED_USER": None,
}

# DATABASE_URL=postgresql://user:password@host:port/name selects PostgreSQL; unset means SQLite.
url = urlsplit(os.environ.get("DATABASE_URL", ""))
if url.scheme in ("postgres", "postgresql"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": url.path.lstrip("/"),
            "USER": unquote(url.username or ""),
            "PASSWORD": unquote(url.password or ""),
            "HOST": url.hostname or "",
            "PORT": url.port or "",
        }
    }
elif url.scheme:
    raise ValueError(f"DATABASE_URL must start with postgresql://, not {url.scheme}://")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
            # SQLite has no row locks: take the write lock when a transaction starts.
            "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20},
        }
    }
