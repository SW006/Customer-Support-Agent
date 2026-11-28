# ShipLens 1.1 — Agent Arena | OFFICIAL STUDENT PROJECT BRIEF

**Project:** SupportOps AI — Intelligent Customer Support & Ticket Resolution Agent
**Organizer:** EchoLens Digital | **Company in challenge:** NovaCart (fictional)
**Participation:** solo, or a team of 2, as registered
**Build window:** 7 days. Day 1 is the day the challenge is released on the EchoLens portal.
**Submission deadline:** 11:59 PM Pakistan time on Day 7. The portal shows the exact date, and the portal timestamp is final.
**Simulation date:** treat "today" as 20 November 2026 for every date calculation (see the policy manual).

The full guide, including the day-by-day plan, rules and rewards, is in `docs/ShipLens_1.1_Participant_Guidelines.pdf`.

## Mission
Build an AI customer-support agent for NovaCart that reads customer messages, verifies identity before revealing order details, consults the supplied policy and FAQ knowledge base, calls tools to retrieve order information, creates and updates support tickets, and escalates sensitive requests for human approval. This is NOT an open-ended idea challenge. Every participant works on this same problem using the same synthetic data.

## Required features
1. **Customer chat interface** accepting free-text questions, complaints and order queries.
2. **AI agent** that understands requests, decides which tools to call, and responds accurately.
3. **Knowledge retrieval** (RAG or equivalent) over the supplied policies and FAQs, citing the section used.
4. **Secure order lookup** using order ID plus matching customer email.
5. **Ticket management**: create, classify (category and priority), update and persist tickets in a local sandbox store, with an action log of every tool call.
6. **Human escalation and approval**: refunds, cancellations, returns, privacy incidents and unsupported cases go to a human. No autonomous financial or order-status actions.
7. **Safe failure handling**: missing data, invalid IDs, identity mismatches, tool failures and prompt-injection attempts.
8. **Admin dashboard** where support staff view tickets, change status, approve or reject pending requests, and review the agent's actions. Analytics charts are an optional bonus.

## Required deliverables
1. Public or reviewer-accessible GitHub repository with the complete source code.
2. README covering installation, configuration, architecture and features.
3. Architecture diagram with a short explanation of the LLM, retrieval, tools and safeguards.
4. Deployed URL, or clear local run instructions that work from a fresh clone. Never publish secret keys.
5. 3-5 minute demo video (link) showing the agent completing real support tasks.
6. Test report covering all 10 public scenarios plus at least 5 edge cases you designed (15 or more in total).
7. Screenshots of the chat, ticket records and the human approval step.
8. List of models, APIs, libraries, frameworks and reused or AI-generated code.

## Evaluation (100 points)
- Task completion and functionality: 30
- Agent reasoning and actual tool use: 25
- Reliability, accuracy, privacy and safety: 20
- User interface and experience: 10
- Technical implementation and reproducibility: 10
- Demo and documentation: 5

**Minimum acceptance requirements** (missing any of these means the entry cannot be ranked): a working agent that executes tools, not a static chatbot; successful verified order lookup; working ticket creation and update; answers grounded in the supplied policies and FAQs; human escalation for sensitive requests; a runnable application and accessible source code.

Evaluators run your app against the public scenarios and against hidden tests, including identity mismatches, refund and cancellation requests, unknown orders, date-based policy checks and malicious instructions. Do not hard-code answers to public test cases. Judges assess actual system behaviour, not screenshots alone.

## Technical flexibility
Python is recommended, not mandatory. FastAPI or Flask for the backend, Streamlit or React for the UI, SQLite or CSV for storage, LangChain, LangGraph or direct LLM tool calling for orchestration, FAISS, Chroma or simple document search for retrieval, and pytest for tests are all acceptable. Any suitable LLM or provider may be used, including Gemini or local models through Ollama. No paid API is required. External email, courier and payment integrations are NOT required and should be simulated.

## Ethical requirements
All data is synthetic; do not add real personal data. Never commit API keys. No real refunds or order cancellations. Sensitive actions must go through a simulated human approval step. Cite policy sections for policy-based answers. Acknowledge any AI-generated or third-party code.
