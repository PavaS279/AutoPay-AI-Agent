from backend.models.schemas import DecisioningResult, FraudResult, IntentResult, NegotiationResult, ProductOption


class DecisioningEngine:
    def decide(
        self,
        intent: IntentResult,
        selected_product: ProductOption,
        negotiated: NegotiationResult,
        fraud: FraudResult,
        requested_payment_mode: str,
        smart_retry_enabled: bool,
    ) -> DecisioningResult:
        reasons: list[str] = []
        confidence = 0.62
        recommended_mode = requested_payment_mode
        strategy = "balanced_checkout"

        if fraud.risk_level == "high":
            recommended_mode = "manual_link"
            strategy = "risk_guarded_checkout"
            confidence = 0.9
            reasons.append("High fraud risk requires manual control.")
        elif fraud.risk_level == "medium":
            if requested_payment_mode == "auto":
                recommended_mode = "confirm_then_pay"
            strategy = "human_confirm_checkout"
            confidence = 0.78
            reasons.append("Medium risk favors user confirmation before payment.")
        else:
            confidence = 0.86
            reasons.append("Low fraud score supports autonomous flow.")

        if negotiated.final_price_inr > intent.budget_inr:
            reasons.append("Negotiated price exceeds budget; keep stronger user oversight.")
            if recommended_mode == "auto":
                recommended_mode = "confirm_then_pay"
                confidence = max(confidence, 0.8)

        if selected_product.source_type == "catalog":
            reasons.append("Selected product came from fallback catalog.")
        else:
            reasons.append(f"Selected product sourced live from {selected_product.platform}.")

        return DecisioningResult(
            strategy=strategy,
            confidence=min(max(confidence, 0), 1),
            recommended_payment_mode=recommended_mode,
            retry_enabled=smart_retry_enabled,
            reasons=reasons,
        )
