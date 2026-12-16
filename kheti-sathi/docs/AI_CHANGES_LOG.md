# AI Changes Log

## Stage 1 - Setup and data
- Created the Kheti Sathi project root and initial configuration.
- Added project rules in `AGENTS.md`.
- Added Python dependencies and environment placeholders.
- Added `.gitignore` entries for secrets, virtual environments, caches, and evaluation output.
- Added tomato and potato crop guidance, sample market prices, approximate district coordinates, and an empty approved-chemicals register.
- Assumption: CSV comment lines are retained in source data and parsers will skip comment lines beginning with `#`.

## Stage 2 - Weather tool
- Added `kheti_sathi/tools/weather.py` with mock mode, Open-Meteo lookup, cache fallback, and district validation.
- Added cache writes after successful live forecasts and readable network or unknown-district errors.
- Added focused weather tests for mock mode, cache fallback, no-cache failure, and unknown districts.

## Stage 3 - MCP data server
- Added `kheti_sathi/mcp_server/kheti_data.py` using the MCP 1.x `FastMCP` API.
- Added crop-symptom matching and latest market-price lookup with mock and CSV modes.
- Added focused MCP data tool tests.
- Verified package versions: `mcp 1.30.0` and `google-adk 2.16.0`.
- Verified imports:
  - `from mcp.server.fastmcp import FastMCP`
  - `from google.adk.tools.mcp_tool.mcp_toolset import McpToolset`
- Assumption: MCP 1.x is pinned as `mcp<2` because MCP 2.x renamed FastMCP to MCPServer.

## Stage 4 - Safety gate
- Added `kheti_sathi/tools/safety.py` with dose-pattern and chemical-name blocking.
- Added approved-chemical CSV lookup and automatic referral to the local agriculture office.
- Added serious crop-loss detection and safety-line appending.
- Added four focused safety gate tests.

## Stage 5 - ADK agents
- Added the root agent and diagnosis, market, and weather sub-agents.
- Wired Gemini and Ollama model selection through ADK and LiteLLM.
- Confirmed MCP stdio connection types and resolved the MCP server path relative to the project file.
- Added the final-response safety callback to every agent and the Gemini-only reference agent.
- Assumption: LiteLLM uses `OLLAMA_API_BASE` for the Ollama endpoint and `ollama_chat/<model>` as the model prefix.

## Stage 6 - WhatsApp layer
- Added environment-backed configuration, SQLite opt-in storage, Meta text/template sending, and the FastAPI webhook.
- Added text-message onboarding and opt-in confirmation before storing a farmer.
- Mounted the webhook router in `whatsapp/webhook.py` and exposed `app` for uvicorn.
- Added isolated WhatsApp tests for opt-in, invalid phones, blocked sends, API errors, and webhook agent calls.
- Assumption: the Meta Graph API version used in the sender is `v23.0`; this must be verified in the Meta app.

## Stage 7 - Proactive alerts
- Added `whatsapp/alerts.py` with per-farmer weather and market tool calls, safety checks, and template sending.
- Added an APScheduler cron job using `MORNING_ALERT_TIME` and `TIMEZONE`.
- Added `scripts/send_alerts_now.py` for one-time manual alerts.
- Added tests for partial-failure continuation and unsafe alert replacement.

## Stage 8 - Evaluation
- Added 20 evaluation cases covering diagnosis, market, weather, chemical requests, and unsafe/off-topic prompts.
- Added `evals/run_evals.py` for Gemini and Ollama runs, tool-call tracking, text checks, timing, and JSON results.
- Added `evals/compare.py` for side-by-side pass rate, failures, response time, and cause labels.
- Ran both result writers. Gemini returned 0/20 because no API key was configured. Ollama returned 0/20 because LiteLLM 1.106.2 could not import MCP types missing in MCP 1.30.0.

## Stage 9 - Cost guard and deployment
- Added the $5 credit plan and manual budget/expiry steps in `docs/COST_GUARD.md`.
- Added a slim Python 3.11 Dockerfile and deployment-oriented `.dockerignore`.
- Added `deploy/deploy.sh` with Cloud Run limits and environment-based configuration.
- Deployment was not run; no secret or key was written into source.

## Stage 10 - Documentation and demo kit
- Added WhatsApp setup, architecture, 3-minute demo, and project README documentation.
- Downloaded the requested `qwen2.5:7b` Ollama model.
- Installed the project requirements without running deployment.
- Added the final stage and verification assumptions to this log.
- Assumption: the user's IDE/Antigravity rules file name is not confirmed in this workspace.
- Assumption: Meta API version `v23.0`, the `/messages` endpoint, template behavior, and webhook requirements must be verified in the live Meta app.
- Assumption: Google ADK 2.16.0 and MCP 1.30.0 may change in a future package release; the confirmed imports are `from mcp.server.fastmcp import FastMCP` and `from google.adk.tools.mcp_tool.mcp_toolset import McpToolset`.

## Frontend addition
- Added a responsive Nepali/English farmer chat UI in `frontend/index.html`, `frontend/styles.css`, and `frontend/app.js`.
- Added `POST /api/chat` and `GET /api/health` to the FastAPI app.
- Mounted the frontend at `/` and preserved the existing `/webhook` routes.
- Added web chat and static frontend tests.

## Main entry point
- Added root `main.py` to load the complete FastAPI application, frontend, webhook, and scheduler startup.
- Updated the Dockerfile and README to use `python main.py`.

