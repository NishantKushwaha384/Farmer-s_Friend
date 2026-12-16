# Kheti Sathi

**Kheti Sathi** (roughly, “Farmer’s Friend”) is an AI-assisted farming support
project designed for farmers in Nepal. It brings crop-symptom guidance,
district-based weather information, Kalimati market-price context, and
opt-in WhatsApp alerts together behind a conversational interface.

The project is built to make practical information easier to reach while being
transparent about where that information comes from. It uses local datasets for
crop guidance and historical prices, an external weather service for forecasts,
and language models to understand questions and explain results. It does not
present historical prices as live quotes, and its safety checks direct chemical
and serious-loss questions to a local agriculture office by appending a
referral.

## What it can do

### Crop symptom guidance

Farmers can ask about crop problems in natural language. The assistant routes
symptom questions to a diagnosis specialist, which looks up matching records in
the local crop guide and returns the available information. The current guide
covers tomato and potato symptoms; it is a small reference dataset, not a
general-purpose plant disease diagnostic service. When the local guide has no
match, the assistant should say so rather than invent a diagnosis and recommend
contacting a local agriculture office.

### Weather-aware farming guidance

The weather specialist can answer questions about activities such as spraying
or harvesting after it knows the farmer’s district. District names and
approximate coordinates come from `kheti-sathi/data/districts.csv`. In live
mode, the service requests the next 24 hours of precipitation probability and
temperature from Open-Meteo. If that request fails, it can use a previously
cached forecast and mark the result as potentially outdated.

Weather is set to mock mode by default for local development. In that mode the
service returns sample values; these are **not a real forecast**. Set
`USE_MOCKS=false` when configuring the application for live weather requests.

### Kalimati market-price information

The assistant can look up crop prices from the project’s local Kalimati data
snapshot. The data file contains records last observed on **2025-06-29**; these
are historical values, not current market quotations. Replies are expected to
identify the observation date, crop variants, and units rather than imply that
the prices are live.

For market questions, the application gives the same price context to Gemini
and Ollama and compares their responses. If amounts or unit formatting conflict,
the questionable summaries are withheld. A question about another market, or
one that cannot be answered from the local data, follows a search-backed
comparison path when configured. Google Search grounding may incur Gemini API
charges, and the comparison does not guarantee that either model has the
newest information.

### Web chat and farmer-oriented shortcuts

The dependency-free web interface provides a chat experience and guided
quick-help forms for crop symptoms, prices, and weather. It communicates with
the FastAPI backend, which exposes `POST /api/chat` and `GET /api/health`.
Conversation history is stored in the browser’s local storage.

The interface also includes a WhatsApp order-request shortcut that opens a
prefilled message to the configured seller. It is only a way to start a
conversation: it does not check stock, store orders, process payments, or
arrange delivery.

### WhatsApp onboarding and opt-in alerts

The WhatsApp integration supports Meta webhook verification, incoming messages,
and an onboarding flow for farmers who choose to receive alerts. Opt-in records
are stored locally in SQLite. A scheduled morning alert can include weather and
historical market information for opted-in farmers and send messages through
the Meta Graph API.

WhatsApp delivery requires a correctly configured Meta application, webhook,
credentials, and any required message templates. Follow
[the WhatsApp setup guide](kheti-sathi/docs/WHATSAPP_SETUP.md) before enabling
the integration.

## How a request is handled

The web UI and WhatsApp webhook send questions to the FastAPI application.
Chat orchestration either routes a request to an agent with the relevant local
tool or sends it through the model-comparison path when the local data is
insufficient or a search-backed answer is appropriate.

```text
Farmer
  ├── Browser chat ───────────────────┐
  └── WhatsApp webhook ───────────────┤
                                      v
                            FastAPI application
                                      |
                              Chat orchestration
                     ┌────────────────┼────────────────┐
                     v                v                v
                 Diagnosis          Market           Weather
                     |                |                |
                 Crop guide      Kalimati CSV   Open-Meteo / cache
                     └────────────────┼────────────────┘
                                      v
                          Response safety checks
                                      |
                         Web, WhatsApp, or ADK UI
```

The agent setup uses Google Agent Development Kit (ADK) with a root router and
specialists for diagnosis, market information, and weather. Crop and market
lookups are exposed through a local Model Context Protocol (MCP) server. Gemini
is the default model provider; Ollama can be selected as an alternative and is
also used in the market and information-gap comparison flow.

## Safety and information quality

- **Chemical advice has a safety check.** Responses are checked for chemical
  references, dose-like quantities, unapproved chemical recommendations, and
  serious crop-loss language. When triggered, the check appends a referral to
  the local agriculture office; it is an additional safeguard, not a guarantee
  that unsafe advice is removed or replaced with expert guidance. The
  approved-chemical register is currently header-only and does not establish a
  catalog of approved products.
