import os

os.environ["APP_ENV"] = "test"
os.environ["DASHBOARD_AUTH_REQUIRED"] = "false"
os.environ["MEMORY_STORE"] = "true"
os.environ["SESSION_SECRET"] = "test-secret-test-secret-test-secret"

from app.config import get_settings

get_settings.cache_clear()
