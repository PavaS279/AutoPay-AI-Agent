from backend.models.schemas import IntentResult, NegotiationResult, ProductOption
from backend.services.bedrock_client import BedrockClient


class NegotiationAgent:
    def __init__(self, bedrock_client: BedrockClient):
        self.bedrock_client = bedrock_client

    def negotiate(self, intent: IntentResult, product: ProductOption) -> NegotiationResult:
        discount_percent = self._determine_discount(intent, product)
        discount_amount = round(product.price_inr * (discount_percent / 100), 2)
        final_price = round(product.price_inr - discount_amount, 2)
        coupon_code = self._coupon_for(product)

        reasoning = self._build_reasoning(intent, product, discount_percent, final_price, coupon_code)
        return NegotiationResult(
            base_price_inr=product.price_inr,
            discount_percent=discount_percent,
            discount_amount_inr=discount_amount,
            final_price_inr=final_price,
            coupon_code=coupon_code,
            reasoning=reasoning,
        )

    def _determine_discount(self, intent: IntentResult, product: ProductOption) -> int:
        discount = 5
        if product.seller_rating >= 4.6:
            discount += 2
        if product.reviews_count >= 2000:
            discount += 2
        if product.seller_age_days >= 365:
            discount += 1
        if product.price_inr > intent.budget_inr:
            discount += 2

        budget_gap = product.price_inr - intent.budget_inr
        if budget_gap > 300:
            discount += 2

        return max(5, min(discount, 15))

    @staticmethod
    def _coupon_for(product: ProductOption) -> str:
        category = product.category.lower()
        if "protein" in category:
            return "FIT10"
        if "shoe" in category:
            return "RUN5"
        if "headphone" in category:
            return "SOUND7"
        return "SAVE5"

    def _build_reasoning(
        self,
        intent: IntentResult,
        product: ProductOption,
        discount_percent: int,
        final_price: float,
        coupon_code: str,
    ) -> str:
        if self.bedrock_client.is_available():
            prompt = (
                "Return one concise sentence (under 35 words) explaining discount strategy "
                "for this ecommerce product."
            )
            user_message = (
                f"Product: {product.title}\n"
                f"Base price: {product.price_inr}\n"
                f"Budget: {intent.budget_inr}\n"
                f"Discount: {discount_percent}%\n"
                f"Coupon: {coupon_code}\n"
                f"Final price: {final_price}"
            )
            try:
                raw_reasoning = self.bedrock_client.invoke(prompt, user_message, max_tokens=90).strip()
                return self._normalize_reasoning(
                    raw_reasoning,
                    discount_percent=discount_percent,
                    coupon_code=coupon_code,
                    final_price=final_price,
                )
            except Exception:
                pass

        fallback = (
            f"Applied {discount_percent}% using {coupon_code} based on seller trust, demand signals, "
            f"and budget fit; revised payable amount is INR {final_price:.2f}."
        )
        return self._normalize_reasoning(
            fallback,
            discount_percent=discount_percent,
            coupon_code=coupon_code,
            final_price=final_price,
        )

    @staticmethod
    def _normalize_reasoning(
        text: str,
        discount_percent: int,
        coupon_code: str,
        final_price: float,
    ) -> str:
        cleaned = " ".join((text or "").split())
        if "$" in cleaned:
            cleaned = cleaned.replace("$", "INR ")
        if "usd" in cleaned.lower():
            cleaned = cleaned.replace("USD", "INR").replace("usd", "INR")

        # Guardrail against model hallucinations like INR 16.25 instead of INR 1625.
        numeric_values = []
        for token in cleaned.replace(",", " ").split():
            token = token.strip("()[]{}.,:")
            try:
                numeric_values.append(float(token))
            except ValueError:
                continue
        suspicious_small_amount = any(0 < value < 100 for value in numeric_values)

        if suspicious_small_amount:
            return (
                f"Applied {discount_percent}% using {coupon_code} after evaluating seller trust "
                f"and budget fit; final payable amount is INR {final_price:.2f}."
            )
        return cleaned
