# AutoPay AI Agent

Demo-first autonomous commerce flow:

`User intent -> Intent parsing (Bedrock) -> Commerce search -> Negotiation -> Fraud check -> Pine Labs payment`

## Project Structure

- `backend/agents/` - intent, commerce, negotiation, fraud agents
- `backend/routes/` - FastAPI API routes
- `backend/pipeline/` - orchestration glue across agents
- `backend/services/` - Bedrock + Pine Labs clients
- `backend/models/` - request/response schemas
- `backend/utils/` - demo catalog and helpers
- `frontend/` - simple chat-like demo UI

## Run Backend

```bash
cd autopay-ai-agent/backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set credentials.

```bash
cd ..
uvicorn backend.app:app --reload --port 8080
```

## Run Frontend

Serve the `frontend` folder with any static server, for example:

```bash
cd frontend
python -m http.server 5500
```

Open `http://localhost:5500`.

## Public Deployment (Hackathon)

- See [docs/submission/HOSTING_AND_FORM_FILL_GUIDE.md](docs/submission/HOSTING_AND_FORM_FILL_GUIDE.md) for:
  - free hosting options,
  - public form links to submit,
  - exact field mapping for hackathon submission.

- Render blueprint file is available at:
  - `render.yaml`
  - set backend env vars in Render dashboard after deploy.

- Frontend API base is configured in:
  - `frontend/config.js`
  - set `apiBase` to your deployed backend URL.

## Core Demo Endpoint

`POST /api/purchase`

Example payload:

```json
{
  "message": "Buy me the best protein powder under ₹1500"
}
```

Response includes:

- parsed intent
- shortlisted products
- negotiated offer
- fraud assessment
- payment initiation result
- `trace[]` for step-by-step reasoning

## Dynamic Marketplace Mode

By default, catalog fallback is always available.

For real-time cross-platform product discovery (Amazon / Flipkart / Meesho), set:

```env
ENABLE_DYNAMIC_SEARCH=true
MARKETPLACE_SOURCES=amazon,flipkart,meesho
SERPAPI_API_KEY=your_serpapi_key
```

Get SerpAPI key:

1. Create account at `https://serpapi.com`.
2. Open dashboard `https://serpapi.com/manage-api-key`.
3. Copy API key and add it to `backend/.env` as `SERPAPI_API_KEY=...`.

Why this is needed:

- direct scraping from marketplaces is often blocked (`403/503`, anti-bot),
- search API aggregation is more reliable for hackathon demos and live retries.

## Batch-wise Build Map (Implemented)

1. Foundation: FastAPI app, schemas, Bedrock intent parse endpoint
2. Core agents: intent + commerce search with trust scoring
3. Negotiation + fraud agents
4. Pine Labs integration with mock-safe fallback
5. Frontend chat UI showing reasoning timeline
