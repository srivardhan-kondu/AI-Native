import os
import json
from openai import OpenAI
from pathlib import Path
from pipeline.state import PipelineState


MODEL          = "gpt-4o"
WORKSPACE_PATH = os.environ.get("WORKSPACE_PATH", "./workspace")


FIX_PROMPT = """You are a senior {stack} engineer debugging failing tests.

PROJECT: {project_name}

TEST FAILURE OUTPUT:
{test_output}

CURRENT SOURCE FILES:
{source_files}

CURRENT TEST FILES:
{test_files}

RULES:
- Analyse the failure output carefully
- Return ONLY the files that need to be changed
- Return ONLY valid JSON, no markdown, no explanation
- Fix the root cause — do not just suppress errors
- If the test itself is wrong, fix the test
- If the source code is wrong, fix the source code

Return this exact JSON structure:
{{
  "fixed_files": {{
    "filename.py": "complete corrected file content",
    "test_filename.py": "complete corrected test content"
  }},
  "explanation": "one sentence explaining what was wrong"
}}"""


def fix_code(state: PipelineState) -> PipelineState:
    """
    Reads test failure output and asks OpenAI to patch the failing files.
    Writes fixed files back to workspace. Increments retry_count.
    """
    spec        = state["parsed_spec"]
    retry_count = state.get("retry_count", 0)
    issue_key   = state.get("jira_issue_key", "MOCK")

    print(f"[fix_code] Attempt {retry_count + 1} — analysing failures...")

    # Create client at call time so dotenv is loaded
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    # Build current file context
    source_files = json.dumps(state.get("generated_files", {}), indent=2)
    test_files   = json.dumps(state.get("test_files", {}), indent=2)

    prompt = FIX_PROMPT.format(
        stack=spec.get("stack", "Python"),
        project_name=spec.get("project_name", "project"),
        test_output=state.get("test_output", "")[:3000],
        source_files=source_files[:4000],
        test_files=test_files[:2000],
    )

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=8096,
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
        print(f"[fix_code] OpenAI returned invalid JSON: {e} — skipping fix")
        return {**state, "retry_count": retry_count + 1}

    fixed_files = result.get("fixed_files", {})
    explanation = result.get("explanation", "")
    print(f"[fix_code] Fix explanation: {explanation}")
    print(f"[fix_code] Patching {len(fixed_files)} files: {list(fixed_files.keys())}")

    # Write fixed files to dynamic Desktop workspace
    desktop_path = os.path.expanduser("~/Desktop")
    workspace = Path(desktop_path) / f"codegen_{issue_key}"
    for filename, content in fixed_files.items():
        filepath = workspace / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content)
        print(f"[fix_code] Patched {filepath}")

    # Merge fixed files back into state
    updated_generated = {**state.get("generated_files", {})}
    updated_tests      = {**state.get("test_files", {})}

    for fname, content in fixed_files.items():
        if fname.startswith("test_") or fname.endswith(".test.js"):
            updated_tests[fname] = content
        else:
            updated_generated[fname] = content

    return {
        **state,
        "generated_files": updated_generated,
        "test_files":      updated_tests,
        "retry_count":     retry_count + 1,
    }
