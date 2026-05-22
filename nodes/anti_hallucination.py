import os
import json
from openai import OpenAI
from pipeline.state import PipelineState

MODEL = "gpt-4o"

HALLUCINATION_PROMPT = """You are a strict QA bot looking for AI Hallucinations in generated code.

ORIGINAL SPECIFICATION:
{spec}

GENERATED CODE TO CHECK:
{code}

Your job is to detect two types of hallucinations:
1. Feature Hallucination: Did the code implement major features or APIs that were NEVER requested in the specification? (e.g. adding a billing system when only a login page was requested).
2. Dependency Hallucination: Did the code import non-existent, fake, or obscure libraries that are highly likely to be AI hallucinations? (e.g. `import fake_database_driver`).

RULES:
- Return ONLY valid JSON, no markdown fences.
- Set "has_hallucinations" to true if you find clear evidence of either hallucination type.
- If true, provide detailed "hallucination_feedback" explaining exactly what to remove or fix.
- Be reasonable: Standard boilerplate, standard utility libraries, and minor sensible additions are NOT hallucinations.

Return exactly this JSON structure:
{{
  "has_hallucinations": true/false,
  "hallucination_feedback": "Detailed feedback if true"
}}
"""

def anti_hallucination(state: PipelineState) -> PipelineState:
    """
    Checks the newly generated code against the parsed spec for hallucinations.
    """
    issue_key = state.get("jira_issue_key", "UNKNOWN")
    spec = state.get("parsed_spec", {})
    generated_files = state.get("generated_files", {})
    
    if not generated_files:
        return state
        
    print(f"[anti_hallucination] Scanning code for hallucinations...")
    
    # Combine code for checking (limit to avoid token overflow)
    code_str = ""
    for fname, fcontent in generated_files.items():
        code_str += f"\n--- {fname} ---\n{fcontent[:2000]}\n"
        
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    
    prompt = HALLUCINATION_PROMPT.format(
        spec=json.dumps(spec, indent=2),
        code=code_str
    )
    
    try:
        response = client.chat.completions.create(
            model=MODEL,
            max_tokens=500,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}],
        )
        
        raw = response.choices[0].message.content.strip()
        
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()
            
        result = json.loads(raw)
        has_hallucinations = result.get("has_hallucinations", False)
        feedback = result.get("hallucination_feedback", "")
        
    except Exception as e:
        print(f"[anti_hallucination] Failed to run check: {e}")
        has_hallucinations = False
        feedback = ""
        
    if has_hallucinations:
        print(f"[anti_hallucination] HALLUCINATION DETECTED: {feedback}")
        existing_feedback = state.get("review_feedback", "")
        combined_feedback = f"{existing_feedback}\n\nHALLUCINATION WARNING: {feedback}".strip()
        retry_count = state.get("step_retry_count", 0) + 1
    else:
        print(f"[anti_hallucination] No hallucinations detected.")
        combined_feedback = state.get("review_feedback", "")
        retry_count = state.get("step_retry_count", 0)
        
    return {
        **state,
        "hallucination_feedback": feedback if has_hallucinations else "",
        "review_passed": False if has_hallucinations else state.get("review_passed", False),
        "review_feedback": combined_feedback,
        "step_retry_count": retry_count
    }
