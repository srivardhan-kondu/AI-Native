import os
import sys
import subprocess
import json
from pathlib import Path
from openai import OpenAI
from pipeline.state import PipelineState


WORKSPACE_PATH = os.environ.get("WORKSPACE_PATH", "./workspace")
MODEL = "gpt-4o"

REPORT_PROMPT = """You are a QA engineer.
Given the following test execution output and the test files, generate a detailed Markdown test report.
The report must:
1. Have a summary section (Pass/Fail status).
2. List EVERY individual test case that was run.
3. For each test case, state its Name/Purpose, its Pass/Fail status, and briefly explain any failures.

TEST FILES:
{test_files}

EXECUTION OUTPUT:
{output}

Return ONLY the Markdown content for the report. Do not use markdown fences like ```markdown around the entire response.
"""


def run_tests(state: PipelineState) -> PipelineState:
    """
    Executes pytest or jest in the workspace directory.
    Captures full stdout/stderr. Sets tests_passed in state.
    """
    spec        = state["parsed_spec"]
    test_runner = spec.get("test_runner", "pytest")
    issue_key   = state.get("jira_issue_key", "MOCK")
    desktop_path = os.path.expanduser("~/Desktop")
    workspace   = Path(desktop_path) / f"codegen_{issue_key}"
    retry_count = state.get("retry_count", 0)

    print(f"[run_tests] Running {test_runner} in {workspace} (attempt {retry_count + 1}/3)")

    if test_runner == "pytest":
        cmd = [sys.executable, "-m", "pytest", ".", "-v", "--tb=short", "--no-header"]
    elif test_runner == "jest":
        if (workspace / "package.json").exists():
            print("[run_tests] Running npm install...")
            subprocess.run(["npm", "install"], cwd=str(workspace), capture_output=True)
        cmd = ["npx", "jest", "--rootDir", ".", "--verbose"]
    else:
        cmd = [sys.executable, "-m", "pytest", str(workspace), "-v", "--tb=short"]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(workspace),
        )
        output      = result.stdout + result.stderr
        tests_passed = result.returncode == 0

    except subprocess.TimeoutExpired:
        output       = "ERROR: Tests timed out after 120 seconds"
        tests_passed = False
    except FileNotFoundError as e:
        output       = f"ERROR: Test runner not found: {e}"
        tests_passed = False

    status = "PASSED" if tests_passed else "FAILED"
    print(f"[run_tests] Tests {status}")
    if not tests_passed:
        print(f"[run_tests] Output preview:\n{output[:600]}")

    print(f"[run_tests] Generating detailed AI test report...")
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    
    test_files_summary = json.dumps(
        {fname: content[:1000] + "..." if len(content) > 1000 else content
         for fname, content in state.get("test_files", {}).items()},
        indent=2,
    )
    
    prompt = REPORT_PROMPT.format(
        test_files=test_files_summary,
        output=output[:5000]
    )
    
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}]
        )
        report_content = response.choices[0].message.content.strip()
    except Exception as e:
        print(f"[run_tests] Failed to generate AI report: {e}")
        report_content = f"# Test Report\n\n**Status**: {status}\n\n```\n{output}\n```"

    # Write test report to the workspace
    report_path = workspace / "test_report.md"
    report_path.write_text(report_content)
    print(f"[run_tests] Saved test report to {report_path}")

    return {
        **state,
        "test_output":  output,
        "tests_passed": tests_passed,
    }
