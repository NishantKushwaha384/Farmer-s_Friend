# Architecture

```text
Farmer
  | Web UI (frontend/) or WhatsApp (/webhook)
  v
FastAPI App (kheti_sathi/web/app.py)
  |-- WhatsApp routes (kheti_sathi/whatsapp/routes.py) --> optin_store.py / client.py
  `-- Chat orchestration (kheti_sathi/chat_service.py)
        |-- Market & gap routing --> model_comparison.py (Gemini + Ollama concurrently)
        `-- Root Agent: kheti_sathi (kheti_sathi/agent.py)
              |-- Diagnosis Agent --> lookup_crop_problem --> MCP server kheti_data.py --> crop_guide.csv
              |-- Market Agent    --> get_market_price    --> MCP server kheti_data.py --> prices.csv
              `-- Weather Agent   --> get_weather         --> districts.csv --> Open-Meteo / weather_cache.json

Final model response
  --> safety gate (kheti_sathi/tools/safety.py + approved_chemicals.csv)
  --> WhatsApp client / Web chat / ADK web

Agent Gemini path: GOOGLE_API_KEY --> GEMINI_MODEL (default gemini-3.5-flash-lite)
Agent Ollama path: OLLAMA_API_BASE --> LiteLlm --> qwen2.5:7b
Market/gap comparison: Gemini REST API + Ollama /api/chat, concurrently

Morning alerts: kheti_sathi/whatsapp/alerts.py --> SQLite opt-in store --> APScheduler --> Meta Graph API
```

The MCP server exposes crop and price tools over stdio. Market-price chat requests use the same dated CSV rows as context for Gemini and Ollama, then show both answers and the source timestamp. The price file is a historical snapshot, not a live feed. Agent routing selects a specialist for other requests, but the safety gate always processes the final text.
