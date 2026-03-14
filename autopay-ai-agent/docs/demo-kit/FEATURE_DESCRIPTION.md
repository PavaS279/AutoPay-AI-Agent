# AutoPay AI Agent - Feature Description

## Product Summary
AutoPay AI Agent is an autonomous commerce assistant that converts user purchase intent into a complete buying workflow:

`Intent -> Product Search -> Price Negotiation -> Fraud Check -> Payment Orchestration`

The system is optimized for live demos and hackathon judging, with visible step-by-step reasoning and resilient payment fallback behavior.

## Core Features

### 1. Natural Language Intent Parsing
- Accepts plain user text such as: `Buy me the best protein powder under INR 1500`.
- Converts text into structured task fields:
- `action`, `product_query`, `budget_inr`, `quantity`, `constraints`.
- Uses AWS Bedrock (Claude 3 Sonnet) for primary parsing.
- Falls back to deterministic local parsing if Bedrock is unavailable.

### 2. Dynamic Marketplace Discovery
- Supports multi-source product discovery:
- `amazon`, `flipkart`, `meesho`, `myntra`, `ajio`, `snapdeal`, `jiomart`.
- Uses SerpAPI for live cross-platform search aggregation.
- Automatically falls back to local catalog data if live sources fail.
- Product entries are tagged with:
- `platform` (`amazon`, `flipkart`, `demo`, etc.)
- `source_type` (`live` or `catalog`)

### 3. Product Ranking and Selection
- Shortlists products and computes a score using:
- relevance to user query
- budget fit
- seller trust signals (rating, review volume)
- Selects the top candidate as `best-fit product`.
- UI shows full comparison table for shortlisted products.

### 4. Negotiation Agent
- Applies deterministic discount and coupon strategy.
- Computes:
- base price
- discount %
- discount amount
- final price
- coupon code
- Uses Bedrock optionally to generate concise negotiation reasoning.
- Includes guardrails to normalize currency wording to INR.

### 5. Fraud Risk Agent
- Computes rule-based fraud score and risk level (`low`, `medium`, `high`).
- Inputs include:
- seller age
- seller rating
- review count
- discount anomaly depth
- Uses Bedrock optionally for human-readable risk explanation.

### 6. Pine Labs Payment Integration
- Authenticates with Pine Labs sandbox credentials.
- Creates real order IDs when sandbox routes are reachable.
- Supports payment modes:
- `auto`
- `confirm_then_pay`
- `manual_link`
- Handles sandbox limitations gracefully and returns meaningful pending states.

### 7. Payment Mode Controls
- `auto`: immediately initiates payment after risk approval.
- `confirm_then_pay`: generates recommendation first, waits for user confirmation button.
- `manual_link`: creates order without immediate collect step.
- Includes API endpoint to fetch latest order status.

### 8. Agentic Checkout
- Dedicated endpoint for full autonomous execution:
- `POST /api/checkout/agentic`
- Forces autonomous mode with smart retry enabled.
- Intended for zero-human-intervention checkout demos.

### 9. Smart Retry Engine
- Adaptive retry logic for failed/pending payment outcomes.
- Automatically chooses retry rail based on current state:
- status poll on existing order
- fallback manual-link order rail if needed
- Captures retry metadata in response (`retry_attempts`).

### 10. Voice Payment Agent
- Voice transcript endpoint:
- `POST /api/voice/purchase`
- Normalizes spoken text to purchase intent.
- Optional confirmation-phrase validation before payment execution.
- Supports all payment modes in voice flow.

### 11. Intelligence Decisioning
- Decisioning engine evaluates risk, budget fit, source quality, and requested mode.
- Outputs:
- `strategy`
- `confidence`
- `recommended_payment_mode`
- `reasons`
- Included in purchase response as `decisioning`.

### 12. Source Connections UI
- Separate UI panel to manage source configuration:
- Dynamic search toggle
- SerpAPI key input (masked)
- Marketplace source toggles
- Connection test and status indicators

### 13. Analysis-Focused Demo UI
- Stage tracker for all pipeline steps.
- Why-this-is-best explanation panel.
- Structured risk + payment summary.
- Marketplace comparison table with scoring.
- Execution log with latest final step messages.

## Reliability and Safety Features
- Bedrock fallback logic for robust intent handling.
- Pine Labs timeout controls and fallback behavior.
- XSS-safe frontend rendering for external/model text.
- Clear live-vs-catalog source transparency in logs and UI.
- Voice confirmation gating for safer voice-initiated checkout.

## Current Limitation Notes
- Consumer marketplace direct scraping is anti-bot restricted; live search relies on SerpAPI.
- Pine Labs sandbox UPI collect route can return `404` in some environments.
- In such cases, order is created and payment remains `pending` until completion path succeeds.
