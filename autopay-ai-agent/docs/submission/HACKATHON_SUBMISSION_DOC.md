# Pine Labs AI Hackathon Submission Document

## Team / Project
- Project Name: AutoPay AI Agent
- Repository: `https://github.com/<your-username>/autopay-ai-agent`
- Demo URL: `https://<your-frontend-domain>`

## Problem Statement
Online checkout is still a high-friction flow. Users manually search across platforms, compare options, apply offers, evaluate trust, and complete payment in separate steps. This increases drop-off and reduces conversion.

## Approach
We designed a focused autonomous commerce pipeline that converts one natural-language intent into a completed payment action:

1. Intent parsing with AWS Bedrock
2. Marketplace search and product scoring
3. Offer/discount negotiation
4. Fraud/risk assessment
5. Pine Labs payment initiation

The entire run is visible in a live reasoning timeline so users and judges can see what each agent did and why.

## Proposed Solution
`User intent -> Intent Agent -> Commerce Agent -> Negotiation Agent -> Fraud Agent -> Pine Labs Payment`

### Core capabilities
- Bedrock-powered intent parsing into structured task JSON
- Cross-source product comparison with relevance/trust scoring
- Negotiated price output with coupon/discount reasoning
- Fraud risk scoring (low/medium/high) with rule+LLM explanation
- Payment modes:
  - `auto`
  - `confirm_then_pay`
  - `manual_link`
- Smart retry hooks and decisioning outputs for resilient autonomous checkout

### Demo flow
Input example: `Buy me the best protein powder under INR 1500`

Output:
- best shortlisted options
- selected product + explanation
- negotiated price
- fraud score
- payment trigger/order state

## Architecture
- Backend: FastAPI (agent orchestration + APIs)
- AI: AWS Bedrock (Claude Sonnet + fallback support)
- Payments: Pine Labs integration (with safe mock fallback for demo reliability)
- Frontend: interactive dashboard with run history, progress view, comparison table, and payment actions

## Why this matters
- Reduces checkout friction from many steps to one intent
- Makes trust/risk explicit before payment
- Enables autonomous recurring commerce patterns

## Public deployment notes
- Frontend and backend are deployable on free tiers (see `docs/submission/HOSTING_AND_FORM_FILL_GUIDE.md`)
- Chat run history persists at `backend/data/chat_history.json` (or equivalent deployed storage path)
