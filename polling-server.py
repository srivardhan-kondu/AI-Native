import os
import time
import logging
import requests
import threading
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
log = logging.getLogger(__name__)

TRIGGER_LABEL = os.environ.get("JIRA_TRIGGER_LABEL", "CODE-GEN")
POLL_INTERVAL = int(os.environ.get("POLL_INTERVAL_SECONDS", 15))

# Keep track of issues currently being processed or already processed
# in this session to avoid triggering the pipeline multiple times.
_processed_issues = set()

def _get_jira_auth():
    return {
        "host": os.environ["JIRA_HOST"],
        "auth": (os.environ["JIRA_EMAIL"], os.environ["JIRA_TOKEN"]),
        "headers": {"Accept": "application/json"}
    }

def fetch_pending_issues():
    jira = _get_jira_auth()
    jql = f'labels = "{TRIGGER_LABEL}" AND statusCategory != Done AND updated >= -1d'
    
    try:
        resp = requests.get(
            f"{jira['host']}/rest/api/3/search/jql",
            auth=jira["auth"],
            headers=jira["headers"],
            params={"jql": jql, "fields": "key,status"}
        )
        resp.raise_for_status()
        return resp.json().get("issues", [])
    except Exception as e:
        log.error(f"[poller] Failed to query Jira: {e}")
        return []

def _run_pipeline(issue_key: str):
    """Runs the pipeline for the given issue key."""
    from pipeline.graph import pipeline

    log.info(f"[pipeline] Starting for {issue_key}")
    try:
        initial_state = {
            "jira_issue_key":  issue_key,
            "run_start_time":  time.time(),
            "md_content":      "",
            "parsed_spec":     {},
            "generated_files": {},
            "test_files":      {},
            "test_output":     "",
            "tests_passed":    False,
            "retry_count":     0,
            "pr_url":          "",
            "branch_name":     f"codegen/{issue_key.lower()}",
            "error":           None,
        }
        result = pipeline.invoke(initial_state)
        log.info(f"[pipeline] Completed for {issue_key} — PR: {result.get('pr_url', 'N/A')}")
    except Exception as e:
        log.error(f"[pipeline] FAILED for {issue_key}: {e}", exc_info=True)
    finally:
        # Note: We do NOT remove from _processed_issues. 
        # If it failed, we don't want an infinite loop of retries.
        # If it succeeded, its status is now Done, so JQL won't return it anyway,
        # but keeping it in the set is safer.
        pass

def poll_jira():
    log.info("=" * 55)
    log.info("  CodeGen Pipeline — Polling Server")
    log.info(f"  Trigger label : {TRIGGER_LABEL}")
    log.info(f"  Poll interval : {POLL_INTERVAL} seconds")
    log.info("=" * 55)

    while True:
        issues = fetch_pending_issues()
        
        for issue in issues:
            key = issue["key"]
            if key not in _processed_issues:
                log.info(f"[poller] Found new issue to process: {key}")
                _processed_issues.add(key)
                
                # Run pipeline in a background thread to allow polling to continue
                thread = threading.Thread(target=_run_pipeline, args=(key,))
                thread.start()
        
        time.sleep(POLL_INTERVAL)

if __name__ == "__main__":
    try:
        poll_jira()
    except KeyboardInterrupt:
        log.info("\n>>> Shutting down poller...")
