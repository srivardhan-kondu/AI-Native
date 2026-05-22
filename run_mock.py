import os
import time
from dotenv import load_dotenv

# Load env before imports
load_dotenv()

from pipeline.state import PipelineState
from nodes.parse_spec import parse_spec
from nodes.generate_code import generate_code
from nodes.generate_tests import generate_tests
from nodes.run_tests import run_tests
from nodes.fix_code import fix_code
from nodes.push_github import push_github

def run_mock_pipeline():
    print("========================================")
    print("  CodeGen Pipeline — Mock Run")
    print("========================================")

    # 1. Read local spec.md instead of fetching from Jira
    with open("spec.md", "r") as f:
        md_content = f.read()
    
    state: PipelineState = {
        "jira_issue_key": "MOCK-123",
        "run_start_time": time.time(),
        "md_content": md_content,
        "parsed_spec": {},
        "generated_files": {},
        "test_files": {},
        "test_output": "",
        "tests_passed": False,
        "retry_count": 0,
        "pr_url": "",
        "branch_name": "codegen/mock-123",
        "error": None,
    }

    print("\n>>> Agent 2: Parsing Spec")
    state = parse_spec(state)

    print("\n>>> Agent 3: Generating Code")
    state = generate_code(state)

    print("\n>>> Agent 4: Generating Tests")
    state = generate_tests(state)

    # Run tests and self-healing loop
    max_retries = 3
    for attempt in range(max_retries + 1):
        print(f"\n>>> Agent 5: Running Tests (Attempt {attempt + 1})")
        state = run_tests(state)
        
        if state["tests_passed"]:
            print(">>> Tests PASSED! Breaking loop.")
            break
            
        if attempt < max_retries:
            print("\n>>> Agent 6: Tests Failed. Fixing Code...")
            state = fix_code(state)
        else:
            print(">>> Max retries reached. Tests still failing.")

    print("\n>>> Agent 7: Pushing to GitHub")
    try:
        state = push_github(state)
        print(f">>> GitHub PR URL: {state.get('pr_url')}")
    except Exception as e:
        print(f">>> Failed to push to GitHub: {e}")

    print("\n========================================")
    print("  Pipeline Completed!")
    print("========================================")

if __name__ == "__main__":
    run_mock_pipeline()
