import os
from pathlib import Path
from pipeline.state import PipelineState

def generate_step_report(state: PipelineState) -> PipelineState:
    """
    Generates a detailed markdown report for the current step after tests have passed.
    Writes it to the workspace directory.
    Increments the current_step_index so the next loop generates the next step.
    """
    issue_key = state["jira_issue_key"]
    steps = state.get("steps", [])
    step_idx = state.get("current_step_index", 0)
    
    if not steps or step_idx >= len(steps):
        return state
        
    current_step = steps[step_idx]
    
    desktop_path = os.path.expanduser("~/Desktop")
    workspace = Path(desktop_path) / f"codegen_{issue_key}"
    workspace.mkdir(parents=True, exist_ok=True)
    
    report_filename = f"{current_step.get('name').replace(' ', '_').replace(':', '')}_Report.md"
    report_path = workspace / report_filename
    
    report_content = f"""# Report: {current_step.get('name')}

## Description
{current_step.get('description')}

## Target Files
{", ".join(current_step.get("target_files", []))}

## Test Output
```text
{state.get("test_output", "No tests run or output missing.")}
```

## Status
✅ PASS - All tests passed successfully. The AI has moved on to the next step.
"""

    report_path.write_text(report_content)
    print(f"[generate_step_report] Wrote step report to {report_path}")
    
    # Now that the step is fully verified and documented, advance to the next step
    new_step_idx = step_idx + 1
    
    return {
        **state,
        "current_step_index": new_step_idx,
        # Reset testing states for the new step
        "tests_passed": False,
        "test_output": "",
        "retry_count": 0,
        "step_retry_count": 0,
        "review_passed": False,
    }
