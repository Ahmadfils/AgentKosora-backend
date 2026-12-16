from functools import lru_cache
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_DEV_JWT_SECRET = "dev-insecure-secret-change-me-please"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "AgentKosora"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Literal["development", "test", "production"] = "development"
    DEBUG: bool = False
    LEGACY_COMPAT: bool = False

    # Database
    DATABASE_URL: str = "sqlite:///./agentkosora.db"
    AUTO_CREATE_TABLES: bool = True

    # Authentication
    JWT_SECRET_KEY: SecretStr = SecretStr(_DEV_JWT_SECRET)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    # Optional shared invite code required by POST /auth/guest (empty = open invites).
    INVITE_CODE: SecretStr = SecretStr("")

    # Brevo transactional email (empty key disables sending)
    BREVO_API_KEY: SecretStr = SecretStr("")
    BREVO_SENDER_EMAIL: str = ""
    BREVO_SENDER_NAME: str = "AgentKosora"

    # Gemini / LLM
    GEMINI_API_KEY: SecretStr = SecretStr("")
    LLM_MODEL: str = "gemini-2.5-flash"
    LLM_TIMEOUT_SECONDS: int = 60
    LLM_MAX_CONCURRENCY: int = 4
    LLM_MIN_CONFIDENCE: float = 0.5
    LLM_MAX_RETRIES: int = 2

    # OCR
    TESSERACT_PATH: str = "tesseract"
    OCR_LANGUAGES: str = "fra+eng"
    MAX_UPLOAD_SIZE: int = 10 * 1024 * 1024
    ALLOWED_EXTENSIONS: Annotated[list[str], NoDecode] = [".pdf", ".png", ".jpg", ".jpeg"]
    MAX_PDF_PAGES: int = 10
    OCR_MAX_IMAGE_PX: int = 3000

    # Optional RAG (vector retrieval)
    RAG_ENABLED: bool = False
    CHROMA_PERSIST_DIRECTORY: str = "./chroma_db"

    # HTTP
    ALLOWED_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:8080",
        "http://localhost:5173",
    ]
    GZIP_MIN_SIZE: int = 1000
    LOG_JSON: bool = False

    # Background batches
    BATCH_STALE_MINUTES: int = 15

    @field_validator("ALLOWED_ORIGINS", "ALLOWED_EXTENSIONS", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _validate_environment(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            secret = self.JWT_SECRET_KEY.get_secret_value()
            if not secret or len(secret) < 32 or "change-me" in secret.lower():
                raise ValueError(
                    "JWT_SECRET_KEY must be configured with at least 32 characters in production"
                )
            if not self.DATABASE_URL:
                raise ValueError("DATABASE_URL is required in production")
            # Schema changes must go through Alembic outside development.
            object.__setattr__(self, "AUTO_CREATE_TABLES", False)
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def allowed_extensions(self) -> set[str]:
        return {extension.lower() for extension in self.ALLOWED_EXTENSIONS}

    @property
    def jwt_secret(self) -> str:
        return self.JWT_SECRET_KEY.get_secret_value()

    @property
    def gemini_api_key(self) -> str:
        return self.GEMINI_API_KEY.get_secret_value()

    @property
    def brevo_api_key(self) -> str:
        return self.BREVO_API_KEY.get_secret_value()

    @property
    def invite_code(self) -> str:
        return self.INVITE_CODE.get_secret_value()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
