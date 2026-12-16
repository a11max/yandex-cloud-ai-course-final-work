from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")


def _assistant_prompt() -> str:
    """Load the editable prompt file; retain the old env setting as fallback."""
    configured = os.getenv("ASSISTANT_PROMPT_FILE", "").strip()
    prompt_path = Path(configured) if configured else ROOT_DIR / "prompts" / "system_prompt.txt"
    if not prompt_path.is_absolute():
        prompt_path = ROOT_DIR / prompt_path
    try:
        if prompt_path.is_file():
            prompt = prompt_path.read_text(encoding="utf-8").strip()
            if prompt:
                return prompt
    except OSError:
        pass
    legacy = os.getenv("ASSISTANT_INSTRUCTIONS", "").strip()
    if legacy:
        return legacy
    return "Ты — ассистент по базе знаний. Используй файловый поиск, отвечай по источникам, не выдумывай отсутствующие сведения. Отвечай на русском языке."


def _base_path() -> str:
    """URL prefix used when the app is mounted below a reverse-proxy path."""
    raw = os.getenv("APP_BASE_PATH", "").strip()
    if raw in {"", "/"}:
        return ""
    value = "/" + raw.strip("/")
    if any(part in value for part in ("?", "#", "\\")) or ".." in value.split("/"):
        raise RuntimeError("APP_BASE_PATH must be a simple URL path, e.g. /rag_web_assistant")
    return value


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int, minimum: int = 0) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}")
    return value


