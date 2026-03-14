from typing import Any
from typing import Literal

from pydantic import BaseModel, Field


class IntentRequest(BaseModel):
    message: str = Field(..., min_length=3, description="Natural language purchase intent.")


class IntentResult(BaseModel):
    action: str
    product_query: str
    budget_inr: int = Field(..., gt=0)
    quantity: int = Field(default=1, gt=0)
    constraints: list[str] = Field(default_factory=list)


class ProductOption(BaseModel):
    id: str
    title: str
    category: str
    platform: str = "demo"
    source_type: str = "catalog"
    price_inr: float = Field(..., gt=0)
    seller: str
    seller_rating: float = Field(..., ge=0, le=5)
    reviews_count: int = Field(..., ge=0)
    seller_age_days: int = Field(..., ge=0)
    url: str
    relevance_score: float = Field(default=0.0, ge=0)


class NegotiationResult(BaseModel):
    base_price_inr: float
    discount_percent: int = Field(..., ge=0, le=100)
    discount_amount_inr: float
    final_price_inr: float
    coupon_code: str
    reasoning: str


class FraudResult(BaseModel):
    risk_level: str
    risk_score: int = Field(..., ge=0, le=100)
    reasons: list[str] = Field(default_factory=list)


class PaymentResult(BaseModel):
    status: str
    provider: str
    order_id: str | None = None
    amount_inr: float
    payment_url: str | None = None
    message: str
    raw_response: dict[str, Any] = Field(default_factory=dict)


class StepUpdate(BaseModel):
    stage: str
    status: str
    message: str
    data: dict[str, Any] | None = None


class PurchaseRequest(BaseModel):
    message: str = Field(..., min_length=3)
    payment_mode: Literal["auto", "confirm_then_pay", "manual_link"] = "auto"
    customer_email: str = "agent@autopay.ai"
    upi_id: str = "demo@upi"
    allow_high_risk: bool = False
    enable_smart_retry: bool = True


class DecisioningResult(BaseModel):
    strategy: str
    confidence: float = Field(..., ge=0, le=1)
    recommended_payment_mode: Literal["auto", "confirm_then_pay", "manual_link"]
    retry_enabled: bool
    reasons: list[str] = Field(default_factory=list)


class PurchaseResponse(BaseModel):
    payment_mode: Literal["auto", "confirm_then_pay", "manual_link"] = "auto"
    intent: IntentResult
    shortlisted_products: list[ProductOption]
    selected_product: ProductOption
    negotiated_offer: NegotiationResult
    fraud_assessment: FraudResult
    decisioning: DecisioningResult
    payment: PaymentResult
    retry_attempts: list[dict[str, Any]] = Field(default_factory=list)
    confirmation_payload: dict[str, Any] = Field(default_factory=dict)
    trace: list[StepUpdate]


class PaymentConfirmRequest(BaseModel):
    amount_inr: float = Field(..., gt=0)
    product_name: str = Field(..., min_length=2)
    upi_id: str = "demo@upi"


class PaymentStatusRequest(BaseModel):
    order_id: str = Field(..., min_length=4)


class VoicePurchaseRequest(BaseModel):
    transcript: str = Field(..., min_length=3)
    payment_mode: Literal["auto", "confirm_then_pay", "manual_link"] = "auto"
    upi_id: str = "demo@upi"
    require_confirmation_phrase: bool = False
    confirmation_phrase: str = "confirm payment"
    enable_smart_retry: bool = True


class VoicePurchaseResponse(BaseModel):
    voice_verified: bool
    normalized_message: str
    purchase: PurchaseResponse


class SourceConnectionSource(BaseModel):
    source: str
    enabled: bool
    supported: bool
    status: str


class SourceConnectionsResponse(BaseModel):
    dynamic_search_enabled: bool
    serpapi_key_configured: bool
    serpapi_key_masked: str = ""
    sources: list[SourceConnectionSource]


class SourceConnectionsUpdateRequest(BaseModel):
    serpapi_api_key: str = ""
    dynamic_search_enabled: bool = True
    sources: list[str] = Field(default_factory=lambda: ["amazon", "flipkart", "meesho"])


class SourceConnectionsTestRequest(BaseModel):
    query: str = "mobile phone under 15000"
    budget_inr: int = 15000


class SourceConnectionsTestResponse(BaseModel):
    ok: bool
    message: str
    results_found: int = 0
    by_source: dict[str, int] = Field(default_factory=dict)


class ChatHistoryEntry(BaseModel):
    id: str
    created_at: str
    message: str
    payment_mode: Literal["auto", "confirm_then_pay", "manual_link"] = "auto"
    payment_status: str = "unknown"
    selected_product_title: str = ""
    source: str = "catalog"
    platform: str = "demo"
    final_price_inr: float | None = None
    order_id: str | None = None
    purchase_response: dict[str, Any] = Field(default_factory=dict)


class ChatHistoryListResponse(BaseModel):
    storage_path: str
    items: list[ChatHistoryEntry] = Field(default_factory=list)


class ChatHistoryClearResponse(BaseModel):
    ok: bool = True
