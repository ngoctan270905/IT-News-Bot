from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
        Lớp cấu hình trung tâm của ứng dụng.

        Lớp này kế thừa từ BaseSettings của Pydantic để tự động
        đọc cấu hình từ biến môi trường (environment variables)
        và file `.env`.
    """

    PROJECT_NAME: str
    ENVIRONMENT: str

    # API
    API_V1_STR: str

    # Telegram
    TELEGRAM_BOT_TOKEN: str
    TELEGRAM_CHANNEL_ID: str

    # Scheduler (default: 08:00 Asia/Ho_Chi_Minh)
    SCHEDULE_HOUR: int = 15
    SCHEDULE_MINUTE: int = 1
    TIMEZONE: str = "Asia/Ho_Chi_Minh"

    # MongoDB Settings
    MONGODB_URL: str
    DATABASE_NAME: str

    GEMINI_API_KEY: str
    GEMINI_MODEL: str

    # AI (OpenAI optional)
    OPENAI_API_KEY: str | None = None
    OPENAI_MODEL: str = "gpt-3.5-turbo"

    # Webhook (optional for production/ngrok)
    WEBHOOK_URL: str | None = None

    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True)


settings = Settings()
