from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    """Application settings loaded from ``.env`` at the repository root."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    acestep_api_base: str = "http://127.0.0.1:8001"
    acestep_api_key: str = ""
    workbench_bind: str = "127.0.0.1"
    workbench_port: int = 8787
    workbench_log_level: str = "info"

    data_dir: str = "data"
    output_dir: str = "output"
    profiles_file: str = "config/profiles.toml"
    database_path: str = "data/workbench.sqlite3"

    pymss_bin: str = ".venv-pymss/bin/pymss"
    pymss_model_alias: str = "melband_4stem_ft_large"
    pymss_model_type: str = "mel_band_roformer"
    pymss_device: str = "mlx"
    pymss_user_models: str = "data/pymss/user_models.json"
    pymss_model_dir: str = "models/pymss/MelBandRoformer4StemFTLarge"

    max_upload_mb: int = 1024
    generation_timeout_seconds: int = 3600
    separation_timeout_seconds: int = 3600
    export_timeout_seconds: int = 1800
    ace_poll_seconds: float = 2.0
    export_sample_rate: int = 44100
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"

    @property
    def repo_root(self) -> Path:
        return PROJECT_ROOT

    def path(self, value: str | Path) -> Path:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            candidate = self.repo_root / candidate
        return candidate.resolve(strict=False)

    @property
    def data_path(self) -> Path:
        return self.path(self.data_dir)

    @property
    def output_path(self) -> Path:
        return self.path(self.output_dir)

    @property
    def database_file(self) -> Path:
        return self.path(self.database_path)

    @property
    def profiles_path(self) -> Path:
        return self.path(self.profiles_file)

    @property
    def pymss_executable(self) -> Path:
        return self.path(self.pymss_bin)

    @property
    def pymss_registry_file(self) -> Path:
        return self.path(self.pymss_user_models)

    @property
    def pymss_model_path(self) -> Path:
        return self.path(self.pymss_model_dir)

    @property
    def projects_path(self) -> Path:
        return self.data_path / "projects"

    @property
    def job_logs_path(self) -> Path:
        return self.data_path / "logs" / "jobs"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        for directory in (
            self.data_path,
            self.output_path,
            self.projects_path,
            self.job_logs_path,
            self.database_file.parent,
            self.pymss_registry_file.parent,
        ):
            directory.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
