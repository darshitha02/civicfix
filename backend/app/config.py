from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
    database_url: str = "sqlite:///./civicfix.db"
    jwt_secret: str = "change-this-secret"
    jwt_expire_minutes: int = 720
    admin_email: str = "admin@civicfix.local"
    admin_password: str | None = None
    staff_email: str = "staff@civicfix.local"
    staff_password: str | None = None
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    upload_dir: str = "uploads"
    max_image_bytes: int = 5 * 1024 * 1024
    s3_bucket: str | None = None
    s3_region: str | None = None
    s3_endpoint_url: str | None = None
    s3_access_key_id: str | None = None
    s3_secret_access_key: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from: str | None = None
    smtp_use_ssl: bool = False
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_from_number: str | None = None
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
settings = Settings()
