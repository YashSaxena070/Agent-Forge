import os

os.environ.setdefault("ENV", "test")
os.environ.setdefault("AUTH_DISABLED", "true")
os.environ.setdefault("LLM_PROVIDER", "fake")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./data/test-import.db")
