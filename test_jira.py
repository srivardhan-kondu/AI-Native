import os
import requests
from dotenv import load_dotenv

load_dotenv()

JIRA_HOST = os.environ.get("JIRA_HOST")
JIRA_EMAIL = os.environ.get("JIRA_EMAIL")
JIRA_TOKEN = os.environ.get("JIRA_TOKEN")

AUTH = (JIRA_EMAIL, JIRA_TOKEN)
HEADERS = {"Accept": "application/json"}

# Get projects
url = f"{JIRA_HOST}/rest/api/3/project"
resp = requests.get(url, auth=AUTH, headers=HEADERS)

if resp.status_code == 200:
    projects = resp.json()
    print("Projects found:")
    for p in projects:
        print(f"- {p['key']} ({p['name']})")
else:
    print(f"Failed to fetch projects: {resp.status_code} - {resp.text}")
