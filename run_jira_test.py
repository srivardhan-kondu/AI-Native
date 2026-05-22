import os
import time
import requests
from dotenv import load_dotenv

# Ensure dotenv is loaded before any pipeline imports
load_dotenv()

JIRA_HOST = os.environ.get("JIRA_HOST")
JIRA_EMAIL = os.environ.get("JIRA_EMAIL")
JIRA_TOKEN = os.environ.get("JIRA_TOKEN")

AUTH = (JIRA_EMAIL, JIRA_TOKEN)

def create_jira_issue():
    print(">>> 1. Creating Jira Issue in project SCRUM...")
    url = f"{JIRA_HOST}/rest/api/3/issue"
    payload = {
        "fields": {
            "project": {"key": "SCRUM"},
            "summary": "AI CodeGen Test via Pipeline",
            "description": {
                "type": "doc",
                "version": 1,
                "content": [{
                    "type": "paragraph",
                    "content": [{"type": "text", "text": "Testing the end-to-end Jira integration."}]
                }]
            },
            "issuetype": {"name": "Task"}
        }
    }
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    resp = requests.post(url, auth=AUTH, headers=headers, json=payload)
    resp.raise_for_status()
    issue_key = resp.json()["key"]
    print(f"     Created Issue: {issue_key}")
    return issue_key

def attach_spec(issue_key):
    print(f">>> 2. Attaching spec.md to {issue_key}...")
    url = f"{JIRA_HOST}/rest/api/3/issue/{issue_key}/attachments"
    headers = {
        "Accept": "application/json",
        "X-Atlassian-Token": "no-check"
    }
    
    with open("spec.md", "rb") as f:
        files = {"file": ("spec.md", f, "text/markdown")}
        resp = requests.post(url, auth=AUTH, headers=headers, files=files)
        resp.raise_for_status()
    print("     Attached spec.md successfully.")

def run_pipeline(issue_key):
    print(f"\n>>> 3. Triggering LangGraph Pipeline for {issue_key}...\n")
    # Import here so it uses the loaded env vars
    from pipeline.graph import pipeline
    
    initial_state = {
        "jira_issue_key": issue_key,
        "run_start_time": time.time(),
        "md_content": "",
        "parsed_spec": {},
        "generated_files": {},
        "test_files": {},
        "test_output": "",
        "tests_passed": False,
        "retry_count": 0,
        "pr_url": "",
        "branch_name": f"codegen/{issue_key.lower()}",
        "error": None,
    }
    
    result = pipeline.invoke(initial_state)
    print("\n>>> PIPELINE FINISHED!")
    print(f"    PR URL: {result.get('pr_url')}")
    print(f"    Error: {result.get('error')}")

if __name__ == "__main__":
    issue_key = create_jira_issue()
    attach_spec(issue_key)
    run_pipeline(issue_key)
