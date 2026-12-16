# Kheti Sathi — File Architecture

This document describes the file and package layout of **Kheti Sathi** after consolidating all application code under `kheti_sathi/`.

## Directory Tree

```text
kheti-sathi/
├── main.py                              # Primary backend & Uvicorn entrypoint (default port 8002)
├── pyproject.toml                       # Pytest configuration (pythonpath and testpaths)
├── requirements.txt                     # Python package dependencies
├── Dockerfile                           # Slim Python 3.11 container image (port 8080)
├── .dockerignore                        # Docker build exclusions
├── .gitignore                           # Git exclusions (.env, .venv, caches, eval results)
├── .env                                 # Local environment variables & API secrets (untracked)
├── AGENTS.md                            # Coding, safety, and logging rules for agents
├── README.md                            # Project overview, setup, and usage guide
├── FILE_ARCHITECTURE.md                 # This file architecture reference
│
├── kheti_sathi/                         # Unified Python application package
│   ├── __init__.py                      # Exports `agent` for ADK discovery (`adk web`)
│   ├── agent.py                         # Root ADK agent, 3 sub-agents, reference Gemini agent & safety callback
│   ├── chat_service.py                  # ADK runner, market/timing routing, output validation & fallback
│   ├── mcp_server/
│   │   ├── __init__.py
│   │   └── kheti_data.py                # FastMCP stdio server (`lookup_crop_problem`, `get_market_price`)
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── model_comparison.py          # Concurrent Gemini (with optional Google Search) vs Ollama HTTP client
│   │   ├── safety.py                    # Dose/chemical filter & local agriculture office referral gate
│   │   └── weather.py                   # Open-Meteo 24h forecast, mock mode, and JSON cache fallback
│   ├── web/
│   │   ├── __init__.py
│   │   └── app.py                       # FastAPI app, `/api/health`, `/api/chat`, static UI mount, scheduler hook
│   └── whatsapp/
│       ├── __init__.py
│       ├── alerts.py                    # Morning alert formatter, APScheduler cron job & CLI runner
│       ├── client.py                    # WhatsApp env config (`load_config`) & Meta Graph API sender
│       ├── optin_store.py               # SQLite persistence for E.164 opted-in farmers
│       └── routes.py                    # Meta `/webhook` GET/POST routes & onboarding state machine
│
├── frontend/                            # Dependency-free Nepali/English farmer web UI
│   ├── index.html                       # Chat layout, quick-help dialogs, WhatsApp order-request modal
│   ├── app.js                           # API calls (`/api/health`, `/api/chat`), `localStorage` chat history
│   ├── styles.css                       # Responsive desktop/mobile styling
│   ├── favicon.svg                      # Primary SVG icon
│   └── favicon.ico                      # Legacy favicon compatibility
│
├── data/                                # Local verified datasets & runtime state
│   ├── approved_chemicals.csv           # Approved chemical register (currently header-only)
│   ├── crop_guide.csv                   # Tomato & potato symptom-to-action guide (14 rows)
│   ├── districts.csv                    # Approximate lat/lon for 10 Nepali districts
│   └── prices.csv                       # Historical Kalimati Market snapshot (latest date: 2025-06-29)
│
├── evals/                               # Model evaluation suite
│   ├── cases.json                       # 20 prompt/tool/safety test cases
│   ├── run_evals.py                     # Run evals (`--model gemini|ollama`) or compare (`--compare`)
│   └── results/
│       ├── gemini.json                  # Saved Gemini evaluation output
│       └── ollama.json                  # Saved Ollama evaluation output
│
├── tests/                               # Pytest unit & integration tests (no live model calls)
│   ├── test_agents.py                   # Root, specialist, MCP path, and reference agent tests
│   ├── test_alerts.py                   # Morning alert batch resilience and safety filtering tests
│   ├── test_kheti_data.py               # MCP CSV crop & market lookup tests
│   ├── test_model_comparison.py         # Concurrent Gemini/Ollama & search-grounding tests
│   ├── test_safety.py                   # Chemical dose & brand blocking tests
│   ├── test_weather.py                  # Mock, cache fallback, and unknown-district tests
│   └── test_whatsapp.py                 # Opt-in, sender, webhook, routing, and web UI/API tests
│
├── docs/                                # Operational & design documentation
│   ├── AI_CHANGES_LOG.md                # Chronological engineering change & assumption log
│   ├── ARCHITECTURE.md                  # High-level runtime diagram
│   ├── COST_GUARD.md                    # $5 Google Cloud / Gemini credit guardrails
│   ├── DEMO_SCRIPT.md                   # 3-minute live demo walkthrough
│   └── WHATSAPP_SETUP.md                # Meta Developer app, webhook & template setup guide
│
└── deploy/
    └── deploy.sh                        # Manual Google Cloud Run deployment script
```

---

## Key Entrypoints

