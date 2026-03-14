import hashlib
import logging
import re
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

import requests
from bs4 import BeautifulSoup

from backend.config import Config

logger = logging.getLogger(__name__)


class MarketplaceClient:
    DOMAIN_BY_SOURCE = {
        "amazon": "amazon.in",
        "flipkart": "flipkart.com",
        "meesho": "meesho.com",
        "myntra": "myntra.com",
        "ajio": "ajio.com",
        "snapdeal": "snapdeal.com",
        "jiomart": "jiomart.com",
    }

    def __init__(self):
        self.enabled = Config.ENABLE_DYNAMIC_SEARCH
        self.sources = [src for src in Config.marketplace_sources() if src in self.DOMAIN_BY_SOURCE]
        self.serpapi_api_key = Config.SERPAPI_API_KEY.strip()
        self.timeout = Config.HTTP_TIMEOUT_SECONDS
        self.fetch_page_price = Config.LIVE_PRICE_PAGE_FETCH
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                )
            }
        )

    def configure(
        self,
        enabled: bool | None = None,
        sources: list[str] | None = None,
        serpapi_api_key: str | None = None,
    ) -> None:
        if enabled is not None:
            self.enabled = enabled
        if sources is not None:
            self.sources = [src for src in sources if src in self.DOMAIN_BY_SOURCE]
        if serpapi_api_key is not None:
            self.serpapi_api_key = serpapi_api_key.strip()

    def connection_status(self) -> dict:
        source_status = []
        for source in self.DOMAIN_BY_SOURCE:
            source_status.append(
                {
                    "source": source,
                    "enabled": source in self.sources,
                    "supported": True,
                    "status": "ready" if source in self.sources and self.serpapi_api_key else "needs_api_key",
                }
            )
        return {
            "dynamic_search_enabled": self.enabled,
            "serpapi_key_configured": bool(self.serpapi_api_key),
            "sources": source_status,
        }

    def test_connection(self, query: str = "mobile phone under 15000", budget_inr: int = 15000) -> dict:
        if not self.enabled:
            return {"ok": False, "message": "Dynamic search is disabled.", "by_source": {}}

        if not self.serpapi_api_key:
            return {"ok": False, "message": "SERPAPI_API_KEY is missing.", "by_source": {}}

        try:
            results = self.search_products(query=query, budget_inr=budget_inr, per_source_limit=2)
        except Exception as exc:
            return {"ok": False, "message": f"Dynamic search failed: {exc}", "by_source": {}}

        by_source: dict[str, int] = {src: 0 for src in self.DOMAIN_BY_SOURCE}
        for item in results:
            platform = item.get("platform", "")
            if platform in by_source:
                by_source[platform] += 1

        return {
            "ok": True,
            "message": "Connection test completed.",
            "results_found": len(results),
            "by_source": by_source,
        }

    def search_products(self, query: str, budget_inr: int, per_source_limit: int = 3) -> list[dict]:
        if not self.enabled or not self.sources:
            return []

        collected: list[dict] = []
        for source in self.sources:
            raw_results = self._search_source(source, query, per_source_limit * 2)
            normalized = self._normalize_results(
                source=source,
                query=query,
                budget_inr=budget_inr,
                raw_results=raw_results,
                limit=per_source_limit,
            )
            collected.extend(normalized)

        dedup: dict[str, dict] = {}
        for item in collected:
            key = item["url"] or item["title"].lower()
            if key not in dedup:
                dedup[key] = item

        return list(dedup.values())

    def _search_source(self, source: str, query: str, limit: int) -> list[dict]:
        if self.serpapi_api_key:
            try:
                shopping_results = self._search_with_serpapi_shopping(query, limit * len(self.sources))
                filtered = [row for row in shopping_results if row.get("platform") == source]
                if filtered:
                    return filtered[:limit]
                return self._search_with_serpapi(source, query, limit)
            except Exception as exc:
                logger.warning("SerpAPI failed for %s, fallback to DuckDuckGo. Error: %s", source, exc)
        return self._search_with_duckduckgo(source, query, limit)

    def _search_with_serpapi_shopping(self, query: str, limit: int) -> list[dict]:
        params = {
            "engine": "google_shopping",
            "q": query,
            "gl": "in",
            "hl": "en",
            "num": min(max(limit, 20), 60),
            "api_key": self.serpapi_api_key,
        }
        response = self.session.get(
            "https://serpapi.com/search.json",
            params=params,
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()

        out: list[dict] = []
        for item in payload.get("shopping_results", []):
            source_name = str(item.get("source", "")).lower()
            platform = None
            if "amazon" in source_name:
                platform = "amazon"
            elif "flipkart" in source_name:
                platform = "flipkart"
            elif "meesho" in source_name:
                platform = "meesho"
            elif "myntra" in source_name:
                platform = "myntra"
            elif "ajio" in source_name:
                platform = "ajio"
            elif "snapdeal" in source_name:
                platform = "snapdeal"
            elif "jiomart" in source_name:
                platform = "jiomart"
            if platform not in self.sources:
                continue

            raw_price = item.get("extracted_price") or item.get("price")
            price = None
            if isinstance(raw_price, (int, float)):
                price = int(raw_price)
            elif isinstance(raw_price, str):
                price = self._extract_price(raw_price)

            out.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": item.get("source", ""),
                    "platform": platform,
                    "source_type": "live",
                    "price_override": price,
                }
            )

        return out

    def _search_with_serpapi(self, source: str, query: str, limit: int) -> list[dict]:
        domain = self.DOMAIN_BY_SOURCE[source]
        params = {
            "engine": "google",
            "q": f"site:{domain} {query}",
            "gl": "in",
            "hl": "en",
            "num": min(max(limit, 5), 20),
            "api_key": self.serpapi_api_key,
        }
        response = self.session.get(
            "https://serpapi.com/search.json",
            params=params,
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()

        out: list[dict] = []
        for item in payload.get("organic_results", []):
            out.append(
                {
                    "title": item.get("title", ""),
                    "url": item.get("link", ""),
                    "snippet": item.get("snippet", ""),
                }
            )
        return out

    def _search_with_duckduckgo(self, source: str, query: str, limit: int) -> list[dict]:
        domain = self.DOMAIN_BY_SOURCE[source]
        search_query = f"site:{domain} {query} price INR"
        url = f"https://html.duckduckgo.com/html/?q={quote_plus(search_query)}"
        response = self.session.get(url, timeout=self.timeout)
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")
        rows = soup.select("div.result")
        out: list[dict] = []

        for row in rows[:limit]:
            title_tag = row.select_one("a.result__a")
            snippet_tag = row.select_one(".result__snippet")
            if not title_tag:
                continue
            out.append(
                {
                    "title": title_tag.get_text(" ", strip=True),
                    "url": title_tag.get("href", ""),
                    "snippet": snippet_tag.get_text(" ", strip=True) if snippet_tag else "",
                }
            )
        return out

    def _normalize_results(
        self,
        source: str,
        query: str,
        budget_inr: int,
        raw_results: list[dict],
        limit: int,
    ) -> list[dict]:
        normalized: list[dict] = []
        for raw in raw_results:
            title = (raw.get("title") or "").strip()
            url = self._normalize_result_url((raw.get("url") or "").strip())
            snippet = (raw.get("snippet") or "").strip()

            if not title or not url:
                continue

            if source not in url.lower():
                # Keep only intended platform links.
                domain = self.DOMAIN_BY_SOURCE.get(source, "")
                if domain and domain not in url.lower():
                    continue

            if not self._is_product_like(source, url, title):
                continue

            explicit_price = raw.get("price_override")
            price = int(explicit_price) if isinstance(explicit_price, (int, float)) else None
            if price is None:
                price = self._extract_price(f"{title} {snippet}")
            if price is None and self.fetch_page_price:
                price = self._extract_price_from_page(url)
            if price is None:
                continue

            token = hashlib.md5(f"{source}:{title}:{url}".encode("utf-8")).hexdigest()
            normalized.append(
                {
                    "id": f"{source[:2].upper()}-{token[:8].upper()}",
                    "title": title[:140],
                    "category": self._infer_category(query),
                    "platform": source,
                    "source_type": "live",
                    "price_inr": float(raw.get("price_override") or price),
                    "seller": self._seller_name(source),
                    "seller_rating": self._deterministic_rating(token),
                    "reviews_count": self._deterministic_reviews(token),
                    "seller_age_days": self._deterministic_age(token),
                    "url": url,
                }
            )

            if len(normalized) >= limit:
                break

        return normalized

    @staticmethod
    def _normalize_result_url(url: str) -> str:
        if not url:
            return url
        # DuckDuckGo often wraps target URL in "uddg" param.
        if "duckduckgo.com/l/?" in url and "uddg=" in url:
            try:
                parsed = urlparse(url)
                query = parse_qs(parsed.query)
                uddg = query.get("uddg", [None])[0]
                if uddg:
                    return unquote(uddg)
            except Exception:
                return url
        return url

    @staticmethod
    def _extract_price(text: str) -> int | None:
        patterns = [
            r"(?:INR|Rs\.?|MRP)\s*[:\-]?\s*([0-9][0-9,]{2,7})",
            r"(?:\u20b9)\s*([0-9][0-9,]{2,7})",
            r"([0-9][0-9,]{3,7})\s*(?:INR|Rs)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                value = int(match.group(1).replace(",", ""))
                if 99 <= value <= 500000:
                    return value
        return None

    def _extract_price_from_page(self, url: str) -> int | None:
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            html = response.text[:400000]
        except Exception:
            return None

        patterns = [
            r'"price"\s*:\s*"([0-9][0-9,.]{1,12})"',
            r'"current_price"\s*:\s*"([0-9][0-9,.]{1,12})"',
            r"(?:INR|Rs\.?)\s*([0-9][0-9,]{2,7})",
            r"(?:\u20b9)\s*([0-9][0-9,]{2,7})",
        ]
        for pattern in patterns:
            match = re.search(pattern, html, flags=re.IGNORECASE)
            if match:
                raw = match.group(1).replace(",", "")
                try:
                    value = int(float(raw))
                except ValueError:
                    continue
                if 99 <= value <= 500000:
                    return value
        return None

    @staticmethod
    def _infer_category(query: str) -> str:
        lowered = query.lower()
        if "mobile" in lowered or "phone" in lowered:
            return "mobile phone"
        if "protein" in lowered or "whey" in lowered:
            return "protein powder"
        if "shoe" in lowered:
            return "running shoes"
        if "headphone" in lowered or "earphone" in lowered:
            return "headphones"
        return "general"

    @staticmethod
    def _seller_name(source: str) -> str:
        return f"{source.title()} Marketplace"

    @staticmethod
    def _is_product_like(source: str, url: str, title: str) -> bool:
        lowered_url = url.lower()
        lowered_title = title.lower()

        if source == "amazon":
            return "/dp/" in lowered_url or "/gp/product/" in lowered_url
        if source == "flipkart":
            return "/p/" in lowered_url and "search" not in lowered_url
        if source == "meesho":
            return "/p/" in lowered_url or "/product/" in lowered_url
        if source == "myntra":
            return "/buy/" in lowered_url or "/shop/" in lowered_url
        if source == "ajio":
            return "/p/" in lowered_url
        if source == "snapdeal":
            return "/product/" in lowered_url
        if source == "jiomart":
            return "/p/" in lowered_url or "/product/" in lowered_url

        # Generic guard against category/listing pages.
        listing_signals = ["under", "best", "top", "collection", "category"]
        if any(signal in lowered_title for signal in listing_signals):
            return False
        return True

    @staticmethod
    def _deterministic_rating(seed: str) -> float:
        value = int(seed[:2], 16) % 12
        return round(3.8 + (value / 10.0), 1)

    @staticmethod
    def _deterministic_reviews(seed: str) -> int:
        return 80 + (int(seed[2:6], 16) % 6000)

    @staticmethod
    def _deterministic_age(seed: str) -> int:
        return 90 + (int(seed[6:10], 16) % 1600)
