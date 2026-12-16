# Cost Guard

## $5 Credit Plan

Estimated allocation:

- **Ollama development:** $0. Run local Ollama for routine implementation and debugging.
- **Gemini free tier:** $0-2. Use the Gemini free tier during building and conservative smoke tests.
- **Final evaluations and deployment:** reserve about **$2**.
- **Cloud Run:** reserve about **$1-2** for a short demo period.

## Manual Budget Steps

The following steps require manual action in the Google Cloud Console:

1. **Manual:** Open Billing > Budgets & alerts.
2. **Manual:** Create a budget alert at **$2** of estimated spend.
3. **Manual:** Create a second alert at **$4** of estimated spend.
4. **Manual:** Restrict the Gemini API key by API and application/referrer/IP where available.
5. **Manual:** Check the credit expiry date in Billing > Credits and record it before final evaluations.
6. **Manual:** Set Google Cloud billing export only if needed for longer-term cost tracking.

## Automatic Spending Guardrails

- When spend reaches $2, stop paid Gemini development. `USE_MOCKS=true` only mocks weather; it does not disable market comparisons.
- When spend reaches $4, set `MODEL_MODE=ollama` and remove `GOOGLE_API_KEY` from `.env` to stop Gemini requests, including market comparisons.
- At the credit expiry date, complete all planned Gemini and Cloud Run work before the credits expire.
- Use one Cloud Run instance, 1 GiB memory, and request timeouts to limit cost.

## Code Guardrails

- Keep `USE_MOCKS=true` for mock weather during development; market prices remain the dated CSV snapshot.
- Keep model calls out of unit tests.
- Use cached weather data when live API calls fail.
- Do not start the scheduler or paid model calls in local unit tests.
