# AI-Native Code Generation Pipeline — v1 Spec

> Jira-triggered, LangGraph-orchestrated, fully automated code generation pipeline.
> Upload a spec.md to Jira → AI generates code, tests, fixes failures, opens a GitHub PR → human reviews → merged → Jira closed.

---

## What We Are Building (v1)

A fully agentic 8-node LangGraph pipeline where:

1. You create a Jira ticket, attach `spec.md`, add label `CODE-GEN`
2. Jira webhook fires to `webhook-server.py`
3. LangGraph runs 8 agents autonomously:
   - Downloads spec from Jira
   - Parses spec with OpenAI (gpt-4o)
   - Generates code → files appear live in Windsurf
   - Generates tests → test files appear live in Windsurf
   - Runs tests → self-healing fix loop (max 3 retries)
   - Pushes to GitHub → opens PR
   - Posts results back to Jira → ticket → Done
   - Sends Slack alert
4. Human reviews PR (optional gate — pipeline polls every 60s)
5. PR merged → done

---

## Flow

```
You → Jira ticket (spec.md + label CODE-GEN)
         ↓
    Jira webhook
         ↓
  webhook-server.py  →  graph.invoke({"jira_issue_key": key})
         ↓
┌─────────────────────────────────────────────────┐
│              LangGraph Pipeline                 │
│                                                 │
│  Agent 1 — fetch_from_jira                      │
│       ↓  downloads spec.md via Jira API         │
│  Agent 2 — parse_spec                           │
│       ↓  OpenAI (gpt-4o) extracts structure as JSON      │
│  Agent 3 — generate_code  ──────→  Windsurf     │
│       ↓  OpenAI (gpt-4o) writes .py/.js files            │
│  Agent 4 — generate_tests ──────→  Windsurf     │
│       ↓  OpenAI (gpt-4o) writes test files               │
│  Agent 5 — run_tests                            │
│       ↓  pytest/jest via subprocess             │
│   pass? ──── no ──→  Agent 6 — fix_code         │
│       │               ↓ OpenAI (gpt-4o) patches          │
│       │               ↻ loops back (max 3)      │
│      yes                                        │
│       ↓                                         │
│  Agent 7 — push_github                          │
│       ↓  git commit + push + gh pr create       │
│  Agent 8 — notify_jira                          │
│       ↓  post PR + results → ticket → Done      │
└─────────────────────────────────────────────────┘
         ↓
  GitHub PR opened
         ↓
  Human code review (optional — polls every 60s)
         ↓
  Merged to main → Jira Done → Slack alert
```

---

## The 8 Agents

### Agent 1 — `fetch_from_jira`
- Calls `GET /rest/api/3/issue/{key}` → gets attachment list
- Finds the `.md` file → downloads raw content
- Stores in `state["md_content"]`

### Agent 2 — `parse_spec`
- Sends md content to OpenAI (gpt-4o) with structured extraction prompt
- Returns JSON: `{ project_name, stack, test_runner, features, files, dependencies }`
- Stores in `state["parsed_spec"]`

### Agent 3 — `generate_code`
- Calls OpenAI (gpt-4o) with parsed spec + codebase memory context
- Writes every file to `WORKSPACE_PATH/{project_name}/`
- Windsurf watches this folder — files appear live
- Stores filename→content map in `state["generated_files"]`

### Agent 4 — `generate_tests`
- Reads generated code files
- Calls OpenAI (gpt-4o) to write unit + integration tests
- Writes `test_*.py` or `*.test.js` to same workspace
- Stores in `state["test_files"]`

### Agent 5 — `run_tests`
- Runs `python -m pytest` or `npx jest` via `subprocess.run()`
- Captures stdout + stderr
- Sets `state["tests_passed"]` true/false
- Sets `state["test_output"]` for fix agent

### Agent 6 — `fix_code`
- Only called when `tests_passed == False`
- Sends error output + current files to OpenAI (gpt-4o)
- OpenAI identifies root cause and patches files
- Writes fixed files to workspace
- Increments `state["retry_count"]`
- Loops back to Agent 5 (max 3 times)

### Agent 7 — `push_github`
- `git init` (if needed) + `git remote add origin`
- `git checkout -b codegen/{issue_key}`
- `git add . && git commit -m "feat: auto-generated from {issue_key}"`
- `git push -u origin {branch}`
- `gh pr create --title "..." --body "..." --base main`
- Stores PR URL in `state["pr_url"]`

### Agent 8 — `notify_jira`
- Posts comment to Jira ticket:
  ```
  CodeGen complete
  PR: https://github.com/repo/pull/42
  Files: main.py, routes.py, models.py
  Tests: 12 passed, 0 failed
  Retries: 1
  Time: 3m 12s
  ```
- Transitions ticket to Done (auto-discovers transition ID)
- Sends Slack message: PR link + test summary

---

## Pipeline State

