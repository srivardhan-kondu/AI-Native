import os
import time
import requests
from pipeline.state import PipelineState


SLACK_TOKEN   = os.environ.get("SLACK_TOKEN", "")
SLACK_CHANNEL = os.environ.get("SLACK_CHANNEL", "#dev-pipeline")


def _get_jira_auth():
    """Returns Jira connection details — deferred to call time so dotenv loads first."""
    return {
        "host":    os.environ["JIRA_HOST"],
        "auth":    (os.environ["JIRA_EMAIL"], os.environ["JIRA_TOKEN"]),
        "headers": {"Accept": "application/json", "Content-Type": "application/json"},
        "done_id": os.environ.get("JIRA_DONE_TRANSITION_ID", "31"),
    }


def _post_jira_comment(issue_key: str, body: str):
    jira = _get_jira_auth()
    resp = requests.post(
        f"{jira['host']}/rest/api/3/issue/{issue_key}/comment",
        auth=jira["auth"],
        headers=jira["headers"],
        json={
            "body": {
                "type": "doc",
                "version": 1,
                "content": [{
                    "type": "paragraph",
                    "content": [{"type": "text", "text": body}]
                }]
            }
        }
    )
    resp.raise_for_status()


def _transition_to_done(issue_key: str):
    """Transitions the Jira ticket to Done. Auto-discovers transition ID if needed."""
    jira = _get_jira_auth()

    # Get available transitions
    resp = requests.get(
        f"{jira['host']}/rest/api/3/issue/{issue_key}/transitions",
        auth=jira["auth"], headers=jira["headers"],
    )
    resp.raise_for_status()
    transitions = resp.json().get("transitions", [])

    # Try configured ID first, then search by name
    transition_id = jira["done_id"]
    for t in transitions:
        if t["name"].lower() in ("done", "closed", "complete", "resolved"):
            transition_id = t["id"]
            break

    requests.post(
        f"{jira['host']}/rest/api/3/issue/{issue_key}/transitions",
        auth=jira["auth"], headers=jira["headers"],
        json={"transition": {"id": transition_id}},
    )
    print(f"[notify_jira] Transitioned {issue_key} to Done (id={transition_id})")


def _post_slack(message: str):
    if not SLACK_TOKEN:
        return
    try:
        requests.post(
            "https://slack.com/api/chat.postMessage",
            headers={"Authorization": f"Bearer {SLACK_TOKEN}"},
            json={"channel": SLACK_CHANNEL, "text": message},
        )
    except Exception as e:
        print(f"[notify_jira] Slack notification failed (non-fatal): {e}")


def notify_jira(state: PipelineState) -> PipelineState:
    """
    Posts a rich comment to the Jira ticket with PR link and test results.
    Transitions ticket to Done.
    Sends Slack notification.
    Logs run to dashboard DB.
    """
    issue_key   = state["jira_issue_key"]
    spec        = state["parsed_spec"]
    pr_url      = state.get("pr_url", "N/A")
    test_output = state.get("test_output", "")
    start_time  = state.get("run_start_time", time.time())
    elapsed     = round(time.time() - start_time, 1)

    # Count test results
    passed = test_output.count(" passed") and test_output.split(" passed")[0].split()[-1]
    failed = test_output.count(" failed") and test_output.split(" failed")[0].split()[-1]
    passed = passed or ("1" if state.get("tests_passed") else "0")
    failed = failed or ("0" if state.get("tests_passed") else "?")

    files_generated = list(state.get("generated_files", {}).keys())
    test_files      = list(state.get("test_files", {}).keys())
    final_status = "All tests passed. Code is ready to review." if state.get("tests_passed") else "Some tests failed. Review required."

    comment = (
        f"CodeGen Pipeline — Complete\n\n"
        f"Jira: {issue_key}\n"
        f"Project: {spec.get('project_name')}\n"
        f"Stack: {spec.get('stack')}\n\n"
        f"PR: {pr_url}\n\n"
        f"Files generated: {', '.join(files_generated)}\n"
        f"Test files: {', '.join(test_files)}\n"
        f"Tests: {passed} passed, {failed} failed\n"
        f"Retries: {state.get('retry_count', 0)}\n"
        f"Time: {elapsed}s\n\n"
        f"{final_status}"
    )

    print(f"[notify_jira] Posting comment to {issue_key}")
    _post_jira_comment(issue_key, comment)
    _transition_to_done(issue_key)

    # Log run to dashboard DB
    try:
        from dashboard.app import log_run
        log_run(state)
        print(f"[notify_jira] Run logged to dashboard DB")
    except Exception as e:
        print(f"[notify_jira] Dashboard logging skipped: {e}")

    # Slack summary
    status_emoji = ":white_check_mark:" if state.get("tests_passed") else ":warning:"
    slack_msg = (
        f"{status_emoji} *CodeGen complete* — `{issue_key}`\n"
        f">Project: `{spec.get('project_name')}` | Stack: `{spec.get('stack')}`\n"
        f">PR: {pr_url}\n"
        f">Files: {len(files_generated)} source + {len(test_files)} tests | Time: {elapsed}s\n"
        f">Status: {'passed' if state.get('tests_passed') else 'failed'}"
    )
    _post_slack(slack_msg)
    print(f"[notify_jira] Done. PR={pr_url}")

    return state
