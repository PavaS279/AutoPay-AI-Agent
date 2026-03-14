import re

from backend.models.schemas import IntentResult
from backend.services.bedrock_client import BedrockClient


INTENT_PROMPT = """
You are an intent parser for an autonomous commerce assistant.
Return valid JSON only with keys:
- action: string
- product_query: string
- budget_inr: integer
- quantity: integer
- constraints: array of strings

Rules:
- Keep product_query concise (3-8 words).
- budget_inr must be a positive integer in INR.
- quantity defaults to 1.
- constraints should include explicit conditions from user (brand, flavor, budget, seller preference).
""".strip()


class IntentAgent:
    def __init__(self, bedrock_client: BedrockClient):
        self.bedrock_client = bedrock_client

    def parse_intent(self, message: str) -> IntentResult:
        message = self._preprocess_message(message)
        if self.bedrock_client.is_available():
            try:
                llm_response = self.bedrock_client.invoke_json(INTENT_PROMPT, message, max_tokens=400)
                return self._normalize_intent(llm_response)
            except Exception:
                # Deterministic fallback keeps demo flow reliable.
                pass
        return self._fallback_parse(message)

    def _normalize_intent(self, payload: dict) -> IntentResult:
        action = str(payload.get("action") or "buy").strip().lower()
        product_query = str(payload.get("product_query") or "").strip()
        budget_inr = int(payload.get("budget_inr") or 1500)
        quantity = int(payload.get("quantity") or 1)
        constraints = payload.get("constraints") or []

        if not product_query:
            product_query = "protein powder"
        if budget_inr <= 0:
            budget_inr = 1500
        if quantity <= 0:
            quantity = 1

        return IntentResult(
            action=action,
            product_query=product_query,
            budget_inr=budget_inr,
            quantity=quantity,
            constraints=[str(item) for item in constraints],
        )

    def _fallback_parse(self, message: str) -> IntentResult:
        msg = message.strip()
        lowered = msg.lower()

        action = "buy"
        if any(word in lowered for word in ("subscribe", "recurring", "monthly")):
            action = "subscribe"
        elif any(word in lowered for word in ("order", "purchase", "get")):
            action = "buy"

        budget = self._extract_budget(lowered)
        quantity = self._extract_quantity(lowered)
        product_query = self._extract_product_query(msg)
        constraints = [f"budget <= {budget} INR"]

        return IntentResult(
            action=action,
            product_query=product_query,
            budget_inr=budget,
            quantity=quantity,
            constraints=constraints,
        )

    @staticmethod
    def _extract_budget(text: str) -> int:
        explicit_budget = re.search(
            r"(?:under|below|within|upto|up to|less than|max(?:imum)?|budget(?: of)?)\s*(?:inr|rs\.?)?\s*(\d{2,6})",
            text,
            re.IGNORECASE,
        )
        if explicit_budget:
            return int(explicit_budget.group(1))

        any_currency_amount = re.search(r"(?:inr|rs\.?)\s*(\d{2,6})", text, re.IGNORECASE)
        if any_currency_amount:
            return int(any_currency_amount.group(1))

        plain_amount = re.search(r"\b(\d{2,6})\b", text)
        if plain_amount:
            value = int(plain_amount.group(1))
            if 99 <= value <= 500000:
                return value

        return 1500

    @staticmethod
    def _extract_quantity(text: str) -> int:
        quantity_match = re.search(r"\b(\d{1,2})\s*(?:pack|packs|unit|units|kg|jar|box|bottle)\b", text)
        if quantity_match:
            return max(1, int(quantity_match.group(1)))
        return 1

    @staticmethod
    def _extract_product_query(message: str) -> str:
        cleaned = re.sub(
            r"(?:buy|order|get|find)\s+(?:me\s+)?(?:the\s+)?(?:best\s+)?",
            "",
            message,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(
            r"(?:under|below|within|upto|up to|less than|max(?:imum)?|budget(?: of)?)\s*(?:inr|rs\.?)?\s*\d{2,6}",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"[^\w\s]", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned[:80] if cleaned else "protein powder"

    @staticmethod
    def _preprocess_message(message: str) -> str:
        text = message.strip()
        replacements = {
            "moblie": "mobile",
            "smatphone": "smartphone",
            "protean": "protein",
        }
        for wrong, right in replacements.items():
            text = re.sub(rf"\b{re.escape(wrong)}\b", right, text, flags=re.IGNORECASE)
        return text