```python
from typing import TypedDict, Optional

class PipelineState(TypedDict):
    # input
    jira_issue_key: str        # "PROJ-42"
    run_start_time: float      # unix timestamp

    # stage 2
    md_content: str            # raw markdown from Jira attachment
    parsed_spec: dict          # structured JSON from parse_spec

    # stage 3
    generated_files: dict      # filename → code string
    test_files: dict           # filename → test code string
    test_output: str           # stdout/stderr from test runner
    tests_passed: bool         # pass/fail flag
    retry_count: int           # 0–3

    # stage 4
    pr_url: str                # GitHub PR URL after push
    branch_name: str           # codegen/proj-42

    # output
    error: Optional[str]       # set on hard failure
```

---

## Graph Wiring

```python
from langgraph.graph import StateGraph, END

graph = StateGraph(PipelineState)

# register nodes
graph.add_node("fetch_from_jira",  fetch_from_jira)
graph.add_node("parse_spec",       parse_spec)
graph.add_node("generate_code",    generate_code)
graph.add_node("generate_tests",   generate_tests)
graph.add_node("run_tests",        run_tests)
graph.add_node("fix_code",         fix_code)
graph.add_node("push_github",      push_github)
graph.add_node("notify_jira",      notify_jira)

# linear edges
graph.set_entry_point("fetch_from_jira")
graph.add_edge("fetch_from_jira", "parse_spec")
graph.add_edge("parse_spec",      "generate_code")
graph.add_edge("generate_code",   "generate_tests")
graph.add_edge("generate_tests",  "run_tests")
graph.add_edge("push_github",     "notify_jira")
graph.add_edge("notify_jira",     END)

# self-healing retry loop
graph.add_conditional_edges(
    "run_tests",
    lambda s: "push_github" if (s["tests_passed"] or s["retry_count"] >= 3)
              else "fix_code"
)
graph.add_edge("fix_code", "run_tests")

pipeline = graph.compile()
```

---

## File Structure

```
codegen-pipeline/
├── webhook-server.py          # FastAPI — receives Jira webhook, calls graph.invoke()
├── pipeline/
│   ├── state.py               # PipelineState TypedDict
│   └── graph.py               # StateGraph definition + all edges
├── nodes/
│   ├── fetch_jira.py          # Agent 1
│   ├── parse_spec.py          # Agent 2
│   ├── generate_code.py       # Agent 3
│   ├── generate_tests.py      # Agent 4
│   ├── run_tests.py           # Agent 5
│   ├── fix_code.py            # Agent 6
│   ├── push_github.py         # Agent 7
│   └── notify_jira.py         # Agent 8
├── memory/
│   └── indexer.py             # codebase memory — ChromaDB (v2)
├── dashboard/
│   └── app.py                 # Streamlit run history (v2)
├── .env.example
├── requirements.txt
└── README.md
```

---

## Environment Variables

```env
# LLM
OPENAI_API_KEY=sk-...

# Jira
JIRA_HOST=https://yourcompany.atlassian.net
JIRA_EMAIL=you@company.com
JIRA_TOKEN=ATATT3x...
JIRA_TRIGGER_LABEL=CODE-GEN
JIRA_DONE_TRANSITION_ID=31

# GitHub
GITHUB_TOKEN=ghp_...
GITHUB_REPO=yourorg/yourrepo

# Slack (optional in v1)
SLACK_TOKEN=xoxb-...
SLACK_CHANNEL=#dev-pipeline

# Workspace — Windsurf watches this folder
WORKSPACE_PATH=./workspace

# Webhook server
WEBHOOK_PORT=3001
```

---

## Tech Stack

| Layer | Tool |
|---|---|
| Orchestration | LangGraph (Python) |
| LLM | OpenAI gpt-4o via OpenAI Python SDK |
| Trigger | FastAPI webhook server |
| Jira | Jira REST API v3 |
| Git | GitHub CLI (`gh`) |
| Tests | pytest (Python) / Jest (JS) |
| Notifications | slack_sdk (Python) |
| IDE visibility | Windsurf (open workspace folder) |

---

## v2 Features (next release — not in v1)

- Codebase memory agent (ChromaDB embeddings)
- Client dashboard (Streamlit)
- Multi-repo orchestration
- SAST/DAST validation stage
- Feature flag deploy + canary rollout
- Production monitoring + auto-suggest next spec

---

## Build Order

1. `pipeline/state.py`
2. `nodes/fetch_jira.py`
3. `nodes/parse_spec.py`
4. `nodes/generate_code.py`
5. `nodes/generate_tests.py`
6. `nodes/run_tests.py`
7. `nodes/fix_code.py`
8. `nodes/push_github.py`
9. `nodes/notify_jira.py`
10. `pipeline/graph.py`
11. `webhook-server.py`
12. `memory/indexer.py` (stub for v2)
13. `requirements.txt` + `.env.example` + `README.md`