| Purpose | Command | Target File |
| :--- | :--- | :--- |
| Run full backend + Web UI + WhatsApp webhook + Scheduler | `python main.py` | [main.py](main.py) |
| Run FastAPI app directly via Uvicorn | `uvicorn kheti_sathi.web.app:app --port 8002` | [kheti_sathi/web/app.py](kheti_sathi/web/app.py) |
| Run Google ADK Developer Web UI | `adk web` | [kheti_sathi/agent.py](kheti_sathi/agent.py) |
| Run MCP data server in Inspector | `npx @modelcontextprotocol/inspector python kheti_sathi/mcp_server/kheti_data.py` | [kheti_sathi/mcp_server/kheti_data.py](kheti_sathi/mcp_server/kheti_data.py) |
| Send morning WhatsApp alerts manually | `python -m kheti_sathi.whatsapp.alerts` | [kheti_sathi/whatsapp/alerts.py](kheti_sathi/whatsapp/alerts.py) |
| Run unit tests | `python -m pytest -q` | [pyproject.toml](pyproject.toml) |
| Run or compare model evaluations | `python evals/run_evals.py --model gemini` / `--compare` | [evals/run_evals.py](evals/run_evals.py) |

---

## Module Responsibilities

### 1. Web & API Layer (`kheti_sathi/web/`, `main.py`, `frontend/`)
- **`main.py`**: Checks if `PORT` (default `8002`) is already bound and starts `uvicorn` serving `kheti_sathi.web.app:app`.
- **`kheti_sathi/web/app.py`**: Creates the FastAPI `app`, mounts the WhatsApp router, serves `frontend/` at `/` (and `/favicon.ico`), exposes `GET /api/health` (with async Ollama reachability check) and `POST /api/chat` (with deterministic fallback on model/connection failures), and starts the APScheduler morning alert job on startup.
- **`frontend/`**: Static HTML/CSS/JS chat client communicating with `/api/health` and `/api/chat`, persisting up to 100 messages in `localStorage`, and offering guided quick-help forms plus a WhatsApp seller order-request link.

### 2. Chat Orchestration & Agents (`kheti_sathi/chat_service.py`, `kheti_sathi/agent.py`)
- **`kheti_sathi/chat_service.py`**:
  - Routes **planting/sowing calendar questions** directly to search-grounded Gemini vs. Ollama comparison (`require_search_sources=True`).
  - Routes **market-price questions** to `run_market_comparison_async`: matches crop aliases/plurals against `data/prices.csv`, sends non-Kalimati markets or missing crops to search-backed comparison, and validates model outputs (`_validated_market_model_answer`) so conflicting amounts or malformed units are withheld.
  - Runs all other queries through the ADK `Runner` (`_run_adk_session_async`), falling back to `run_unknown_answer_comparison_async` when local data is missing or no local tool was invoked (excluding smalltalk and district clarification prompts).
  - Provides `run_deterministic_web_fallback` when the configured LLM backend is unreachable.
- **`kheti_sathi/agent.py`**:
  - Configures `root_agent` (`kheti_sathi`) with three specialist sub-agents (`diagnosis_agent`, `market_agent`, `weather_agent`), plus `reference_gemini_agent` (`kheti_sathi_gemini`).
  - Connects `diagnosis_agent` and `market_agent` to `kheti_sathi/mcp_server/kheti_data.py` via `McpToolset` over stdio.
  - Enforces `apply_safety_gate` as an `after_model_callback` on every agent.

### 3. Tools & MCP Server (`kheti_sathi/tools/`, `kheti_sathi/mcp_server/`)
- **`kheti_sathi/mcp_server/kheti_data.py`**: `FastMCP("kheti-data")` server exposing `lookup_crop_problem` (`data/crop_guide.csv`) and `get_market_price` (`data/prices.csv`).
- **`kheti_sathi/tools/weather.py`**: Validates districts against `data/districts.csv`, returns mock forecasts when `USE_MOCKS=true`, or fetches 24h Open-Meteo forecasts with atomic caching to `data/weather_cache.json`.
- **`kheti_sathi/tools/safety.py`**: Blocks numeric chemical doses and unapproved chemical recommendations not listed in `data/approved_chemicals.csv`, replacing or appending the local agriculture office referral (`SAFE_REPLY`).
- **`kheti_sathi/tools/model_comparison.py`**: Calls the Gemini REST API (with optional Google Search grounding and citation deduplication) and local Ollama `/api/chat` concurrently via `httpx.AsyncClient`.

### 4. WhatsApp Channel & Alerts (`kheti_sathi/whatsapp/`)
- **`kheti_sathi/whatsapp/routes.py`**: Implements Meta webhook verification (`GET /webhook`), incoming text parsing (`POST /webhook`), and the multi-step onboarding flow (`district, crop` -> `yes` -> `add_optin`).
- **`kheti_sathi/whatsapp/client.py`**: Loads and validates WhatsApp environment variables (`load_config`) and sends opted-in, safety-checked text and template messages over Meta Graph API `v23.0`.
- **`kheti_sathi/whatsapp/optin_store.py`**: Manages E.164 phone validation and farmer opt-in/opt-out records in `data/whatsapp_farmers.sqlite3`.
- **`kheti_sathi/whatsapp/alerts.py`**: Formats weather and historical market snapshots per opted-in farmer, runs `check_reply`, sends `kheti_morning_alert` templates, schedules the daily APScheduler cron job, and acts as the CLI entrypoint (`python -m kheti_sathi.whatsapp.alerts`).
