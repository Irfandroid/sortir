# Sortir

[![CI](https://github.com/Irfandroid/sortir/actions/workflows/ci.yml/badge.svg)](https://github.com/Irfandroid/sortir/actions/workflows/ci.yml)

**AI lead triage with human approval.** Sortir turns an unstructured inbound lead into a reviewed next action: it extracts the commercial facts, scores fit with deterministic rules, routes the lead, drafts a reply, and records the human decision.

![Sortir inbox](docs/inbox.png)

This is a working local demo, not an autonomous SDR. The model reads and drafts. A person approves.

## Why the boundary matters

Most lead tools optimise for sending faster. Sortir optimises for deciding better:

- The model returns a fixed JSON schema; malformed or unverifiable output is rejected and retried, not shown.
- Every evidence quote is checked as an exact substring of the original message.
- A deterministic score and routing rule sit between the model and the queue.
- Instruction-like text in a lead is flagged and sent to manual review.
- No reply sends from the app. Approve records the decision and writes an audit event.

![Lead review](docs/review.png)

## What it does

- **Inbox** — ranked queue with source, intent, priority, routing owner, and age.
- **Model read** — intent, budget signal, timeline, urgency, requested service, summary, confidence, and verified quotes.
- **Signal score** — explicit weights for intent, budget, timeline, urgency, company, confidence, and quote coverage.
- **Routing** — enterprise, SMB, support, spam, or manual review.
- **Reply draft** — generated from the lead and analysis, editable, validated for placeholders and unverifiable promises.
- **Human decision** — approve, reject, or mark spam. Every action lands in the audit trail.
- **Intake** — add a synthetic lead from the UI or `POST /api/leads`.
- **Method panel** — the scoring and routing rules are visible in the product, not hidden in a prompt.

![Approval stamp](docs/approval.png)

## Quick start

Python 3.11+.

```powershell
cd 02-ai/sortir
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Put GEMINI_API_KEY in .env, or set LLM_PROVIDER=ollama.
python -m uvicorn app.main:app --port 8010
```

Open <http://127.0.0.1:8010>.

The first start creates `data/sortir.db` and seeds eight synthetic leads. They are labelled demo data in the footer. The demo database can be reset by deleting the file and restarting.

### Providers

`LLM_PROVIDER` selects one of:

- `gemini` — Gemini API, default model `gemini-3.5-flash-lite`. Needs `GEMINI_API_KEY`.
- `ollama` — local Ollama at `OLLAMA_BASE_URL`, default `qwen2.5:0.5b`. Smaller models may fail the draft quality gate; the UI reports it rather than inventing a reply.
- `mock` — deterministic test provider, used by the test suite, not a useful UI mode.

No key ever reaches the browser. The server calls the provider and returns only the validated result.

## How triage works

1. The lead is wrapped as untrusted data and sent to the model with a strict JSON contract.
2. The response is validated against the schema. Evidence quotes are matched against the original message. A bad reply gets one repair attempt.
3. Deterministic scoring adds points for intent, budget, timeline, urgency, company evidence, confidence, and multiple verified quotes. Injection patterns subtract points and force review.
4. Routing and priority are computed from the score and intent, not chosen by the model.
5. A reply is generated only after analysis. It is validated for placeholders, promises, length, and exactly one question.
6. A human approves, rejects, or marks spam. The decision and every prior step are stored in SQLite.

Scoring and routing live in [`app/scoring.py`](app/scoring.py); the prompt boundary lives in [`app/prompts.py`](app/prompts.py).

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Provider and configuration status |
| `GET` | `/api/leads?status=open&q=` | Queue listing |
| `GET` | `/api/leads/{id}` | Lead, analysis, draft, and audit trail |
| `POST` | `/api/leads` | Add a lead |
| `POST` | `/api/leads/{id}/analyze` | Run extraction + deterministic triage |
| `POST` | `/api/leads/{id}/draft` | Generate a reply draft |
| `PATCH` | `/api/leads/{id}/draft` | Save an edited draft |
| `POST` | `/api/leads/{id}/decision` | `approve`, `reject`, or `spam` |
| `GET` | `/api/stats` | Queue counts and median response time |

## Tests

```powershell
python -m pytest -q
python -m ruff check .
```

The suite covers scoring edge cases, evidence verification, draft validation, prompt-injection detection, intake validation, the analyse → draft → approve flow, approval without a draft, invalid model output, and the HTTP surface. It does not call a live model; `MockLLM` supplies controlled responses.

## Layout

```
app/
  main.py          FastAPI routes and app factory
  db.py            SQLite schema, seed data, connection
  models.py        JSON contracts, evidence/draft validation
  scoring.py       deterministic score, priority, route
  prompts.py       model instructions and untrusted-data boundary
  llm.py           Gemini, Ollama, and mock providers
  service.py       analyse, draft, decide, audit
  templates/       Jinja shell for the workspace
  static/          vanilla ES modules, CSS, self-hosted fonts
tests/             pytest suite
docs/              screenshots from the running app
```

## Limitations

- Single-user demo; no authentication, tenants, or roles.
- Approve does not send email or write to a CRM. It records the decision locally.
- Seed leads are synthetic. Do not paste real customer data into this build.
- Provider latency and quota are external boundaries; failures stay visible in the UI.
- The score is a triage aid, not a prediction of revenue or a substitute for a rep's judgment.

## Design notes

The interface is an Operate surface built around a dispatch desk: a ranked queue, a routing slip, verified evidence, and a stamp for the human decision. It uses self-hosted Familjen Grotesk and Public Sans, a warm paper ground with a deep green rail, and orange reserved for action and priority. The analysis scan and approval stamp are the only non-essential motion; both respect `prefers-reduced-motion`.

## License

MIT.
