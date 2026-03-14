import uuid

from backend.agents.commerce_agent import CommerceAgent
from backend.agents.fraud_agent import FraudAgent
from backend.agents.intent_agent import IntentAgent
from backend.agents.negotiation_agent import NegotiationAgent
from backend.config import Config
from backend.models.schemas import (
    DecisioningResult,
    PaymentResult,
    PurchaseRequest,
    PurchaseResponse,
    StepUpdate,
)
from backend.services.pinelabs_client import PineLabsClient
from backend.services.decisioning_engine import DecisioningEngine
from backend.services.smart_retry_engine import SmartRetryEngine


class AutoPayPipeline:
    def __init__(
        self,
        intent_agent: IntentAgent,
        commerce_agent: CommerceAgent,
        negotiation_agent: NegotiationAgent,
        fraud_agent: FraudAgent,
        pinelabs_client: PineLabsClient,
        decisioning_engine: DecisioningEngine,
        smart_retry_engine: SmartRetryEngine,
    ):
        self.intent_agent = intent_agent
        self.commerce_agent = commerce_agent
        self.negotiation_agent = negotiation_agent
        self.fraud_agent = fraud_agent
        self.pinelabs_client = pinelabs_client
        self.decisioning_engine = decisioning_engine
        self.smart_retry_engine = smart_retry_engine

    def execute(self, request: PurchaseRequest) -> PurchaseResponse:
        trace: list[StepUpdate] = []
        confirmation_payload: dict = {}
        retry_attempts: list[dict] = []
        trace.append(
            StepUpdate(
                stage="intent",
                status="running",
                message="Parsing user intent into a structured purchase task.",
            )
        )
        intent = self.intent_agent.parse_intent(request.message)
        trace.append(
            StepUpdate(
                stage="intent",
                status="completed",
                message=f"Intent parsed: {intent.product_query} under INR {intent.budget_inr}.",
                data=intent.model_dump(),
            )
        )

        trace.append(
            StepUpdate(
                stage="commerce",
                status="running",
                message="Searching and comparing marketplace products.",
            )
        )
        products = self.commerce_agent.search_products(intent, limit=3)
        if not products:
            raise ValueError("Commerce agent could not find any products for this intent.")
        trace.append(
            StepUpdate(
                stage="commerce",
                status="completed",
                message=(
                    f"Found {len(products)} matching products "
                    f"({self._source_mix(products)})."
                ),
                data={"products": [p.model_dump() for p in products]},
            )
        )
        selected = products[0]
        trace.append(
            StepUpdate(
                stage="selection",
                status="completed",
                message=f"Selected best-fit product: {selected.title}.",
                data=selected.model_dump(),
            )
        )

        trace.append(
            StepUpdate(
                stage="negotiation",
                status="running",
                message="Applying offers and negotiating final price.",
            )
        )
        negotiated = self.negotiation_agent.negotiate(intent, selected)
        trace.append(
            StepUpdate(
                stage="negotiation",
                status="completed",
                message=f"Negotiated final price to INR {negotiated.final_price_inr:.2f}.",
                data=negotiated.model_dump(),
            )
        )

        trace.append(
            StepUpdate(
                stage="fraud",
                status="running",
                message="Running fraud risk checks on seller and price behavior.",
            )
        )
        fraud = self.fraud_agent.assess(selected, negotiated)
        trace.append(
            StepUpdate(
                stage="fraud",
                status="completed",
                message=f"Fraud risk assessed as {fraud.risk_level.upper()} ({fraud.risk_score}/100).",
                data=fraud.model_dump(),
            )
        )

        decisioning: DecisioningResult = self.decisioning_engine.decide(
            intent=intent,
            selected_product=selected,
            negotiated=negotiated,
            fraud=fraud,
            requested_payment_mode=request.payment_mode,
            smart_retry_enabled=request.enable_smart_retry,
        )
        effective_payment_mode = request.payment_mode
        if request.payment_mode == "auto" and decisioning.recommended_payment_mode != "auto":
            effective_payment_mode = decisioning.recommended_payment_mode
        trace.append(
            StepUpdate(
                stage="decisioning",
                status="completed",
                message=(
                    f"Decision strategy: {decisioning.strategy}. "
                    f"Recommended mode: {decisioning.recommended_payment_mode} "
                    f"(effective mode: {effective_payment_mode})."
                ),
                data=decisioning.model_dump(),
            )
        )

        payment: PaymentResult
        if fraud.risk_level == "high" and not request.allow_high_risk:
            payment = PaymentResult(
                status="blocked",
                provider="pine_labs",
                amount_inr=negotiated.final_price_inr,
                message="Payment blocked due to high fraud risk.",
                raw_response={},
            )
            trace.append(
                StepUpdate(
                    stage="payment",
                    status="blocked",
                    message="Payment stopped because risk policy rejected the order.",
                    data=payment.model_dump(),
                )
            )
        else:
            trace.append(
                StepUpdate(
                    stage="payment",
                    status="running",
                    message=self._payment_mode_start_message(effective_payment_mode),
                )
            )
            merchant_ref = f"AUTOPAY-{uuid.uuid4().hex[:10].upper()}"
            payment_payload = self._payment_by_mode(
                payment_mode=effective_payment_mode,
                amount_inr=negotiated.final_price_inr,
                merchant_ref=merchant_ref,
                product_name=selected.title,
                upi_id=request.upi_id or Config.DEMO_UPI_ID,
            )
            if effective_payment_mode == "confirm_then_pay":
                confirmation_payload = {
                    "amount_inr": negotiated.final_price_inr,
                    "product_name": selected.title,
                    "upi_id": request.upi_id or Config.DEMO_UPI_ID,
                }

            if (
                request.enable_smart_retry
                and effective_payment_mode in {"auto", "manual_link"}
                and (payment_payload.get("status") or "").lower() in {"failed", "error", "blocked", "pending"}
            ):
                recovered_payload, retry_attempts = self.smart_retry_engine.recover_payment(
                    initial_payload=payment_payload,
                    amount_inr=negotiated.final_price_inr,
                    merchant_ref=merchant_ref,
                    product_name=selected.title,
                    upi_id=request.upi_id or Config.DEMO_UPI_ID,
                    pinelabs_client=self.pinelabs_client,
                )
                payment_payload = recovered_payload
                for attempt in retry_attempts:
                    trace.append(
                        StepUpdate(
                            stage="payment_retry",
                            status="completed",
                            message=attempt.get("message", "Retry attempt executed."),
                            data=attempt,
                        )
                    )

            payment = PaymentResult(
                status=payment_payload.get("status", "success"),
                provider=payment_payload.get("provider", "pine_labs"),
                order_id=payment_payload.get("order_id"),
                amount_inr=float(payment_payload.get("amount_inr", negotiated.final_price_inr)),
                payment_url=payment_payload.get("payment_url"),
                message="Payment initiated successfully.",
                raw_response=payment_payload.get("raw_response", {}),
            )
            payment_stage_status = self._payment_stage_status(payment.status)
            trace.append(
                StepUpdate(
                    stage="payment",
                    status=payment_stage_status,
                    message=self._payment_stage_message(payment),
                    data=payment.model_dump(),
                )
            )

        return PurchaseResponse(
            payment_mode=effective_payment_mode,
            intent=intent,
            shortlisted_products=products,
            selected_product=selected,
            negotiated_offer=negotiated,
            fraud_assessment=fraud,
            decisioning=decisioning,
            payment=payment,
            retry_attempts=retry_attempts,
            confirmation_payload=confirmation_payload,
            trace=trace,
        )

    def confirm_payment(self, amount_inr: float, product_name: str, upi_id: str) -> PaymentResult:
        merchant_ref = f"AUTOPAY-{uuid.uuid4().hex[:10].upper()}"
        payload = self.pinelabs_client.initiate_payment(
            amount_inr=amount_inr,
            merchant_ref=merchant_ref,
            product_name=product_name,
            upi_id=upi_id or Config.DEMO_UPI_ID,
        )
        return PaymentResult(
            status=payload.get("status", "pending"),
            provider=payload.get("provider", "pine_labs"),
            order_id=payload.get("order_id"),
            amount_inr=float(payload.get("amount_inr", amount_inr)),
            payment_url=payload.get("payment_url"),
            message="Payment confirmation executed.",
            raw_response=payload.get("raw_response", {}),
        )

    def fetch_payment_status(self, order_id: str) -> PaymentResult:
        payload = self.pinelabs_client.map_order_status(order_id=order_id)
        return PaymentResult(
            status=payload.get("status", "pending"),
            provider=payload.get("provider", "pine_labs"),
            order_id=payload.get("order_id"),
            amount_inr=float(payload.get("amount_inr", 0)),
            payment_url=payload.get("payment_url"),
            message="Fetched latest payment status.",
            raw_response=payload.get("raw_response", {}),
        )

    def _payment_by_mode(
        self,
        payment_mode: str,
        amount_inr: float,
        merchant_ref: str,
        product_name: str,
        upi_id: str,
    ) -> dict:
        if payment_mode == "confirm_then_pay":
            return {
                "status": "requires_confirmation",
                "provider": "pine_labs",
                "order_id": None,
                "amount_inr": amount_inr,
                "payment_url": None,
                "raw_response": {"mode": "confirm_then_pay"},
            }
        if payment_mode == "manual_link":
            return self.pinelabs_client.create_order_only(
                amount_inr=amount_inr,
                merchant_ref=merchant_ref,
                product_name=product_name,
            )
        return self.pinelabs_client.initiate_payment(
            amount_inr=amount_inr,
            merchant_ref=merchant_ref,
            product_name=product_name,
            upi_id=upi_id,
        )

    @staticmethod
    def _source_mix(products) -> str:
        counts: dict[str, int] = {}
        for product in products:
            source_type = getattr(product, "source_type", "catalog")
            counts[source_type] = counts.get(source_type, 0) + 1
        return ", ".join(f"{count} {kind}" for kind, count in counts.items())

    @staticmethod
    def _payment_stage_status(payment_status: str) -> str:
        normalized = (payment_status or "").lower()
        if normalized in {"requires_confirmation"}:
            return "pending"
        if normalized in {"pending", "initiated"}:
            return "pending"
        if normalized in {"blocked", "failed", "error"}:
            return "blocked"
        return "completed"

    @staticmethod
    def _payment_stage_message(payment: PaymentResult) -> str:
        normalized = (payment.status or "").lower()
        order_id = payment.order_id or "N/A"
        if normalized == "requires_confirmation":
            return "Awaiting user confirmation before triggering payment."
        if normalized == "pending":
            return f"Payment initiated and waiting for completion. Order ID {order_id}."
        if normalized in {"blocked", "failed", "error"}:
            return f"Payment could not be completed. Order ID {order_id}."
        return f"Payment completed successfully with order ID {order_id}."

    @staticmethod
    def _payment_mode_start_message(mode: str) -> str:
        if mode == "confirm_then_pay":
            return "Preparing payment details and awaiting user confirmation."
        if mode == "manual_link":
            return "Creating manual payment order link."
        return "Triggering Pine Labs payment initiation."
