# Kheti Sathi

Kheti Sathi is an agentic farming assistant for Nepali farmers. It supports crop diagnosis, weather guidance, Kalimati market-price lookup, WhatsApp onboarding, and scheduled opt-in alerts.

## Safety

Pesticide names, chemical doses, weather values, and prices may come only from tools or local data files. The safety gate blocks dose patterns and unapproved chemical recommendations and redirects serious or chemical cases to the local agriculture office.

## Setup

```powershell
cd kheti-sathi
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
ollama pull qwen2.5:7b
```

Set `GOOGLE_API_KEY` and WhatsApp values in `.env`. `USE_MOCKS=true` enables mock weather only; market prices always come from the dated CSV snapshot.
Gemini uses `GEMINI_MODEL=gemini-3.5-flash-lite` by default.

## Kalimati price data

`data/prices.csv` contains the latest available records per crop from the
[Kaggle Kalimati Tarkari dataset](https://www.kaggle.com/datasets/abnormalbbk/kalimati-tarkari-dataset-updated),
licensed CC0. Its latest market observation is dated 2025-06-29 and the Kaggle
dataset version was updated 2025-06-30. These are historical prices, not live
market quotes. Each response includes the observation date, variants, and units.
Common plurals and names such as eggplant/aubergine and cauliflower are matched
to the corresponding available crop records. A question naming another market
does not receive Kalimati prices; it uses the search-backed comparison path
instead.

For market-price questions, the app sends the same question and price rows to
Gemini and Ollama concurrently and displays both answers with the source date.
Model summaries with conflicting price amounts or unit formatting are withheld.
The comparison does not imply either model has newer market data. Set
`GOOGLE_API_KEY` and run the configured Ollama model to use both providers; any
unavailable provider is reported in the response.

When local tools cannot answer a question, the web and WhatsApp assistants
compare Gemini with Google Search grounding and Ollama. Gemini is selected as
the fresher source-backed answer only when it returns search citations; without
citations, the app shows both answers and says freshness cannot be verified.
Ollama does not perform live web searches. Google Search grounding may incur
Gemini API charges.

Planting- and sowing-calendar questions use this comparison path because the
local data does not contain a crop calendar.
For market and planting-calendar questions, the app compares Gemini and
Ollama answers if Gemini does not return search citations. It clearly labels
freshness as unverified instead of withholding the model responses.

## Run ADK Web

From the project root:

```powershell
adk web
```

Choose `kheti_sathi` in the agent dropdown.

## MCP Inspector

```powershell
npx @modelcontextprotocol/inspector python kheti_sathi/mcp_server/kheti_data.py
```

## Tests

```powershell
python -m pytest -q
```

## Evaluations

```powershell
python evals/run_evals.py --model gemini
python evals/run_evals.py --model ollama
python evals/run_evals.py --compare
```

## WhatsApp and Alerts

```powershell
python main.py
ngrok http 8002
python -m kheti_sathi.whatsapp.alerts
```

See [WhatsApp setup](docs/WHATSAPP_SETUP.md).

## Web Frontend

The dependency-free farmer chat UI is served by the FastAPI app:

```powershell
python main.py
```

Open `http://localhost:8002/`. The chat uses `POST /api/chat`, while `/api/health` reports backend availability.
Quick-help forms ask farmers to enter their own crop and symptoms, crop for prices, or district and activity for weather; no crop or district is preselected.
The sidebar also has a WhatsApp order-request form for a free-text product and quantity. It opens a prefilled message to the seller; it does not check stock, store orders, or collect payment, and delivery is arranged directly. The seller number is set in [frontend/app.js](frontend/app.js).

## Deployment

Build and run with Docker:

```powershell
docker build -t kheti-sathi .
docker run --env-file .env -p 8080:8080 kheti-sathi
```

Deployment to Cloud Run is manual; see [cost guard](docs/COST_GUARD.md). Do not run `deploy/deploy.sh` without first creating and restricting secrets.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Cost guard](docs/COST_GUARD.md)
- [Demo script](docs/DEMO_SCRIPT.md)
- [WhatsApp setup](docs/WHATSAPP_SETUP.md)
- [Evaluation results](evals/results/)
