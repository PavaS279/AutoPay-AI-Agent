from backend.models.schemas import FraudResult, NegotiationResult, ProductOption
from backend.services.bedrock_client import BedrockClient


class FraudAgent:
    def __init__(self, bedrock_client: BedrockClient):
        self.bedrock_client = bedrock_client

    def assess(self, product: ProductOption, negotiation: NegotiationResult) -> FraudResult:
        score = 0
        reasons: list[str] = []

        if product.seller_age_days < 60:
            score += 35
            reasons.append("Seller account is very new.")
        elif product.seller_age_days < 180:
            score += 20
            reasons.append("Seller tenure is limited.")

        if product.seller_rating < 4.0:
            score += 20
            reasons.append("Seller rating is below preferred threshold.")
        elif product.seller_rating < 4.3:
            score += 12
            reasons.append("Seller rating is moderate.")

        if product.reviews_count < 100:
            score += 18
            reasons.append("Low review volume reduces confidence.")
        elif product.reviews_count < 500:
            score += 8
            reasons.append("Review count is lower than marketplace average.")

        if negotiation.discount_percent >= 13:
            score += 20
            reasons.append("High discount depth detected.")
        elif negotiation.discount_percent >= 10:
            score += 10
            reasons.append("Discount depth is above normal baseline.")

        if negotiation.final_price_inr < product.price_inr * 0.75:
            score += 12
            reasons.append("Final price deviates sharply from base list price.")

        risk_score = max(0, min(score, 100))
        risk_level = self._risk_level(risk_score)

        if self.bedrock_client.is_available():
            prompt = (
                "Summarize ecommerce fraud risk in one sentence (max 25 words), "
                "using risk level and reasons."
            )
            user_message = (
                f"Risk level: {risk_level}\n"
                f"Risk score: {risk_score}\n"
                f"Reasons: {', '.join(reasons) if reasons else 'No clear risk flags'}"
            )
            try:
                model_reason = self.bedrock_client.invoke(prompt, user_message, max_tokens=80).strip()
                reasons = [model_reason]
            except Exception:
                pass

        if not reasons:
            reasons = ["No major anomaly detected in seller profile or pricing."]

        return FraudResult(risk_level=risk_level, risk_score=risk_score, reasons=reasons)

    @staticmethod
    def _risk_level(score: int) -> str:
        if score <= 35:
            return "low"
        if score <= 70:
            return "medium"
        return "high"
