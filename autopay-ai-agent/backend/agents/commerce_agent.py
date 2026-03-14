import re
import logging

from backend.config import Config
from backend.models.schemas import IntentResult, ProductOption
from backend.services.marketplace_client import MarketplaceClient
from backend.utils.product_catalog import load_demo_catalog

logger = logging.getLogger(__name__)


class CommerceAgent:
    def __init__(self, marketplace_client: MarketplaceClient | None = None):
        self.catalog = load_demo_catalog()
        self.marketplace_client = marketplace_client

    def search_products(self, intent: IntentResult, limit: int = 3) -> list[ProductOption]:
        candidates = list(self.catalog)
        if Config.ENABLE_DYNAMIC_SEARCH and self.marketplace_client:
            try:
                live_results = self.marketplace_client.search_products(
                    query=intent.product_query,
                    budget_inr=intent.budget_inr,
                    per_source_limit=3,
                )
                if live_results:
                    candidates.extend(live_results)
            except Exception as exc:
                logger.warning("Dynamic marketplace search failed. Using catalog fallback only. Error: %s", exc)

        query_tokens = self._tokenize(intent.product_query)
        strict_scored: list[tuple[float, dict]] = []
        relaxed_scored: list[tuple[float, dict]] = []

        for item in candidates:
            text_blob = f"{item['title']} {item['category']}".lower()
            keyword_hits = sum(1 for token in query_tokens if token in text_blob)
            similarity = keyword_hits / max(1, len(query_tokens))

            budget_delta = abs(item["price_inr"] - intent.budget_inr)
            budget_score = max(0.0, 1.0 - (budget_delta / max(intent.budget_inr, 1)))

            trust_score = (item["seller_rating"] / 5.0) * 0.6 + min(item["reviews_count"] / 5000, 1.0) * 0.4

            total_score = similarity * 0.6 + budget_score * 0.15 + trust_score * 0.25
            if keyword_hits > 0:
                strict_scored.append((total_score, item))
            if keyword_hits > 0 or item["price_inr"] <= intent.budget_inr:
                relaxed_scored.append((total_score, item))

        scored = strict_scored if strict_scored else relaxed_scored
        if not scored:
            # If query is unusual, still return budget-friendly trusted options.
            for item in self.catalog:
                trust_score = (item["seller_rating"] / 5.0) * 0.7 + min(item["reviews_count"] / 5000, 1.0) * 0.3
                budget_delta = abs(item["price_inr"] - intent.budget_inr)
                budget_score = max(0.0, 1.0 - (budget_delta / max(intent.budget_inr, 1)))
                scored.append((budget_score * 0.5 + trust_score * 0.5, item))

        scored.sort(key=lambda entry: (entry[0], -entry[1]["seller_rating"]), reverse=True)
        options = []
        for relevance_score, item in scored[:limit]:
            options.append(
                ProductOption(
                    id=item["id"],
                    title=item["title"],
                    category=item["category"],
                    platform=item.get("platform", "demo"),
                    source_type=item.get("source_type", "catalog"),
                    price_inr=float(item["price_inr"]),
                    seller=item["seller"],
                    seller_rating=float(item["seller_rating"]),
                    reviews_count=int(item["reviews_count"]),
                    seller_age_days=int(item["seller_age_days"]),
                    url=item["url"],
                    relevance_score=round(relevance_score, 4),
                )
            )
        return options

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        raw = [token for token in re.findall(r"[a-zA-Z0-9]+", text.lower()) if len(token) >= 3]
        normalized: list[str] = []
        synonym_map = {
            "moblie": ["mobile", "phone", "smartphone"],
            "mobile": ["mobile", "phone", "smartphone"],
            "phone": ["phone", "mobile", "smartphone"],
            "smartphone": ["smartphone", "mobile", "phone"],
            "protein": ["protein", "whey"],
        }
        stopwords = {"best", "under", "below", "within", "buy", "order", "get"}

        for token in raw:
            if token in stopwords or token.isdigit():
                continue
            expanded = synonym_map.get(token, [token])
            for item in expanded:
                if item not in normalized:
                    normalized.append(item)
        return normalized
