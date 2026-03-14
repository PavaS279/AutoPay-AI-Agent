# AutoPay AI Agent - Runbook

## 1. Purpose
This runbook explains how to configure, run, validate, and troubleshoot the AutoPay AI Agent for local development and demo use.

## 2. Prerequisites
- Python 3.10+ installed
- Internet connectivity
- Pine Labs sandbox credentials
- AWS Bedrock credentials
- SerpAPI key for live marketplace discovery

## 3. Environment Configuration
Open `backend/.env` and configure:

```env
# Pine Labs
PINELABS_CLIENT_ID=...
PINELABS_CLIENT_SECRET=...
PINELABS_BASE_URL=https://pluraluat.v2.pinepg.in/api
USE_MOCK_PINELABS=false
ALLOW_PAYMENT_FALLBACK=true

# AWS Bedrock
AWS_DEFAULT_REGION=us-east-1
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_SESSION_TOKEN=...
BEDROCK_MODEL_ID=anthropic.claude-3-sonnet-20240229-v1:0
USE_MOCK_BEDROCK=false

# Dynamic search
ENABLE_DYNAMIC_SEARCH=true
MARKETPLACE_SOURCES=amazon,flipkart,meesho,myntra,ajio,snapdeal,jiomart
SERPAPI_API_KEY=...
HTTP_TIMEOUT_SECONDS=8
```

## 4. Install Dependencies
From repo root (`autopay-ai-agent`):

```powershell
pip install -r backend/requirements.txt
```

## 5. Start Services

### Backend
```powershell
uvicorn backend.app:app --host 0.0.0.0 --port 8080
```

### Frontend
From `frontend/`:

```powershell
python -m http.server 5500
```

## 6. Health Checks

### Backend health
`GET http://127.0.0.1:8080/health`

Expected important flags:
- `bedrock_available: true`
- `pinelabs_configured: true`
- `dynamic_search_enabled: true`

### Source connections
`GET http://127.0.0.1:8080/api/connections`

Expected:
- `serpapi_key_configured: true`
- enabled sources show `status: ready`

## 7. UI Operation
Open:
- `http://127.0.0.1:5500`

### Agent Demo tab
- Enter intent
- Select payment mode:
- `auto`
- `confirm_then_pay`
- `manual_link`
- Click `Run Agent`

### Source Connections tab
- Add/update SerpAPI key
- Toggle sources
- `Save Connections`
- `Test Connection`

## 8. Payment Mode Behavior

### auto
- Payment initiation is attempted immediately after fraud approval.
- Typical sandbox result: `pending` with real Pine Labs order ID.

### confirm_then_pay
- Pipeline returns `requires_confirmation`.
- Click `Confirm Payment` in UI to trigger payment.

### manual_link
- Order is created without immediate collect attempt.
- Use `Refresh Payment Status` to poll current status.

## 9. API Quick Tests

### Purchase
```powershell
curl -X POST http://127.0.0.1:8080/api/purchase `
  -H "Content-Type: application/json" `
  -d "{\"message\":\"Buy me the best protein powder under INR 1500\",\"payment_mode\":\"auto\"}"
```

### Agentic checkout (zero-human flow)
```powershell
curl -X POST http://127.0.0.1:8080/api/checkout/agentic `
  -H "Content-Type: application/json" `
  -d "{\"message\":\"Buy me the best protein powder under INR 1500\"}"
```

### Confirm payment
```powershell
curl -X POST http://127.0.0.1:8080/api/purchase/confirm `
  -H "Content-Type: application/json" `
  -d "{\"amount_inr\":1430,\"product_name\":\"Optimum Nutrition\",\"upi_id\":\"demo@upi\"}"
```

### Voice purchase
```powershell
curl -X POST http://127.0.0.1:8080/api/voice/purchase `
  -H "Content-Type: application/json" `
  -d "{\"transcript\":\"confirm payment and buy best mobile phone under INR 15000\",\"payment_mode\":\"confirm_then_pay\",\"require_confirmation_phrase\":true,\"confirmation_phrase\":\"confirm payment\"}"
```

### Poll order status
```powershell
curl -X POST http://127.0.0.1:8080/api/purchase/status `
  -H "Content-Type: application/json" `
  -d "{\"order_id\":\"v1-...\"}"
```

## 10. Troubleshooting

### UI shows only DEMO (CATALOG)
- Verify `SERPAPI_API_KEY` is set.
- Run `Test Connection` in Source Connections tab.
- Check if selected product is still best-ranked demo item even with live shortlist.

### Payment always pending
- Expected in many Pine Labs sandbox scenarios when collect route is unavailable.
- Confirm order creation via `purchase/status` endpoint.
- Smart retry attempts are included in `retry_attempts` response field.

### Bedrock not used
- Check `/health` for `bedrock_available`.
- Verify AWS credentials/session token validity and region access.

### Connection save cleared key
- Fixed behavior now preserves existing key when blank value is submitted.

## 11. Security Notes
- Do not store real account passwords in UI or code.
- Use API keys and sandbox credentials only.
- Rotate any credentials that were shared in chat or logs.
