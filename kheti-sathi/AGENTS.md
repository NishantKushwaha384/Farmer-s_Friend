# Kheti Sathi Agent Instructions

## Project rules
- Use Python 3.11+ and add type hints to every function.
- Add a docstring to every tool.
- Keep secrets only in `.env`. Never print, log, or commit a key.
- Keep `.env` and `.venv` out of source control.
- Tools must return readable error dictionaries on failure and must never crash the agent or scheduler.
- Resolve file paths relative to `Path(__file__)`, never from the working directory.
- Keep functions small and add focused tests for each tool.
- Record work and assumptions in `docs/AI_CHANGES_LOG.md`.
- Never invent pesticide names, chemical doses, weather values, or market prices.
- Chemical or serious crop-loss replies must direct the farmer to the local agriculture office.
