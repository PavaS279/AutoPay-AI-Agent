import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class ChatHistoryStore:
    def __init__(self, storage_path: Path):
        self.storage_path = storage_path
        self._lock = threading.Lock()
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.storage_path.exists():
            self.storage_path.write_text("[]", encoding="utf-8")

    def list_history(self, limit: int = 20) -> list[dict[str, Any]]:
        items = self._read_items()
        items.sort(key=lambda entry: entry.get("created_at", ""), reverse=True)
        return items[: max(1, limit)]

    def add_purchase_run(self, message: str, purchase_response: dict[str, Any]) -> dict[str, Any]:
        selected = purchase_response.get("selected_product", {})
        payment = purchase_response.get("payment", {})
        negotiated = purchase_response.get("negotiated_offer", {})
        payload = {
            "id": f"run-{uuid.uuid4().hex[:12]}",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "message": message,
            "payment_mode": purchase_response.get("payment_mode", "auto"),
            "payment_status": payment.get("status", "unknown"),
            "selected_product_title": selected.get("title", ""),
            "source": selected.get("source_type", "catalog"),
            "platform": selected.get("platform", "demo"),
            "final_price_inr": negotiated.get("final_price_inr"),
            "order_id": payment.get("order_id"),
            "purchase_response": purchase_response,
        }
        with self._lock:
            items = self._read_items()
            items.append(payload)
            # Keep latest 200 runs only.
            items = sorted(items, key=lambda entry: entry.get("created_at", ""), reverse=True)[:200]
            self._write_items(items)
        return payload

    def clear(self) -> None:
        with self._lock:
            self._write_items([])

    def _read_items(self) -> list[dict[str, Any]]:
        try:
            raw = self.storage_path.read_text(encoding="utf-8")
            data = json.loads(raw)
            if isinstance(data, list):
                return [entry for entry in data if isinstance(entry, dict)]
            return []
        except Exception:
            return []

    def _write_items(self, items: list[dict[str, Any]]) -> None:
        self.storage_path.write_text(json.dumps(items, ensure_ascii=True, indent=2), encoding="utf-8")