- **Local records are the source of truth for supported lookups.** Crop advice
  and Kalimati price context are looked up from project data, rather than
  asking a model to make up missing values.
- **Forecast conditions are labeled.** Weather responses distinguish mock,
  live, and cached results; cached results carry an outdated-data warning.
- **Prices are date-stamped.** The Kalimati file is a historical snapshot, not
  a live price feed.
- **The assistant is not a substitute for an expert.** Dataset coverage is
  limited, weather coordinates are approximate, and language-model responses
  can be incomplete or incorrect. For urgent, unfamiliar, or high-impact crop
  problems, consult a local agriculture professional.

## Technology

- **Backend:** Python, FastAPI, and Uvicorn
- **Agents and model integrations:** Google ADK, Gemini, and LiteLLM/Ollama
- **Tool integration:** FastMCP over stdio
- **Weather:** Open-Meteo, with a local cache fallback
- **WhatsApp:** Meta Graph API, webhook routes, SQLite opt-in storage, and
  APScheduler
- **Frontend:** static HTML, CSS, and JavaScript; no frontend package install
  is required
- **Testing:** pytest and pytest-asyncio
- **Container:** Docker image based on Python 3.11

## Run locally

The commands below use PowerShell and assume Python 3.11 or a compatible
supported version is installed.

```powershell
cd .\kheti-sathi
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create a local `.env` file and configure the provider credentials and settings
needed for the features you intend to use. For Gemini, provide
`GOOGLE_API_KEY`; WhatsApp-specific settings are documented in the
[WhatsApp setup guide](kheti-sathi/docs/WHATSAPP_SETUP.md). Do not commit `.env`
or share its contents. To use real weather rather than development samples,
set `USE_MOCKS=false`.

By default, the agent uses Gemini. To use a locally running Ollama service,
configure `MODEL_MODE=ollama`, set the desired `OLLAMA_MODEL` if it differs from
the default, and make sure Ollama is running with that model available.

Start the web application and frontend:

```powershell
python main.py
```

Then open [http://localhost:8002/](http://localhost:8002/). The server uses
port `8002` by default; the `PORT` environment variable can override it.

Other useful commands, run from the `kheti-sathi` project directory:

```powershell
# Run the Google ADK development interface
adk web

# Run the MCP data server in the Inspector
npx @modelcontextprotocol/inspector python kheti_sathi/mcp_server/kheti_data.py

# Run the WhatsApp alert command
python -m kheti_sathi.whatsapp.alerts

# Run the automated tests
python -m pytest -q

# Run model evaluations (requires the selected model service/configuration)
python evals/run_evals.py --model gemini
python evals/run_evals.py --model ollama
python evals/run_evals.py --compare
```

The unit and integration tests are designed to exercise application behavior
without requiring live model calls. The evaluation commands are separate and
may contact configured model services.

## Container deployment

Build and run the Docker image from the project directory:

```powershell
docker build -t kheti-sathi .
docker run --env-file .env -p 8080:8080 kheti-sathi
```

Cloud Run deployment is manual. Review the
[cost guardrails](kheti-sathi/docs/COST_GUARD.md) and configure and restrict
secrets before deploying; do not run the deployment script without those
precautions.

## Repository layout

```text
Farmer-s_Friend/
├── README.md                         # This project overview
└── kheti-sathi/
    ├── main.py                       # FastAPI/Uvicorn entry point
    ├── kheti_sathi/
    │   ├── agent.py                  # Root agent and farming specialists
    │   ├── chat_service.py            # Chat routing and model comparison
    │   ├── mcp_server/               # Local crop and price tools
    │   ├── tools/                    # Weather, safety, model comparison
    │   ├── web/                      # FastAPI application
    │   └── whatsapp/                 # Webhook, opt-in, client, alerts
    ├── frontend/                     # Browser chat interface
    ├── data/                         # Crop, district, chemical, and price CSVs
    ├── tests/                        # Automated tests
    ├── evals/                        # Model evaluation cases and runner
    ├── docs/                         # Architecture and operations guides
    └── deploy/                       # Manual deployment helper
```

## Project documentation

- [Project setup and usage](kheti-sathi/README.md)
- [Architecture overview](kheti-sathi/docs/ARCHITECTURE.md)
- [File architecture](kheti-sathi/FILE_ARCHITECTURE.md)
- [WhatsApp setup](kheti-sathi/docs/WHATSAPP_SETUP.md)
- [Cloud and API cost guardrails](kheti-sathi/docs/COST_GUARD.md)
- [Demo walkthrough](kheti-sathi/docs/DEMO_SCRIPT.md)
- [Evaluation cases and results](kheti-sathi/evals/)
