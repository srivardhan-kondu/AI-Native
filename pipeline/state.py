from typing import TypedDict, Optional


class PipelineState(TypedDict):
    jira_issue_key: str          # e.g. "PROJ-42"
    md_content: str              # raw markdown downloaded from Jira attachment
    parsed_spec: dict            # structured output from parse_spec node
    generated_files: dict        # filename → code string
    test_files: dict             # filename → test code string
    # Step-wise tracking
    steps: list                  # List of dicts describing each step from spec
    current_step_index: int      # Index of the step currently being processed
    review_feedback: str         # Feedback from the reviewer agent if rejected
    review_passed: bool          # True if reviewer approved the current step
    step_retry_count: int        # Retry count for the current step loop (max 3)

    # Security & Validation
    is_malicious: bool           # True if prompt injection detected
    hallucination_feedback: str  # Feedback if hallucinations are detected

    test_output: str             # stdout/stderr from pytest/jest
    tests_passed: bool           # True = proceed to push, False = fix loop
    retry_count: int             # increments on each fix attempt, max 3
    pr_url: str                  # GitHub PR URL after push
    branch_name: str             # e.g. "codegen/proj-42"
    run_start_time: float        # unix timestamp for total timing
    error: str                   # populated if any node fails hard
