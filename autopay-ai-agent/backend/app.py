import logging

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.agents.commerce_agent import CommerceAgent
from backend.agents.fraud_agent import FraudAgent
from backend.agents.intent_agent import IntentAgent
from backend.agents.negotiation_agent import NegotiationAgent
from backend.agents.voice_payment_agent import VoicePaymentAgent
from backend.config import BASE_DIR, Config
from backend.pipeline.commerce_pipeline import AutoPayPipeline
from backend.routes.api import create_api_router
from backend.services.bedrock_client import BedrockClient
from backend.services.chat_history_store import ChatHistoryStore
from backend.services.decisioning_engine import DecisioningEngine
from backend.services.marketplace_client import MarketplaceClient
from backend.services.pinelabs_client import PineLabsClient
from backend.services.smart_retry_engine import SmartRetryEngine

logging.basicConfig(
    level=getattr(logging, Config.LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

Config.validate()

bedrock_client = BedrockClient()
intent_agent = IntentAgent(bedrock_client)
marketplace_client = MarketplaceClient()
commerce_agent = CommerceAgent(marketplace_client=marketplace_client)
negotiation_agent = NegotiationAgent(bedrock_client)
fraud_agent = FraudAgent(bedrock_client)
voice_payment_agent = VoicePaymentAgent(bedrock_client)
pinelabs_client = PineLabsClient()
decisioning_engine = DecisioningEngine()
smart_retry_engine = SmartRetryEngine()
chat_history_store = ChatHistoryStore(BASE_DIR / "data" / "chat_history.json")
pipeline = AutoPayPipeline(
    intent_agent=intent_agent,
    commerce_agent=commerce_agent,
    negotiation_agent=negotiation_agent,
    fraud_agent=fraud_agent,
    pinelabs_client=pinelabs_client,
    decisioning_engine=decisioning_engine,
    smart_retry_engine=smart_retry_engine,
)

app = FastAPI(
    title="AutoPay AI Agent API",
    description="Autonomous commerce flow: intent -> search -> negotiate -> fraud -> payment",
    version="0.1.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=Config.cors_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(
    create_api_router(
        pipeline,
        intent_agent,
        commerce_agent,
        marketplace_client,
        voice_payment_agent,
        chat_history_store,
    )
)


@app.get("/health")
def health_check() -> dict:
    return {
        "status": "ok",
        "bedrock_available": bedrock_client.is_available(),
        "bedrock_mock_mode": Config.USE_MOCK_BEDROCK,
        "pinelabs_configured": Config.is_pinelabs_configured(),
        "pinelabs_mock_mode": pinelabs_client.mock_mode,
        "dynamic_search_enabled": marketplace_client.enabled,
        "serpapi_key_configured": bool(marketplace_client.serpapi_api_key),
        "chat_history_path": str(chat_history_store.storage_path),
    }


if __name__ == "__main__":
    logger.info("Starting AutoPay AI Agent API on port %s", Config.PORT)
    uvicorn.run("backend.app:app", host="0.0.0.0", port=Config.PORT, reload=True)
