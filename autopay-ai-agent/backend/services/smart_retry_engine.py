class SmartRetryEngine:
    def recover_payment(
        self,
        *,
        initial_payload: dict,
        amount_inr: float,
        merchant_ref: str,
        product_name: str,
        upi_id: str,
        pinelabs_client,
    ) -> tuple[dict, list[dict]]:
        attempts: list[dict] = []
        status = (initial_payload.get("status") or "").lower()
        order_id = initial_payload.get("order_id")

        if status == "success":
            return initial_payload, attempts

        # Conservative retry policy:
        # 1) If pending with order id: poll status first, avoid duplicate collect calls.
        if status == "pending" and order_id:
            polled = pinelabs_client.map_order_status(order_id=order_id, amount_inr=amount_inr)
            attempts.append(
                {
                    "rail": "status_poll",
                    "status": polled.get("status"),
                    "order_id": polled.get("order_id"),
                    "message": "Polled existing order status before creating new payment attempt.",
                }
            )
            return polled, attempts

        # 2) If failed or pending without order id: retry with alternative rail by creating order only.
        alt_ref = f"{merchant_ref}-R1"
        manual = pinelabs_client.create_order_only(
            amount_inr=amount_inr,
            merchant_ref=alt_ref,
            product_name=product_name,
        )
        attempts.append(
            {
                "rail": "manual_link",
                "status": manual.get("status"),
                "order_id": manual.get("order_id"),
                "message": "Fallback to manual-link rail after unsuccessful initial attempt.",
            }
        )
        return manual, attempts