def _path(name: str, default: Path) -> Path:
    raw = os.getenv(name, "").strip()
    value = Path(raw) if raw else default
    return value if value.is_absolute() else ROOT_DIR / value


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Максименко А.Н.")
    app_env: str = os.getenv("APP_ENV", "development").lower()
    app_timezone: str = os.getenv("APP_TIMEZONE", "Europe/Moscow")
    app_base_path: str = _base_path()
    secret_key: str = os.getenv("APP_SECRET_KEY", "")
    secure_cookies: bool = _bool("APP_SECURE_COOKIES", os.getenv("APP_ENV", "development").lower() == "production")
    session_idle_minutes: int = _int("SESSION_IDLE_MINUTES", 60, 5)
    session_absolute_hours: int = _int("SESSION_ABSOLUTE_HOURS", 12, 1)
    max_login_attempts: int = _int("MAX_LOGIN_ATTEMPTS", 5, 1)
    login_window_minutes: int = _int("LOGIN_WINDOW_MINUTES", 15, 1)

    database_path: Path = Path(os.getenv("DATABASE_PATH", str(ROOT_DIR / "storage" / "rag_app.db")))
    yandex_api_key: str = os.getenv("api_key", os.getenv("YANDEX_API_KEY", ""))
    yandex_folder_id: str = os.getenv("folder_id", os.getenv("YANDEX_FOLDER_ID", ""))
    vector_store_id: str = os.getenv("VECTOR_STORE_ID", "")
    schedule_file: Path = _path("SCHEDULE_FILE", ROOT_DIR / "data" / "14-расписание осень 2026.xlsx")
    labs_dir: Path = _path("LABS_DIR", ROOT_DIR / "data" / "labs")
    web_search_enabled: bool = _bool("ENABLE_WEB_SEARCH", True)
    web_search_context_size: str = os.getenv("WEB_SEARCH_CONTEXT_SIZE", "medium").strip().lower()
    agent_max_tool_rounds: int = _int("AGENT_MAX_TOOL_ROUNDS", 5, 1)
    reasoning_effort: str = os.getenv("REASONING_EFFORT", "").strip().lower()
    yandex_base_url: str = os.getenv("YANDEX_BASE_URL", "https://ai.api.cloud.yandex.net/v1")
    model: str = os.getenv("YANDEX_MODEL", "deepseek-v4.1-flash")
    assistant_instructions: str = _assistant_prompt()
    max_output_tokens: int = _int("MAX_OUTPUT_TOKENS", 4096, 128)
    max_input_characters: int = _int("MAX_INPUT_CHARACTERS", 10000, 100)
    file_search_max_results: int = _int("FILE_SEARCH_MAX_RESULTS", 10, 1)
    openai_timeout_seconds: int = _int("OPENAI_TIMEOUT_SECONDS", 180, 10)

    rate_limit_per_minute: int = _int("RATE_LIMIT_PER_MINUTE", 5, 1)
    rate_limit_per_hour: int = _int("RATE_LIMIT_PER_HOUR", 30, 1)
    default_daily_limit: int = _int("DEFAULT_DAILY_LIMIT", 30, 1)
    default_monthly_limit: int = _int("DEFAULT_MONTHLY_LIMIT", 500, 1)
    global_monthly_request_limit: int = _int("GLOBAL_MONTHLY_REQUEST_LIMIT", 0, 0)
    global_monthly_token_limit: int = _int("GLOBAL_MONTHLY_TOKEN_LIMIT", 0, 0)
    max_concurrent_requests_per_user: int = _int("MAX_CONCURRENT_REQUESTS", 1, 1)
    pending_request_timeout_minutes: int = _int("PENDING_REQUEST_TIMEOUT_MINUTES", 20, 1)

    chunk_size_tokens: int = _int("CHUNK_SIZE_TOKENS", 800, 100)
    chunk_overlap_tokens: int = _int("CHUNK_OVERLAP_TOKENS", 100, 0)
    ingestion_wait_seconds: int = _int("INGESTION_WAIT_SECONDS", 240, 10)
    max_upload_bytes: int = _int("MAX_UPLOAD_BYTES", 30 * 1024 * 1024, 1024)

    def __post_init__(self) -> None:
        try:
            ZoneInfo(self.app_timezone)
        except ZoneInfoNotFoundError as exc:
            raise RuntimeError(f"Unknown APP_TIMEZONE: {self.app_timezone}") from exc
        if self.chunk_overlap_tokens >= self.chunk_size_tokens:
            raise RuntimeError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_SIZE_TOKENS")
        if self.web_search_context_size not in {"low", "medium", "high"}:
            raise RuntimeError("WEB_SEARCH_CONTEXT_SIZE must be low, medium or high")
        if self.reasoning_effort and self.reasoning_effort not in {"minimal", "low", "medium", "high", "xhigh"}:
            raise RuntimeError("REASONING_EFFORT must be minimal, low, medium, high or xhigh")
        if self.app_env == "production":
            if len(self.secret_key) < 32 or self.secret_key.startswith("REPLACE_"):
                raise RuntimeError("APP_SECRET_KEY must be a generated secret of at least 32 characters in production")
            if not self.secure_cookies:
                raise RuntimeError("APP_SECURE_COOKIES must be true in production; use HTTPS")

    @property
    def cookie_path(self) -> str:
        # Keep the session cookie scoped to this app when sharing one IP/host.
        return f"{self.app_base_path}/" if self.app_base_path else "/"

    @property
    def model_uri(self) -> str:
        model = self.model.strip()
        if model.startswith("gpt://"):
            return model
        if not self.yandex_folder_id:
            raise RuntimeError("Set folder_id / YANDEX_FOLDER_ID in .env")
        return f"gpt://{self.yandex_folder_id}/{model.lstrip('/')}"

    @property
    def timezone(self) -> ZoneInfo:
        return ZoneInfo(self.app_timezone)

    def validate_yandex(self, require_vector_store: bool = True) -> None:
        missing = []
        if not self.yandex_api_key:
            missing.append("api_key / YANDEX_API_KEY")
        if not self.yandex_folder_id:
            missing.append("folder_id / YANDEX_FOLDER_ID")
        if require_vector_store and not self.vector_store_id:
            missing.append("VECTOR_STORE_ID")
        if missing:
            raise RuntimeError("Missing Yandex settings: " + ", ".join(missing))


settings = Settings()
