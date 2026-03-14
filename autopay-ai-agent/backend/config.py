import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)


class Config:
    APP_NAME = os.getenv("APP_NAME", "AutoPay AI Agent")
    PINELABS_CLIENT_ID = os.getenv("PINELABS_CLIENT_ID", "")
    PINELABS_CLIENT_SECRET = os.getenv("PINELABS_CLIENT_SECRET", "")
    PINELABS_BASE_URL = os.getenv("PINELABS_BASE_URL", "https://pluraluat.v2.pinepg.in/api")
    AWS_REGION = os.getenv("AWS_DEFAULT_REGION", "us-east-1")
    BEDROCK_MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "anthropic.claude-3-sonnet-20240229-v1:0")
    BEDROCK_FALLBACK_MODEL_ID = os.getenv("BEDROCK_FALLBACK_MODEL_ID", "amazon.titan-text-express-v1")
    USE_MOCK_BEDROCK = os.getenv("USE_MOCK_BEDROCK", "false").strip().lower() == "true"
    USE_MOCK_PINELABS = os.getenv("USE_MOCK_PINELABS", "true").strip().lower() == "true"
    ALLOW_PAYMENT_FALLBACK = os.getenv("ALLOW_PAYMENT_FALLBACK", "true").strip().lower() == "true"
    DEMO_UPI_ID = os.getenv("DEMO_UPI_ID", "demo@upi")
    ENABLE_DYNAMIC_SEARCH = os.getenv("ENABLE_DYNAMIC_SEARCH", "true").strip().lower() == "true"
    MARKETPLACE_SOURCES = os.getenv("MARKETPLACE_SOURCES", "amazon,flipkart,meesho")
    SERPAPI_API_KEY = os.getenv("SERPAPI_API_KEY", "")
    LIVE_PRICE_PAGE_FETCH = os.getenv("LIVE_PRICE_PAGE_FETCH", "true").strip().lower() == "true"
    HTTP_TIMEOUT_SECONDS = int(os.getenv("HTTP_TIMEOUT_SECONDS", "8"))
    CORS_ORIGINS = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500,http://localhost:5173,http://127.0.0.1:5173",
    )
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
    PORT = int(os.getenv("PORT", 8080))

    @classmethod
    def validate(cls):
        if not cls.PINELABS_CLIENT_ID or not cls.PINELABS_CLIENT_SECRET:
            print(
                "WARNING: PINELABS_CLIENT_ID or PINELABS_CLIENT_SECRET is missing. "
                "Pine Labs will run in mock mode unless configured."
            )

    @classmethod
    def is_pinelabs_configured(cls):
        return bool(cls.PINELABS_CLIENT_ID and cls.PINELABS_CLIENT_SECRET)

    @classmethod
    def cors_origins(cls) -> list[str]:
        return [origin.strip() for origin in cls.CORS_ORIGINS.split(",") if origin.strip()]

    @classmethod
    def marketplace_sources(cls) -> list[str]:
        return [source.strip().lower() for source in cls.MARKETPLACE_SOURCES.split(",") if source.strip()]
