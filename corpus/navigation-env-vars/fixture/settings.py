import os

DATABASE_URL = os.environ["DATABASE_URL"]
PORT = int(os.environ.get("PORT", "8080"))
DEBUG = os.environ.get("APP_DEBUG", "false") == "true"
CACHE_DIR = os.getenv("CACHE_DIR")
SECRET = os.environ["APP_SECRET"]
LOG_LEVEL = os.getenv("LOG_LEVEL", "info")
