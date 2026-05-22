import os
import json
from openai import OpenAI
from pipeline.state import PipelineState


MODEL = "gpt-4o"


PARSE_PROMPT = """You are a senior software architect. Read the following markdown spec and extract a structured JSON object.

Return ONLY valid JSON — no markdown fences, no explanation, no preamble.

JSON schema to return:
{{
  "project_name": "short slug name e.g. user-auth-service",
  "stack": "e.g. Python/FastAPI or Node/Express",
  "test_runner": "pytest OR jest",
  "features": ["list of features to implement"],
  "files": [
    {{
      "filename": "main.py",
      "description": "what this file should contain",
      "exports": ["function_name_1", "function_name_2"]
    }}
  ],
  "dependencies": ["package1", "package2"],
  "notes": "any important constraints or patterns to follow"
}}

SPEC:
{md_content}"""


def parse_spec(state: PipelineState) -> PipelineState:
    """
    Uses OpenAI to read the raw markdown spec and extract a
    structured JSON plan: files, features, stack, test runner, dependencies.
    """
    print("[parse_spec] Parsing spec with OpenAI...")

    # Create client at call time so dotenv is loaded
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])

    response = client.chat.completions.create(
        model=MODEL,
        max_tokens=2048,
        messages=[
            {
                "role": "user",
                "content": PARSE_PROMPT.format(md_content=state["md_content"]),
            }
        ],
    )

    raw = response.choices[0].message.content.strip()

    # Strip accidental markdown fences if LLM adds them
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        parsed_spec = json.loads(raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"[parse_spec] OpenAI returned invalid JSON: {e}\nRaw: {raw}")

    print(f"[parse_spec] Parsed: project={parsed_spec.get('project_name')}, "
          f"stack={parsed_spec.get('stack')}, "
          f"files={[f['filename'] for f in parsed_spec.get('files', [])]}")

    return {
        **state,
        "parsed_spec": parsed_spec,
    }
