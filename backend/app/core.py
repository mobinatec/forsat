from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Forsat API"
    app_version: str = "0.1.0"
    database_url: str = "postgresql+psycopg://forsat:forsat_dev_only@localhost:5432/forsat"
    environment: str = "development"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
