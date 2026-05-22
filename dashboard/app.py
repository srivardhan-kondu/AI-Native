"""
Client Dashboard — v1 stub, full implementation in v2.
Run: streamlit run dashboard/app.py

Shows per-client pipeline run history:
- Run date/time
- Jira ticket + PR link
- Test results
- Files generated
- Time taken
- Pass/fail status
"""

import os
import json
import sqlite3
from pathlib import Path
from datetime import datetime

try:
    import streamlit as st
    STREAMLIT_AVAILABLE = True
except ImportError:
    STREAMLIT_AVAILABLE = False

DB_PATH = os.environ.get("DASHBOARD_DB", "./pipeline_runs.db")


def init_db():
    """Create runs table if it doesn't exist."""
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS runs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            jira_key      TEXT NOT NULL,
            project_name  TEXT,
            stack         TEXT,
            pr_url        TEXT,
            tests_passed  INTEGER,
            retry_count   INTEGER,
            files_count   INTEGER,
            duration_secs REAL,
            status        TEXT,
            created_at    TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.commit()
    conn.close()


def log_run(state: dict):
    """
    Called at the end of each pipeline run to persist results.
    Import and call this from notify_jira.py to enable dashboard.
    """
    init_db()
    spec = state.get("parsed_spec", {})

    import time
    duration = time.time() - state.get("run_start_time", time.time())

    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        INSERT INTO runs
          (jira_key, project_name, stack, pr_url, tests_passed,
           retry_count, files_count, duration_secs, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        state.get("jira_issue_key", ""),
        spec.get("project_name", ""),
        spec.get("stack", ""),
        state.get("pr_url", ""),
        1 if state.get("tests_passed") else 0,
        state.get("retry_count", 0),
        len(state.get("generated_files", {})),
        round(duration, 1),
        "success" if state.get("pr_url") else "failed",
    ))
    conn.commit()
    conn.close()


def get_runs(limit: int = 50) -> list[dict]:
    init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


if STREAMLIT_AVAILABLE:
    st.set_page_config(
        page_title="CodeGen Pipeline — Dashboard",
        page_icon=":robot_face:",
        layout="wide",
    )

    st.title("CodeGen Pipeline — Run History")
    st.caption("v1 dashboard — live run logs")

    runs = get_runs()

    if not runs:
        st.info("No runs yet. Trigger the pipeline by labelling a Jira ticket CODE-GEN.")
    else:
        # summary metrics
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Total runs",    len(runs))
        col2.metric("Success rate",  f"{sum(1 for r in runs if r['status']=='success') / len(runs) * 100:.0f}%")
        col3.metric("Avg time",      f"{sum(r['duration_secs'] or 0 for r in runs) / len(runs):.0f}s")
        col4.metric("Avg retries",   f"{sum(r['retry_count'] or 0 for r in runs) / len(runs):.1f}")

        st.divider()

        # runs table
        for r in runs:
            status_icon = "✅" if r["status"] == "success" else "❌"
            with st.expander(f"{status_icon} {r['jira_key']} — {r['project_name']} ({r['created_at']})"):
                c1, c2, c3 = st.columns(3)
                c1.write(f"**Stack**: {r['stack']}")
                c2.write(f"**Files**: {r['files_count']}")
                c3.write(f"**Time**: {r['duration_secs']}s")
                c1.write(f"**Tests passed**: {'Yes' if r['tests_passed'] else 'No'}")
                c2.write(f"**Retries**: {r['retry_count']}")
                if r["pr_url"]:
                    st.markdown(f"**PR**: [{r['pr_url']}]({r['pr_url']})")
else:
    print("Streamlit not installed. Run: pip install streamlit")
    print("Then: streamlit run dashboard/app.py")
