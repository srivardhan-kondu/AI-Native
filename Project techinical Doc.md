# CodeGen Pipeline — v1

> Jira-triggered, LangGraph-orchestrated AI code generation pipeline.
> Upload a `spec.md` to a Jira ticket → AI generates code, tests, fixes failures, opens a GitHub PR → human reviews → merged → Jira closed.

---

## Architecture

```
Jira ticket (spec.md + CODE-GEN label)
        ↓
webhook-server.py  (FastAPI)
        ↓
LangGraph pipeline
  ├── Agent 1: fetch_from_jira   → downloads spec.md
  ├── Agent 2: parse_spec        → OpenAI (gpt-4o) extracts structure
  ├── Agent 3: generate_code     → writes files → Windsurf
  ├── Agent 4: generate_tests    → writes tests → Windsurf
  ├── Agent 5: run_tests         → pytest/jest
  ├── Agent 6: fix_code          → self-healing (max 3 retries)
  ├── Agent 7: push_github       → git commit + PR
  └── Agent 8: notify_jira       → comment + Done + Slack
```

---

## Prerequisites

| Requirement | Where to get |
|---|---|
| Python ≥ 3.11 | python.org |
| OpenAI API key | platform.openai.com |
| Jira Cloud account | atlassian.com |
| GitHub account + token | github.com/settings/tokens |
| GitHub CLI (`gh`) | cli.github.com |
| ngrok (local dev) | ngrok.com |
| Slack app token (optional) | api.slack.com |

---

## Setup

### 1. Clone and install

```bash
git clone https://github.com/yourorg/codegen-pipeline.git
cd codegen-pipeline
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env with your actual keys
```

### 3. Set up Jira webhook

```bash
# Start ngrok to expose local server
ngrok http 3001

# Register webhook in Jira:
# Settings → System → Webhooks → Create
# URL: https://your-ngrok-url.ngrok.io/webhook/jira
# Events: Issue → updated
```

### 4. Authenticate GitHub CLI

```bash
gh auth login
```

### 5. Open workspace in Windsurf

```bash
# Open the workspace folder in Windsurf so you can watch files appear live
code ./workspace   # or open in Windsurf
```

---

## Running

### Start the webhook server

```bash
python webhook-server.py
```

Output:
```
=======================================================
  CodeGen Pipeline — Webhook Server
  Trigger label : CODE-GEN
  Port          : 3001
=======================================================
```

### Trigger the pipeline

1. Create a Jira ticket in your project
2. Attach a `spec.md` file (see spec format below)
3. Add the label `CODE-GEN`
4. Watch the terminal — pipeline starts automatically

### Watch in Windsurf

Open `./workspace/` in Windsurf. Files appear as each agent writes them.

---

## Spec Format (`spec.md`)

```markdown
# Feature: User Authentication Service

## Stack
Python / FastAPI

## Features
- POST /auth/register — create new user with email + hashed password
- POST /auth/login — return JWT token on valid credentials
- GET /auth/me — return current user (JWT required)

## Files
- main.py — FastAPI app entry point
- routes/auth.py — auth endpoints
- models/user.py — User model
- utils/jwt.py — JWT encode/decode helpers
- utils/hash.py — bcrypt password helpers

## Dependencies
fastapi, pydantic, python-jose, passlib, sqlalchemy

## Notes
- Use SQLite for v1
- JWT expiry: 24 hours
- Passwords: bcrypt rounds=12
```

---

## Project Structure

```
codegen-pipeline/
├── webhook-server.py          # FastAPI webhook receiver
├── pipeline/
│   ├── __init__.py
│   ├── state.py               # PipelineState TypedDict
│   └── graph.py               # LangGraph StateGraph
├── nodes/
│   ├── __init__.py
│   ├── fetch_jira.py          # Agent 1 — download spec.md
│   ├── parse_spec.py          # Agent 2 — extract structure
│   ├── generate_code.py       # Agent 3 — write code files
│   ├── generate_tests.py      # Agent 4 — write test files
│   ├── run_tests.py           # Agent 5 — run pytest/jest
│   ├── fix_code.py            # Agent 6 — self-heal
│   ├── push_github.py         # Agent 7 — git + PR
│   └── notify_jira.py         # Agent 8 — comment + Slack
├── memory/
│   ├── __init__.py
│   └── indexer.py             # codebase memory (v2)
├── dashboard/
│   └── app.py                 # Streamlit UI (v2)
├── workspace/                 # generated files appear here
├── .env.example
├── requirements.txt
└── README.md
```

---

## Onboarding a Client (Memory Index — v2)

```bash
python -m memory.indexer --repo /path/to/client/repo --client-id PROJ
```

---

## Dashboard (v2)

```bash
streamlit run dashboard/app.py
```

---

## Roadmap

| Version | Features |
|---|---|
| v1 (now) | 8-node pipeline, Jira trigger, Windsurf, GitHub PR, Slack |
| v2 | Codebase memory + client dashboard + multi-repo |
| v3 | Validate: SAST + spec conformance + human gate |
| v4 | Deploy: feature flags + canary rollout |
| v5 | Measure: production monitoring + loop |

---

## Troubleshooting

**Webhook not firing**
- Check ngrok is running: `ngrok http 3001`
- Check Jira webhook URL matches ngrok URL
- Check label is exactly `CODE-GEN` (case-sensitive)
- Test manually: `curl -X POST http://localhost:3001/health`

**No .md attachment found**
- Ensure file ends with `.md`
- Ensure file is attached to the ticket (not just linked)

**Tests fail to run**
- Ensure `pytest` is installed in the workspace virtualenv
- Check `WORKSPACE_PATH` is set correctly in `.env`

**GitHub push fails**
- Ensure `gh auth login` was completed
- Ensure `GITHUB_REPO` is set to `org/repo` format
- Ensure `GITHUB_TOKEN` has `repo` scope
