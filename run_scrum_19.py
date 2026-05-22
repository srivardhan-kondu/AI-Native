import os
import time
from dotenv import load_dotenv

load_dotenv()
from pipeline.graph import pipeline

def run_scrum_19():
    print(">>> Triggering LangGraph Pipeline for SCRUM-19...")
    initial_state = {
        "jira_issue_key": "SCRUM-19",
        "run_start_time": time.time(),
        "md_content": "",
        "parsed_spec": {},
        "generated_files": {},
        "test_files": {},
        "test_output": "",
        "tests_passed": False,
        "retry_count": 0,
        "pr_url": "",
        "branch_name": "codegen/scrum-19",
        "error": None,
    }
    
    result = pipeline.invoke(initial_state)
    print("\n>>> PIPELINE FINISHED!")
    print(f"    PR URL: {result.get('pr_url')}")
    print(f"    Error: {result.get('error')}")

if __name__ == "__main__":
    run_scrum_19()
