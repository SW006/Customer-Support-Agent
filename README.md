# SupportOps AI: NovaCart Customer Support Agent

An agent that verifies customers, answers from NovaCart's policy/FAQ with citations, looks up orders, creates and updates tickets, and routes every refund, cancellation, return, payment and privacy case to a human for approval. All data is synthetic; nothing real is paid, cancelled or emailed.

## Run (fresh clone, Python 3.10+)
```bash
pip install -r requirements.txt
uvicorn app.main:app --port 8000      # open http://localhost:8000
pytest -q                             # 32 tests (10 public + 17 own + 5 LLM-fallback)
```
No API key or internet is needed. The SQLite file `novacart.db` is created on first start from `data/*.csv` (the CSVs are never modified). The "Reset sandbox data" button in the admin tab restores the original data.
Admin tab key (demo): `novacart-admin`. Override with `ADMIN_KEY=...`.

## LLM setup (optional)
1. Get a free key at https://aistudio.google.com/apikey.
2. `cp .env.example .env` (Windows: `copy .env.example .env`) and set `GEMINI_API_KEY=...`. Never commit `.env` (already in `.gitignore`).
3. Optional local fallback: install Ollama, `ollama pull <small model>`, set `OLLAMA_MODEL=<name>`.
4. Start as usual; `GET /api/health` shows which providers are active. `LLM_PROVIDER=none` forces rule-based only. Model names/limits change, so check ai.google.dev and set `GEMINI_MODEL` if the default is retired.
LLM calls appear in the admin action log as `llm_classify` / `llm_polish` (prompts and keys are not logged). Tests never call a real LLM.

## Architecture (see `docs/architecture.svg`)
Chat UI → `POST /api/chat` → **agent** (`app/agent.py`) → **tools** (`app/tools.py`, `app/kb.py`) → SQLite. The admin dashboard uses separate `/api/admin/*` endpoints protected by an admin key.

* **Agent / reasoning.** A deterministic planner: safety filter (prompt injection) → intent + entity extraction (order ID, email, ticket ID) → session memory for multi-turn flows → policy rules (status, delay, 7/14-day windows computed from the simulation date) → tool calls → reply built only from tool results and cited text. It never invents order data, ETAs, couriers or fees.
* **LLM (optional, free tier).** Off unless configured; the app works fully without it. When on, the LLM only (1) suggests an intent label for messages the rule-based classifier could not place (whitelisted, so a bad answer is ignored; it can never skip verification or approval) and (2) optionally rewords a finished reply (`LLM_POLISH=1`), which is discarded if it adds any number/ID or drops a bold fact. Chain: Gemini → Ollama → rule-based agent; 8 s timeout, 60 s cool-down after a 429, intent results and knowledge searches cached. See *LLM setup* below.
* **Retrieval.** BM25 with light stemming and a small synonym map over 14 policy sections and 30 FAQ items; replies cite `Policy §N` / `FAQ #N`. If the best FAQ says "not specified", the agent says so and escalates instead of guessing.
* **Tools** (each call written to `action_log` and shown in the chat under "Agent actions"): `lookup_order`, `find_tickets`, `create_ticket`, `update_ticket`, `get_ticket`, `search_knowledge`, `find_customer_by_email` (internal).
* **Safeguards live in code, not just prompts.** `lookup_order` returns one identical failure for unknown order and wrong email; `create_ticket` sets priority/status from policy and de-duplicates active tickets; `update_ticket` cannot change status; approval, resolution and order-status changes exist only as admin functions (`admin_decide`, `admin_set_status`) that the agent cannot call. Card-like numbers are stripped before storage; assigned staff are never shown to customers; tool failure → "can't verify right now" + escalation ticket.

## Features vs. brief
Chat UI ✔ · tool-using agent ✔ · RAG with citations ✔ · verified order lookup ✔ · tickets (create/update/dedupe/persist, from TKT-0081) ✔ · human approval ✔ · safe failures ✔ · admin dashboard (filter, status, approve/reject, action log, counters) ✔. Analytics charts: counters only.

## Known limitations
Rule-based language understanding: unusual phrasing may fall back to the FAQ search or an escalation ticket. English only. No photo upload (the agent asks for a description). Not deployed; local run only.

## Not included (must be done by the team)
Demo video (3-5 min), the GitHub push, and optional deployment. Suggested demo script: see `docs/TEST_REPORT.md` scenarios P01, P03, P04, P05, P07, P08 plus the admin approval of a cancellation.
