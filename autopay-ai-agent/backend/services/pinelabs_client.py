import requests
import json
import uuid
import logging
from datetime import datetime, timezone

from backend.config import Config


class PineLabsClient:
    def __init__(self):
        self.base_url = Config.PINELABS_BASE_URL
        self.client_id = Config.PINELABS_CLIENT_ID
        self.client_secret = Config.PINELABS_CLIENT_SECRET
        self.token = None
        self.mock_mode = Config.USE_MOCK_PINELABS or not Config.is_pinelabs_configured()
        self.logger = logging.getLogger(__name__)

    def _headers(self) -> dict:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.token}",
            "Request-Timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z",
            "Request-ID": str(uuid.uuid4())
        }

    def _handle_response(self, response):
        if response.status_code >= 400:
            self.logger.error(f"Pine Labs API error {response.status_code}: {response.text}")
            raise Exception(f"Pine Labs API error {response.status_code}: {response.text}")
        try:
            return response.json()
        except json.JSONDecodeError:
            return {"raw": response.text}

    def authenticate(self) -> bool:
        url = f"{self.base_url}/auth/v1/token"
        headers = {"Content-Type": "application/json"}
        payload = {
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "grant_type": "client_credentials"
        }
        
        try:
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=Config.HTTP_TIMEOUT_SECONDS,
            )
            response.raise_for_status()
            data = response.json()
            self.token = data.get("access_token")
            self.logger.info("Successfully authenticated with PineLabs")
            return True
        except Exception as e:
            self.logger.error(f"Authentication failed: {e}")
            return False

    def create_order(self, amount_paise: int, merchant_ref: str, product_name: str) -> dict:
        if self.mock_mode:
            return self._mock_order(amount_paise, merchant_ref, product_name)

        url = f"{self.base_url}/pay/v1/orders"
        payload = {
            "merchant_order_reference": merchant_ref,
            "order_amount": {"value": amount_paise, "currency": "INR"},
            "pre_auth": False,
            "purchase_details": {
                "customer": {"email_id": "agent@autopay.ai"},
                "merchant_metadata": {"product": product_name}
            }
        }
        response = requests.post(
            url,
            headers=self._headers(),
            json=payload,
            timeout=Config.HTTP_TIMEOUT_SECONDS,
        )
        return self._handle_response(response)

    def discover_offers(self, order_id: str, card_bin: str = "459150") -> dict:
        if self.mock_mode:
            return {"order_id": order_id, "offers": [{"type": "instant_discount", "value": 120}]}

        url = f"{self.base_url}/pay/v1/offers/discovery"
        payload = {
            "order_id": order_id, 
            "card_details": {"card_bin": card_bin}
        }
        response = requests.post(
            url,
            headers=self._headers(),
            json=payload,
            timeout=Config.HTTP_TIMEOUT_SECONDS,
        )
        return self._handle_response(response)

    def pay_upi_collect(self, order_id: str, upi_id: str) -> dict:
        if self.mock_mode:
            return {
                "order_id": order_id,
                "payment_status": "SUCCESS",
                "upi_id": upi_id,
                "payment_link": f"https://mock.pinelabs/pay/{order_id}",
            }

        url = f"{self.base_url}/pay/v1/payments/upi/collect"
        payload = {
            "order_id": order_id, 
            "upi": {"upi_id": upi_id}
        }
        response = requests.post(
            url,
            headers=self._headers(),
            json=payload,
            timeout=Config.HTTP_TIMEOUT_SECONDS,
        )
        return self._handle_response(response)

    def get_order_status(self, order_id: str) -> dict:
        url = f"{self.base_url}/pay/v1/orders/{order_id}"
        response = requests.get(
            url,
            headers=self._headers(),
            timeout=Config.HTTP_TIMEOUT_SECONDS,
        )
        return self._handle_response(response)

    def cancel_order(self, order_id: str) -> dict:
        url = f"{self.base_url}/pay/v1/orders/{order_id}/cancel"
        response = requests.put(
            url,
            headers=self._headers(),
            timeout=Config.HTTP_TIMEOUT_SECONDS,
        )
        return self._handle_response(response)

    def is_authenticated(self) -> bool:
        return self.token is not None

    def initiate_payment(
        self,
        amount_inr: float,
        merchant_ref: str,
        product_name: str,
        upi_id: str,
    ) -> dict:
        amount_paise = int(round(amount_inr * 100))

        if self.mock_mode:
            order = self._mock_order(amount_paise, merchant_ref, product_name)
            collect = self.pay_upi_collect(order["order_id"], upi_id)
            return {
                "status": "success",
                "provider": "pine_labs",
                "order_id": order["order_id"],
                "amount_inr": amount_inr,
                "payment_url": collect.get("payment_link"),
                "raw_response": {"order": order, "collect": collect},
            }

        try:
            if not self.is_authenticated() and not self.authenticate():
                raise RuntimeError("Pine Labs authentication failed.")

            order = self.create_order(
                amount_paise=amount_paise,
                merchant_ref=merchant_ref,
                product_name=product_name,
            )

            order_data = order.get("data", order)
            order_id = order_data.get("order_id") or order_data.get("id")
            if not order_id:
                raise RuntimeError(f"Pine Labs did not return order_id. Response: {order}")

            try:
                collect = self.pay_upi_collect(order_id=order_id, upi_id=upi_id)
            except Exception as collect_exc:
                self.logger.warning("UPI collect step failed for order %s: %s", order_id, collect_exc)
                return {
                    "status": "pending",
                    "provider": "pine_labs",
                    "order_id": order_id,
                    "amount_inr": amount_inr,
                    "payment_url": None,
                    "raw_response": {"order": order, "collect_error": str(collect_exc)},
                }

            return {
                "status": "success",
                "provider": "pine_labs",
                "order_id": order_id,
                "amount_inr": amount_inr,
                "payment_url": collect.get("payment_link") or collect.get("deep_link"),
                "raw_response": {"order": order, "collect": collect},
            }
        except Exception as exc:
            self.logger.error("Pine Labs initiation failed: %s", exc)
            if Config.ALLOW_PAYMENT_FALLBACK:
                self.logger.warning("Falling back to mock Pine Labs response.")
                self.mock_mode = True
                return self.initiate_payment(amount_inr, merchant_ref, product_name, upi_id)
            raise

    def create_order_only(
        self,
        amount_inr: float,
        merchant_ref: str,
        product_name: str,
    ) -> dict:
        amount_paise = int(round(amount_inr * 100))

        if self.mock_mode:
            order = self._mock_order(amount_paise, merchant_ref, product_name)
            return {
                "status": "pending",
                "provider": "pine_labs",
                "order_id": order["order_id"],
                "amount_inr": amount_inr,
                "payment_url": order.get("payment_link"),
                "raw_response": {"order": order},
            }

        try:
            if not self.is_authenticated() and not self.authenticate():
                raise RuntimeError("Pine Labs authentication failed.")

            order = self.create_order(
                amount_paise=amount_paise,
                merchant_ref=merchant_ref,
                product_name=product_name,
            )
            order_data = order.get("data", order)
            order_id = order_data.get("order_id") or order_data.get("id")
            if not order_id:
                raise RuntimeError(f"Pine Labs did not return order_id. Response: {order}")

            return {
                "status": "pending",
                "provider": "pine_labs",
                "order_id": order_id,
                "amount_inr": amount_inr,
                "payment_url": None,
                "raw_response": {"order": order, "order_token": order_data.get("order_token")},
            }
        except Exception as exc:
            self.logger.error("Pine Labs order creation failed: %s", exc)
            if Config.ALLOW_PAYMENT_FALLBACK:
                self.logger.warning("Falling back to mock Pine Labs order response.")
                self.mock_mode = True
                return self.create_order_only(amount_inr, merchant_ref, product_name)
            raise

    def map_order_status(self, order_id: str, amount_inr: float | None = None) -> dict:
        if self.mock_mode:
            return {
                "status": "pending",
                "provider": "pine_labs",
                "order_id": order_id,
                "amount_inr": float(amount_inr or 0),
                "payment_url": None,
                "raw_response": {"mocked": True},
            }

        if not self.is_authenticated() and not self.authenticate():
            raise RuntimeError("Pine Labs authentication failed.")

        raw = self.get_order_status(order_id)
        data = raw.get("data", raw)
        external_status = str(data.get("status", "")).upper()
        mapped_status = "pending"
        if external_status in {"PROCESSED", "PAID", "SUCCESS", "CAPTURED"}:
            mapped_status = "success"
        elif external_status in {"FAILED", "DECLINED", "CANCELLED", "EXPIRED"}:
            mapped_status = "failed"

        value_paise = data.get("order_amount", {}).get("value")
        inferred_amount = float(amount_inr or 0)
        if isinstance(value_paise, (int, float)):
            inferred_amount = float(value_paise) / 100.0

        return {
            "status": mapped_status,
            "provider": "pine_labs",
            "order_id": data.get("order_id") or order_id,
            "amount_inr": inferred_amount,
            "payment_url": None,
            "raw_response": {"order_status": raw},
        }

    def _mock_order(self, amount_paise: int, merchant_ref: str, product_name: str) -> dict:
        return {
            "order_id": f"MOCK-{uuid.uuid4().hex[:10].upper()}",
            "merchant_order_reference": merchant_ref,
            "order_amount": {"value": amount_paise, "currency": "INR"},
            "product_name": product_name,
            "status": "CREATED",
            "mocked": True,
        }

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    client = PineLabsClient()
    success = client.authenticate()
    print(f"Authenticated: {success}")
