# AutoPay AI Agent - Demo Document

## 1. Demo Objective
Show autonomous buying in under 2 minutes with visible agent intelligence and Pine Labs payment orchestration.

## 2. Demo Storyline
Problem:
- Online buying requires too many manual steps: search, compare, bargain, trust-check, checkout.

Solution:
- AutoPay AI Agent does the full flow automatically:
- intent understanding
- cross-source product search
- negotiation
- fraud scoring
- payment initiation

## 3. Pre-Demo Checklist (5 minutes)
- Backend running on `http://127.0.0.1:8080`
- Frontend running on `http://127.0.0.1:5500`
- `/health` returns `bedrock_available: true`
- Source Connections shows SerpAPI key configured
- Pine Labs keys present in `.env`
- Browser hard-refresh done (`Ctrl+F5`)

## 4. Recommended Live Prompt
Primary prompt:
- `Buy me the best protein powder under INR 1500`

Backup prompts:
- `Find the best mobile phone under INR 15000 with low fraud risk`
- `Buy wireless headphones under INR 3500 from trusted sellers`

## 5. Recommended Payment Mode For Demo
- Use `confirm_then_pay` for controlled storytelling:
- Run pipeline first
- Show analysis and selected product
- Click `Confirm Payment` live
- Show generated order ID

Fallback:
- Use `auto` if you need a faster single-click sequence.

## 6. 2-Minute Talk Track

### 0:00 - 0:15
`Today, buying online still takes multiple manual steps. We asked: what if AI executed the full checkout journey end-to-end?`

### 0:15 - 1:10
- Enter prompt and run.
- Narrate stage cards:
- intent parsed
- products compared
- best product selected
- discount negotiated
- fraud risk scored
- payment prepared
- Open comparison table and explain why selected item won.

### 1:10 - 1:35
- Click `Confirm Payment` (or show auto mode result).
- Point to:
- payment status
- Pine Labs order ID
- Explain pending state if sandbox does not complete collect step.

### 1:35 - 2:00
`This modular architecture improves conversion, controls fraud, and enables autonomous commerce flows that can scale to recurring transactions.`

## 7. What Judges Should Notice
- Bedrock usage for intent and explanation
- Transparent comparison and decision logic
- Risk gating before payment
- Real payment orchestration path with Pine Labs order IDs
- Robust fallback handling (no demo break even if sandbox path fails)

## 8. Demo Risks and Fallback Plan

### If live marketplace results are sparse
- Show Source Connections test result.
- Run prompt that typically returns mixed live+catalog shortlist.

### If Pine Labs collect endpoint fails
- Explain:
- order creation succeeded
- payment remains pending in sandbox
- use `Refresh Payment Status` / status endpoint

### If Bedrock is temporarily unavailable
- Show that deterministic fallback still executes full flow.

## 9. Post-Demo Q&A Pointers
- Why Bedrock:
- accurate intent normalization and explainability text.
- Why not account login scraping:
- reliability, anti-bot constraints, and security policy.
- Why payment modes:
- supports autonomous, approval-based, and manual-link operational models.

## 10. One-Line Close
`AutoPay AI Agent turns intent into payment-ready execution with explainable AI, fraud-aware controls, and pluggable commerce sources.`
