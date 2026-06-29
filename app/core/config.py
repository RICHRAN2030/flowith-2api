from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Optional

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding='utf-8',
        extra="ignore"
    )

    APP_NAME: str = "flowith-2api"
    APP_VERSION: str = "1.5.0"
    DESCRIPTION: str = "将 flowith.io 网页聊天转换为兼容 OpenAI 格式 API 的代理。支持聊天和生图。"

    API_MASTER_KEY: Optional[str] = None
    FLOWITH_AUTH_TOKEN: Optional[str] = None

    API_REQUEST_TIMEOUT: int = 180
    IMAGE_POLL_TIMEOUT: int = 120
    IMAGE_POLL_INTERVAL: int = 3
    PORT: int = 8088
    HOST: str = "0.0.0.0"

    SUPABASE_URL: str = "https://aibdxsebwhalbnugsqel.supabase.co"
    SUPABASE_ANON_KEY: str = "sb_publishable_qPCinc8LE8ChpdT7Pf79tQ_eryz5udr"

    DEFAULT_MODEL: str = "flowith-gpt-5.5"
    KNOWN_MODELS: List[str] = [
        "flowith-claude-4.6-sonnet",
        "flowith-claude-haiku-4.5",
        "flowith-claude-opus-4.7",
        "flowith-claude-opus-4.8",
        "flowith-deepseek-v4-flash",
        "flowith-deepseek-v4-pro",
        "flowith-gemini-2.5-pro",
        "flowith-gemini-3-flash-preview",
        "flowith-gemini-3.1-pro-preview",
        "flowith-gemini-3.5-flash",
        "flowith-gpt-4.1",
        "flowith-gpt-5.4",
        "flowith-gpt-5.4-mini",
        "flowith-gpt-5.4-pro",
        "flowith-gpt-5.5",
        "flowith-gpt-5.5-pro",
        "flowith-gpt-oss-120b",
        "flowith-grok-4.3",
        "flowith-kimi-k2.5",
        "flowith-minimax-m2.5",
        "flowith-minimax-m3",
    ]

    DEFAULT_IMAGE_MODEL: str = "flowith-gpt-image-1"
    KNOWN_IMAGE_MODELS: List[str] = [
        "flowith-flux-2",
        "flowith-flux.1-kontext-max",
        "flowith-flux.1-kontext-pro",
        "flowith-gemini-2.5-flash-image",
        "flowith-gemini-3-pro-image",
        "flowith-gemini-3.1-flash-image",
        "flowith-gpt-image-1",
        "flowith-gpt-image-2",
        "flowith-recraft-v3",
        "flowith-recraft-v4",
        "flowith-reve",
        "flowith-seedream-5-0-260128",
        "flowith-seedream-v4.5",
        "flowith-wan-25-preview",
        "flowith-z-image-turbo",
    ]

settings = Settings()
