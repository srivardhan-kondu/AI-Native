import os
import json
from openai import OpenAI
from pathlib import Path
from pipeline.state import PipelineState


MODEL          = "gpt-4o"
WORKSPACE_PATH = os.environ.get("WORKSPACE_PATH", "./workspace")


TEST_PROMPT = """You are a senior {stack} engineer writing comprehensive tests.

PROJECT: {project_name}
STACK: {stack}
TEST RUNNER: {test_runner}

CURRENT STEP: {step_name}
STEP DESCRIPTION: {step_description}

CODE FILES GENERATED SO FAR TO TEST:
{code_files}

RULES:
- Return ONLY valid JSON, no markdown, no explanation
- Write unit tests AND integration tests where appropriate for the CURRENT STEP and previous steps.
- Cover happy path, edge cases, and error cases
- Use pytest for Python (with fixtures), Jest for JavaScript
- Mock external dependencies (APIs, databases)
- Each test file must be fully runnable with zero modification

Return this exact JSON structure:
{{
  "files": {{
    "test_filename.py": "full test file content",
    "test_another.py": "full test file content"
  }}
}}"""


def generate_tests(state: PipelineState) -> PipelineState:
    """
    Reads generated code files and writes comprehensive test files.
    Test files are written alongside source files in the workspace.
    """
    spec            = state["parsed_spec"]
    generated_files = state.get("generated_files", {})
    issue_key       = state.get("jira_issue_key", "MOCK")
    steps           = state.get("steps", [])
    step_idx        = state.get("current_step_index", 0)

    current_step = steps[step_idx] if steps and step_idx < len(steps) else {}

    print(f"[generate_tests] Writing tests for {len(generated_files)} files (Step: {current_step.get('name', 'Unknown')})")

    # Create client at call time so dotenv is loaded
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    # Format code files for the prompt
    code_summary = json.dumps(
        {fname: content[:2000] + "..." if len(content) > 2000 else content
         for fname, content in generated_files.items()},
        indent=2,
    )

    prompt = TEST_PROMPT.format(
        stack=spec.get("stack", "Python"),
        project_name=spec.get("project_name", "project"),
        test_runner=spec.get("test_runner", "pytest"),
        step_name=current_step.get("name", "Step"),
        step_description=current_step.get("description", ""),
        code_files=code_summary,
    )

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=8096,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"[generate_tests] OpenAI returned invalid JSON: {e}\nRaw: {raw[:500]}")

    test_files = result.get("files", {})

    # Merge newly generated tests into existing test_files state
    all_test_files = state.get("test_files", {}).copy()
    all_test_files.update(test_files)

    # Write test files to dynamic Desktop workspace
    desktop_path = os.path.expanduser("~/Desktop")
    workspace = Path(desktop_path) / f"codegen_{issue_key}"
    workspace.mkdir(parents=True, exist_ok=True)

    for filename, content in test_files.items():
        filepath = workspace / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content)
        print(f"[generate_tests] Wrote {filepath}")

    print(f"[generate_tests] Generated {len(test_files)} test files")

    return {
        **state,
        "test_files": all_test_files,
    }
