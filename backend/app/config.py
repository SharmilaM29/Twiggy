from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Either location works; the project-root .env wins if both exist.
        env_file=(str(ROOT_DIR / "backend" / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    mongodb_uri: str = ""
    mongodb_db: str = "twiggy_genie"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    jwt_secret: str = "dev-insecure-secret-change-in-env"
    jwt_algorithm: str = "HS256"
    jwt_exp_hours: int = 24 * 7
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    use_in_memory_db: bool = False
    confirmation_ttl_seconds: int = 300
    high_value_threshold: int = 2000

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
