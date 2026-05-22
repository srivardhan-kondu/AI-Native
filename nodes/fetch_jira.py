import os
import requests
from pipeline.state import PipelineState


def fetch_from_jira(state: PipelineState) -> PipelineState:
    """
    Downloads the spec.md attachment from the Jira ticket.
    Looks for the first .md file in the ticket's attachments.
    """
    # Read env vars at call time (not module level) so dotenv is loaded first
    JIRA_HOST  = os.environ["JIRA_HOST"]
    JIRA_EMAIL = os.environ["JIRA_EMAIL"]
    JIRA_TOKEN = os.environ["JIRA_TOKEN"]
    AUTH       = (JIRA_EMAIL, JIRA_TOKEN)
    HEADERS    = {"Accept": "application/json"}

    issue_key = state["jira_issue_key"]
    print(f"[fetch_from_jira] Fetching issue {issue_key}")

    # 1. Get the issue including attachment metadata
    resp = requests.get(
        f"{JIRA_HOST}/rest/api/3/issue/{issue_key}",
        auth=AUTH,
        headers=HEADERS,
        params={"fields": "attachment,summary"},
    )
    resp.raise_for_status()
    issue = resp.json()

    attachments = issue["fields"].get("attachment", [])
    if not attachments:
        raise ValueError(f"No attachments found on {issue_key}")

    # 2. Find the .md file
    md_attachment = next(
        (a for a in attachments if a["filename"].endswith(".md")),
        None,
    )
    if not md_attachment:
        raise ValueError(f"No .md attachment found on {issue_key}. Found: {[a['filename'] for a in attachments]}")

    print(f"[fetch_from_jira] Found attachment: {md_attachment['filename']}")

    # 3. Download raw content
    dl = requests.get(
        md_attachment["content"],
        auth=AUTH,
    )
    dl.raise_for_status()
    md_content = dl.text

    print(f"[fetch_from_jira] Downloaded {len(md_content)} chars from {md_attachment['filename']}")

    return {
        **state,
        "md_content": md_content,
    }
