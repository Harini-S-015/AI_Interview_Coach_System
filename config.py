import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_dotenv(dotenv_path: Path) -> None:
    """Load simple KEY=VALUE pairs from a .env file if python-dotenv is absent."""
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(dotenv_path)
        return
    except ImportError:
        pass

    if not dotenv_path.exists():
        return

    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_dotenv(BASE_DIR / ".env")


class Config:
    """Base application configuration."""

    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")
    DATABASE_PATH = os.environ.get(
        "DATABASE_PATH", str(BASE_DIR / "database" / "database.db")
    )
    DATASET_PATH = os.environ.get(
        "DATASET_PATH", str(BASE_DIR / "datasets" / "interview_questions.json")
    )
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024  # 5 MB
    ALLOWED_RESUME_EXTENSIONS = {"txt", "md", "pdf", "json"}
    CODING_TIMEOUT_SECONDS = int(os.environ.get("CODING_TIMEOUT_SECONDS", "3"))
    LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
    TESTING = False


class TestingConfig(Config):
    """Configuration for automated test runs."""

    TESTING = True
    SECRET_KEY = "test-secret-key"
    CODING_TIMEOUT_SECONDS = 2
