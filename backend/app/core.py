from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Forsat API"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://forsat:forsat_dev_only@localhost:5432/forsat"
    environment: str = "development"
    jwt_secret_key: str = "local-development-jwt-secret-change-before-deploy"
    otp_pepper: str = "local-development-otp-pepper-change-before-deploy"
    access_token_minutes: int = 30
    otp_ttl_seconds: int = 180
    otp_max_attempts: int = 5
    otp_window_seconds: int = 900
    otp_max_requests: int = 3
    otp_debug_response: bool = False
    dev_auth_enabled: bool = True
    payments_sandbox_enabled: bool = False
    payments_require_checkout: bool = False
    kavenegar_api_key: str = ""
    kavenegar_otp_template: str = ""
    kavenegar_timeout_seconds: float = 10.0
    ai_api_key: str = ""
    ai_base_url: str = "https://api.openai.com/v1"
    ai_model: str = "gpt-4o-mini"
    media_root: str = "media"
    admin_login_email: str = "babaairport@yahoo.com"
    admin_bootstrap_password: str = ""
    admin_login_max_attempts: int = 5
    admin_login_lockout_minutes: int = 15
    admin_totp_encryption_key: str = ""
    admin_mfa_token_minutes: int = 5
    admin_mfa_enabled: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
