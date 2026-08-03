"""Application configuration.

All settings are loaded from environment variables (or a local ``.env`` file).
Nothing secret is ever hard-coded: the bot token, database DSN and proxy are
read exclusively from the environment.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

#: Project root: the directory that *contains* the ``bot`` package.  Relative
#: paths from .env (``data``, ``downloads``, ``logs/bot.log``, ``cookies.txt``)
#: are anchored here so they land next to docker-compose.yml -- which is where
#: the container bind-mounts them -- instead of inside the package directory.
BASE_DIR = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Raised when mandatory configuration is missing or invalid."""


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", str(BASE_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- Telegram -------------------------------------------------------
    bot_token: str = ""
    admin_ids: str = ""  # comma separated list of Telegram IDs
    telegram_api_url: str = ""  # set when using a local Bot API server
    max_upload_mb: int = 50  # 2000 with a local Bot API server
    premium_max_upload_mb: int = 50  # premium users may get a bigger cap

    # --- Storage --------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///data/bot.db"
    data_dir: Path = Path("data")
    download_dir: Path = Path("downloads")
    cache_max_gb: float = 5.0
    cache_ttl_minutes: int = 120
    cleanup_interval_minutes: int = 60
    delete_after_send: bool = True

    # --- Limits / queue -------------------------------------------------
    rate_limit_free: int = 10
    rate_limit_window_minutes: int = 60
    worker_count: int = 3
    queue_max_size: int = 500
    max_user_concurrent_free: int = 1
    max_user_concurrent_premium: int = 3
    throttle_seconds: float = 0.7
    max_duration_minutes: int = 180
    max_playlist_items: int = 10

    # --- yt-dlp ---------------------------------------------------------
    cookies_file: Path = Path("cookies.txt")
    proxy: str = ""
    ydl_socket_timeout: int = 30
    ydl_retries: int = 3
    ydl_fragment_retries: int = 10
    ydl_concurrent_fragments: int = 4
    prefer_h264: bool = False
    audio_bitrate: str = "320"

    # --- UX -------------------------------------------------------------
    default_language: str = "en"
    default_quality: str = "best"
    progress_update_seconds: float = 3.0

    # --- Observability --------------------------------------------------
    log_level: str = "INFO"
    log_file: Path = Path("logs/bot.log")
    log_max_bytes: int = 5 * 1024 * 1024
    log_backup_count: int = 5
    health_enabled: bool = True
    health_host: str = "0.0.0.0"
    health_port: int = 8080

    # ------------------------------------------------------------------
    # Validators / normalisation
    # ------------------------------------------------------------------
    @field_validator("database_url")
    @classmethod
    def _normalise_dsn(cls, value: str) -> str:
        """Force async drivers so a plain libpq/sqlite DSN also works."""
        value = value.strip()
        if value.startswith("postgres://"):
            value = "postgresql://" + value[len("postgres://") :]
        if value.startswith("postgresql://"):
            value = "postgresql+asyncpg://" + value[len("postgresql://") :]
        if value.startswith("sqlite://") and "+aiosqlite" not in value:
            value = "sqlite+aiosqlite://" + value[len("sqlite://") :]
        return value

    @field_validator("log_level")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("data_dir", "download_dir", "log_file", "cookies_file")
    @classmethod
    def _absolute(cls, value: Path) -> Path:
        return value if value.is_absolute() else (BASE_DIR / value)

    @field_validator("database_url")
    @classmethod
    def _absolute_sqlite(cls, value: str) -> str:
        """Anchor a relative SQLite path to :data:`BASE_DIR`.

        SQLAlchemy resolves a relative SQLite path against the *process* working
        directory, while :meth:`ensure_dirs` creates it under ``BASE_DIR``.  If
        the bot is launched from anywhere other than the project root those two
        disagree and the bot silently opens a second, empty database.
        """
        if not value.startswith("sqlite"):
            return value
        scheme, separator, path = value.partition("///")
        if not separator or not path or path.startswith(":"):
            return value  # ``:memory:`` or an unusual DSN - leave it alone
        if Path(path).is_absolute():
            return value
        return f"{scheme}///{(BASE_DIR / path).as_posix()}"

    # ------------------------------------------------------------------
    # Derived helpers
    # ------------------------------------------------------------------
    @property
    def admins(self) -> set[int]:
        ids: set[int] = set()
        for chunk in self.admin_ids.replace(";", ",").split(","):
            chunk = chunk.strip()
            if chunk.lstrip("-").isdigit():
                ids.add(int(chunk))
        return ids

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def cache_max_bytes(self) -> int:
        return int(self.cache_max_gb * 1024**3)

    def upload_limit_bytes(self, premium: bool = False) -> int:
        mb = self.premium_max_upload_mb if premium else self.max_upload_mb
        return int(mb) * 1024 * 1024

    def is_admin(self, user_id: int) -> bool:
        return user_id in self.admins

    def ensure_dirs(self) -> None:
        """Create every directory the bot writes to."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.download_dir.mkdir(parents=True, exist_ok=True)
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        if self.is_sqlite:
            path = self.database_url.split("///", 1)[-1]
            if path and path != ":memory:":
                db_path = Path(path)
                if not db_path.is_absolute():
                    db_path = BASE_DIR / db_path
                db_path.parent.mkdir(parents=True, exist_ok=True)

    def validate_runtime(self) -> None:
        """Fail fast on start-up when the configuration cannot work."""
        if not self.bot_token or ":" not in self.bot_token:
            raise ConfigError(
                "BOT_TOKEN is missing or malformed. Copy .env.example to .env "
                "and paste the token issued by @BotFather."
            )
        if self.worker_count < 1:
            raise ConfigError("WORKER_COUNT must be >= 1")
        if self.cache_max_gb <= 0:
            raise ConfigError("CACHE_MAX_GB must be > 0")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached singleton settings instance."""
    return Settings()


settings = get_settings()
