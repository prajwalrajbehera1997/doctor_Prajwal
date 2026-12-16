from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "mysql+pymysql://root:YOUR_MYSQL_PASSWORD@localhost:3306/clinic_management"
    jwt_secret: str = "change-this-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480
    frontend_url: str
    upload_dir: str = "./uploads"
    debug: bool = False
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    email_from: str | None = None
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    meta_whatsapp_access_token: str | None = None
    meta_whatsapp_phone_number_id: str | None = None
    meta_whatsapp_api_version: str = "v21.0"
    whatsapp_template_booked: str | None = None
    whatsapp_template_confirmed: str | None = None
    whatsapp_template_cancelled: str | None = None
    whatsapp_template_updated: str | None = None
    whatsapp_template_reminder: str | None = None
    whatsapp_template_language: str = "en"
    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str | None = None
    google_token_encryption_key: str | None = None
    google_service_account_file: str | None = None

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )


settings = Settings()
