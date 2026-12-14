from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://relevo:relevo@localhost:5432/relevo"
    secret_key: str = "cambiar-esto-por-un-valor-largo-y-aleatorio"
    token_minutos: int = 480
    bcrypt_rounds: int = 12  # las pruebas lo bajan para ir más rápido
    cors_origins: list[str] = ["http://localhost:5173"]


settings = Settings()
