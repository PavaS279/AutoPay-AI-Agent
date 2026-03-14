from fastapi import APIRouter, HTTPException, Query

from backend.agents.commerce_agent import CommerceAgent
from backend.agents.intent_agent import IntentAgent
from backend.agents.voice_payment_agent import VoicePaymentAgent
from backend.models.schemas import (
    ChatHistoryClearResponse,
    ChatHistoryEntry,
    ChatHistoryListResponse,
    IntentRequest,
    IntentResult,
    PaymentConfirmRequest,
    PaymentResult,
    PaymentStatusRequest,
    ProductOption,
    PurchaseRequest,
    PurchaseResponse,
    SourceConnectionsResponse,
    SourceConnectionsTestRequest,
    SourceConnectionsTestResponse,
    SourceConnectionsUpdateRequest,
    VoicePurchaseRequest,
    VoicePurchaseResponse,
)
from backend.pipeline.commerce_pipeline import AutoPayPipeline
from backend.services.chat_history_store import ChatHistoryStore
from backend.services.connection_service import ConnectionService
from backend.services.marketplace_client import MarketplaceClient


def create_api_router(
    pipeline: AutoPayPipeline,
    intent_agent: IntentAgent,
    commerce_agent: CommerceAgent,
    marketplace_client: MarketplaceClient,
    voice_payment_agent: VoicePaymentAgent,
    chat_history_store: ChatHistoryStore,
) -> APIRouter:
    router = APIRouter()

    @router.get("/")
    def root() -> dict:
        return {
            "name": "AutoPay AI Agent",
            "version": "0.1.0",
            "endpoints": [
                "/health",
                "/api/intent/parse",
                "/api/purchase",
                "/api/checkout/agentic",
                "/api/purchase/confirm",
                "/api/purchase/status",
                "/api/voice/purchase",
                "/api/demo/products",
                "/api/chat/history",
            ],
        }

    @router.post("/api/intent/parse", response_model=IntentResult)
    def parse_intent(payload: IntentRequest) -> IntentResult:
        try:
            return intent_agent.parse_intent(payload.message)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Intent parsing failed: {exc}") from exc

    @router.get("/api/demo/products", response_model=list[ProductOption])
    def demo_products() -> list[ProductOption]:
        demo_intent = intent_agent.parse_intent("Buy the best protein powder under INR 1500")
        return commerce_agent.search_products(demo_intent, limit=5)

    @router.post("/api/purchase", response_model=PurchaseResponse)
    def purchase(payload: PurchaseRequest) -> PurchaseResponse:
        try:
            result = pipeline.execute(payload)
            chat_history_store.add_purchase_run(payload.message, result.model_dump())
            return result
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Purchase pipeline failed: {exc}") from exc

    @router.post("/api/checkout/agentic", response_model=PurchaseResponse)
    def agentic_checkout(payload: PurchaseRequest) -> PurchaseResponse:
        try:
            agentic_payload = payload.model_copy(
                update={
                    "payment_mode": "auto",
                    "enable_smart_retry": True,
                }
            )
            return pipeline.execute(agentic_payload)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Agentic checkout failed: {exc}") from exc

    @router.post("/api/purchase/confirm", response_model=PaymentResult)
    def confirm_purchase(payload: PaymentConfirmRequest) -> PaymentResult:
        try:
            return pipeline.confirm_payment(
                amount_inr=payload.amount_inr,
                product_name=payload.product_name,
                upi_id=payload.upi_id,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Payment confirmation failed: {exc}") from exc

    @router.post("/api/purchase/status", response_model=PaymentResult)
    def purchase_status(payload: PaymentStatusRequest) -> PaymentResult:
        try:
            return pipeline.fetch_payment_status(order_id=payload.order_id)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Payment status fetch failed: {exc}") from exc

    @router.post("/api/voice/purchase", response_model=VoicePurchaseResponse)
    def voice_purchase(payload: VoicePurchaseRequest) -> VoicePurchaseResponse:
        try:
            normalized_message = voice_payment_agent.normalize_transcript(payload.transcript)
            voice_verified = voice_payment_agent.verify_voice_intent(
                transcript=normalized_message,
                require_confirmation_phrase=payload.require_confirmation_phrase,
                confirmation_phrase=payload.confirmation_phrase,
            )
            if not voice_verified:
                raise HTTPException(status_code=400, detail="Voice confirmation phrase missing or invalid.")

            purchase_payload = PurchaseRequest(
                message=normalized_message,
                payment_mode=payload.payment_mode,
                upi_id=payload.upi_id,
                enable_smart_retry=payload.enable_smart_retry,
            )
            purchase = pipeline.execute(purchase_payload)
            return VoicePurchaseResponse(
                voice_verified=True,
                normalized_message=normalized_message,
                purchase=purchase,
            )
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Voice purchase failed: {exc}") from exc

    @router.get("/api/connections", response_model=SourceConnectionsResponse)
    def get_connections() -> SourceConnectionsResponse:
        env_map = ConnectionService.read_env()
        serpapi_key = env_map.get("SERPAPI_API_KEY", marketplace_client.serpapi_api_key)
        status = marketplace_client.connection_status()
        return SourceConnectionsResponse(
            dynamic_search_enabled=status["dynamic_search_enabled"],
            serpapi_key_configured=bool(serpapi_key),
            serpapi_key_masked=ConnectionService.mask_secret(serpapi_key),
            sources=status["sources"],
        )

    @router.put("/api/connections", response_model=SourceConnectionsResponse)
    def update_connections(payload: SourceConnectionsUpdateRequest) -> SourceConnectionsResponse:
        normalized_sources = [src.lower().strip() for src in payload.sources if src.strip()]
        existing_env = ConnectionService.read_env()
        incoming_key = payload.serpapi_api_key.strip()
        resolved_key = incoming_key or existing_env.get("SERPAPI_API_KEY", marketplace_client.serpapi_api_key)
        ConnectionService.upsert_env(
            {
                "SERPAPI_API_KEY": resolved_key,
                "ENABLE_DYNAMIC_SEARCH": "true" if payload.dynamic_search_enabled else "false",
                "MARKETPLACE_SOURCES": ",".join(normalized_sources),
            }
        )
        marketplace_client.configure(
            enabled=payload.dynamic_search_enabled,
            sources=normalized_sources,
            serpapi_api_key=resolved_key,
        )
        status = marketplace_client.connection_status()
        return SourceConnectionsResponse(
            dynamic_search_enabled=status["dynamic_search_enabled"],
            serpapi_key_configured=bool(marketplace_client.serpapi_api_key),
            serpapi_key_masked=ConnectionService.mask_secret(marketplace_client.serpapi_api_key),
            sources=status["sources"],
        )

    @router.post("/api/connections/test", response_model=SourceConnectionsTestResponse)
    def test_connections(payload: SourceConnectionsTestRequest) -> SourceConnectionsTestResponse:
        result = marketplace_client.test_connection(query=payload.query, budget_inr=payload.budget_inr)
        return SourceConnectionsTestResponse(
            ok=bool(result.get("ok")),
            message=str(result.get("message", "")),
            results_found=int(result.get("results_found", 0)),
            by_source=result.get("by_source", {}),
        )

    @router.get("/api/chat/history", response_model=ChatHistoryListResponse)
    def get_chat_history(limit: int = Query(default=20, ge=1, le=100)) -> ChatHistoryListResponse:
        items = chat_history_store.list_history(limit=limit)
        return ChatHistoryListResponse(
            storage_path=str(chat_history_store.storage_path),
            items=[ChatHistoryEntry.model_validate(item) for item in items],
        )

    @router.delete("/api/chat/history", response_model=ChatHistoryClearResponse)
    def clear_chat_history() -> ChatHistoryClearResponse:
        chat_history_store.clear()
        return ChatHistoryClearResponse(ok=True)

    return router
