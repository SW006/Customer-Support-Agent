# Models, tools, libraries
* **Runtime LLM (optional):** Google Gemini free tier (default `gemini-2.5-flash`, set via `GEMINI_MODEL`) with an optional local Ollama model as fallback; used only for intent suggestion and optional reply rewording. With no key the agent runs rule-based only. Retrieval is BM25 implemented in `app/kb.py` (no external model).
* **Python libraries:** FastAPI, Uvicorn, Pydantic (via FastAPI), SQLite (stdlib), pytest, httpx; Playwright was used only to capture screenshots.
* **Frontend:** plain HTML/CSS/JS, no framework.
* **Supplied by organizer:** CSV data, policy manual, FAQ, public test cases (`data/`, `docs/NOVACART_*.md`, `tests/public_test_cases.json`). The optional starter API was not reused.
* **AI-generated code:** the whole codebase (agent, tools, retrieval, API, UI, tests, docs) was generated with Anthropic's Claude (Claude Sonnet 5.5) and then run and tested. Reviewers should be told this in the submission form.