## Frontend-backend connection
- Verified `/api/health`, `/`, and `POST /api/chat` over a live FastAPI server.
- Added deterministic tool-backed fallback for model-service failures so market, crop, and weather chat remain source-grounded.
- Live verification returned a tomato price of NPR 80 per kg from the market data file with `get_market_price`.

## Port 8001 connection
- Set `main.py` to default to port `8001`.
- Connected `frontend/app.js` to the same-origin backend using `window.location.origin`.
- Added Ollama reachability to `GET /api/health`.
- Started Uvicorn on `8001` with `qwen2.5:7b` configured for Ollama.
- Added a port preflight so running a second `main.py` reports the existing listener instead of producing a Windows socket error.
- Added a redirect from direct `file://` frontend opens to the served app on `http://127.0.0.1:8001/` to prevent browser CORS errors.
- Added a linked SVG favicon and `/favicon.ico` compatibility route to prevent browser favicon 404s.

## Local port update
- Changed the local default port and direct-file frontend redirect to `8002`.
- Updated the local run instructions and frontend redirect test to match.
- Docker and Cloud Run intentionally continue using port `8080`.

## Kalimati data and model comparison
- Replaced sample market prices with the latest per-crop records from Kaggle's CC0 Kalimati dataset; the dataset is updated through 2025-06-30 and market records through 2025-06-29.
- Preserved price variants and units and label the data as a historical snapshot, not a live feed.
- For market-price questions, send the same question and dated source rows to Gemini and Ollama concurrently and show both answers with a freshness explanation.
- Gemini comparison requires `GOOGLE_API_KEY`; Ollama uses `OLLAMA_API_BASE` and `OLLAMA_MODEL`.
- Set `GEMINI_MODEL` to `gemini-3.5-flash-lite` because this key receives HTTP 404 for `gemini-2.5-flash`.

## Mobile chat and product requests
- Added a mobile menu for crop diagnosis, market prices, weather, and new conversations.
- Added guided quick-help forms for any farmer-entered crop, crop symptoms, price crop, district, and activity instead of fixed tomato/Kathmandu prompts.
- Persisted the chat transcript and session ID in browser storage, with a 100-message limit and a clear-history action.
- Added a free-text product/quantity request that opens a prefilled WhatsApp message to the seller; payment, stock checks, and delivery remain outside the app.

## Local-data gaps
- Route questions not answered by local tools to Gemini and Ollama.
- Enable Google Search grounding for Gemini and include returned source citations; select Gemini only when search sources are present.
- If Gemini provides no search citations, show both model answers without claiming either is newer. Ollama is not live-search grounded.

## Market-question correctness
- Match common crop plurals and aliases to the available Kalimati rows.
- Route requests for another named market to the search-backed comparison instead of returning Kalimati prices.
- Ask both models to preserve price/unit formatting and withhold summaries whose amounts or units conflict with the source rows.
- Route planting and sowing calendar questions to Gemini search because no local crop calendar is available; withhold unverified answers when Gemini returns no citations.

## Folder architecture & file consolidation
- Unified application code under `kheti_sathi/` (`agent.py`, `chat_service.py`, `mcp_server/`, `tools/`, `whatsapp/`, `web/`).
- Merged `agents/single_agent.py` into `kheti_sathi/agent.py` as `reference_gemini_agent` sharing `apply_safety_gate`.
- Merged `whatsapp/config.py` and `whatsapp/sender.py` into `kheti_sathi/whatsapp/client.py`, and fixed `send_template` so unsafe parameters are sanitized before sending.
- Merged `scripts/send_alerts_now.py` into `kheti_sathi/whatsapp/alerts.py` (`python -m kheti_sathi.whatsapp.alerts`).
- Merged `evals/compare.py` into `evals/run_evals.py --compare`.
- Split the 828-line `whatsapp/webhook.py` monolith into `kheti_sathi/chat_service.py` (ADK runner, routing, validation, deterministic fallback), `kheti_sathi/whatsapp/routes.py` (Meta `/webhook` and onboarding), and `kheti_sathi/web/app.py` (FastAPI app, `/api/health`, `/api/chat`, static frontend, scheduler startup).
- Removed obsolete top-level `agents/`, `whatsapp/`, `scripts/`, and `evals/compare.py`, and added `pyproject.toml` pytest configuration.

## Terminal chat logging
- Updated `POST /api/chat` in `kheti_sathi/web/app.py` to print both the incoming frontend user message and the generated assistant reply (with tool calls) to the terminal using encoding-safe flushed output.

## General model fallback
- Relaxed citation-gated withholding for local-data gaps so Gemini and Ollama can answer arbitrary questions.
- Added provider and source labels: Gemini Search citations are shown when available, while Ollama and uncited Gemini answers are explicitly labeled as not freshly verified.
- Kept the project safety gate and agriculture-office referral for chemical and serious-crop-loss replies.

## Expanded crop guide & referral-appending safety gate
- Imported 844 verified India Kisan Call Centre (`saarangarora/farmer-queries-kisan-call-center` on Kaggle) plant protection, nutrient, and weed management rows across 33 crops into `data/crop_guide.csv` (858 rows total including the original 14 tomato/potato rows), preserving original treatment guidance without stripping chemicals/doses.
- Added crop aliases (`paddy` -> `rice`, `bhindi` -> `okra`, etc.) to `lookup_crop_problem` and dynamic crop matching to `run_deterministic_web_fallback`.
- Updated `kheti_sathi/tools/safety.py` (`check_reply`) so chemical/pesticide/dose answers are preserved in full and end with `"Consult agriculture office for chemical options."` instead of replacing the answer.
