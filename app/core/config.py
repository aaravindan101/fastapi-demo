from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    app_name: str = "FastAPI Demo"
    debug: bool = True
    database_url: str = "sqlite:///./app.db"

    # Gmail API Configuration
    gmail_credentials_json: str = ""  # Path to credentials JSON or inline JSON
    gmail_user_id: str = "me"  # Gmail user ID, default "me" for authenticated user

    # Anthropic API Configuration
    anthropic_api_key: str = ""  # Will be provided later
    anthropic_model: str = "claude-3-5-sonnet-20241022"  # Default model

    # Application Configuration
    default_max_emails: int = 100
    analysis_batch_size: int = 10  # Threads per batch to Anthropic
    default_gmail_query: str = (
        "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"
    )

    # System Label Names (exact case-sensitive names)
    system_label_names: list[str] = [
        "action_needed",
        "fyi",
        "unimportant",
        "predicted_spam",
    ]

    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=False
    )


settings = Settings()
