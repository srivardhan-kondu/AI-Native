import os
import json
from openai import OpenAI
from pathlib import Path
from pipeline.state import PipelineState
from memory.indexer import query_memory


MODEL          = "gpt-4o"
WORKSPACE_PATH = os.environ.get("WORKSPACE_PATH", "./workspace")


CODEGEN_PROMPT = """You are a senior {stack} engineer generating production-ready code.

PROJECT: {project_name}
STACK: {stack}

CURRENT STEP: {step_name}
STEP DESCRIPTION: {step_description}
FILES TO GENERATE/MODIFY IN THIS STEP: {target_files}

PREVIOUSLY GENERATED FILES (Context only, do not regenerate unless instructed):
{existing_code}

REVIEWER FEEDBACK (If any, you MUST address these issues):
{review_feedback}

EXISTING CODEBASE PATTERNS (match these exactly):
{memory_context}

RULES:
- Return ONLY valid JSON, no markdown, no explanation
- Match the naming conventions, patterns, and style from existing codebase patterns above
- Write complete, production-ready code — no TODOs, no placeholders
- Include proper error handling and docstrings
- Each file must be fully self-contained and importable
- CRITICAL: Output flat filenames like "app.js", NOT nested paths like "project-name/app.js". Do NOT use subdirectories.
- CRITICAL: If this is the final step, ALWAYS generate a `README.md` file that contains clear, step-by-step instructions on how to install dependencies and run the application.

Return this exact JSON structure:
{{
  "files": {{
    "filename.py": "full file content as string",
    "another_file.py": "full file content as string"
  }}
}}"""


def generate_code(state: PipelineState) -> PipelineState:
    """
    Generates code files for the current step defined in state['steps'].
    Queries codebase memory for style context.
    Writes files directly to WORKSPACE_PATH.
    """
    spec     = state["parsed_spec"]
    issue_key = state["jira_issue_key"]
    
    steps = state.get("steps", [])
    step_idx = state.get("current_step_index", 0)
    
    # Fallback if no steps exist
    if not steps or step_idx >= len(steps):
        print(f"[generate_code] No active steps found. Skipping generation.")
        return state
        
    current_step = steps[step_idx]
    is_final_step = (step_idx == len(steps) - 1)

    print(f"[generate_code] Generating code for '{current_step.get('name')}'...")

    # Create client at call time so dotenv is loaded
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    # Query memory for client's coding style
    memory_context = ""
    try:
        memory_context = query_memory(
            query=f"{spec.get('stack')} {spec.get('project_name')} code patterns",
            client_id=issue_key.split("-")[0],
            n_results=3,
        )
    except Exception as e:
        memory_context = "No existing codebase indexed yet. Use standard best practices."

    # Get existing generated files for context
    existing_files = state.get("generated_files", {})
    existing_code_str = ""
    for fname, fcontent in existing_files.items():
        existing_code_str += f"\n--- {fname} ---\n{fcontent}\n"
    if not existing_code_str:
        existing_code_str = "None yet."

    # Build prompt
    prompt = CODEGEN_PROMPT.format(
        stack=spec.get("stack", "Python"),
        project_name=spec.get("project_name", "project"),
        step_name=current_step.get("name", "Step"),
        step_description=current_step.get("description", ""),
        target_files=json.dumps(current_step.get("target_files", []), indent=2),
        existing_code=existing_code_str,
        review_feedback=state.get("review_feedback", "None."),
        memory_context=memory_context,
    )

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=8096,
        response_format={"type": "json_object"},
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.choices[0].message.content.strip()

    # Strip markdown fences
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"[generate_code] OpenAI returned invalid JSON: {e}\nRaw: {raw[:500]}")

    newly_generated_files = result.get("files", {})

    # Merge newly generated files into existing generated_files state
    all_generated_files = state.get("generated_files", {}).copy()
    all_generated_files.update(newly_generated_files)

    # Write files to dynamic Desktop workspace
    desktop_path = os.path.expanduser("~/Desktop")
    workspace = Path(desktop_path) / f"codegen_{issue_key}"
    workspace.mkdir(parents=True, exist_ok=True)

    for filename, content in newly_generated_files.items():
        filepath = workspace / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        filepath.write_text(content)
        print(f"[generate_code] Wrote {filepath}")

    print(f"[generate_code] Step '{current_step.get('name')}' generated {len(newly_generated_files)} files.")

    # Reset review feedback for the next review
    return {
        **state,
        "generated_files": all_generated_files,
        "review_feedback": "",
        "review_passed": False,
    }
