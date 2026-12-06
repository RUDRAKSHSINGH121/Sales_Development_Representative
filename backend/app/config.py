from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./leadpilot.db"
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    gemini_api_key: str | None = None
    hunter_api_key: str | None = None
    apollo_api_key: str | None = None
    allow_direct_register: bool = False
    otp_expire_minutes: int = 10
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from_name: str = "LeadPilot"
    cors_origins: str = "http://localhost:3000,https://frontend-ten-eta-ak3xz0dtai.vercel.app,*"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
