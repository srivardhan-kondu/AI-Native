import os
import json
from openai import OpenAI
from pipeline.state import PipelineState

MODEL = "gpt-4o"

EXTRACT_PROMPT = """You are an architecture planner.
Read the following raw project specification. Extract the explicit "steps" (e.g. step-01, step-02) that the user defined in their text.
If the user did not define explicit steps, break the project down into logical step-by-step milestones automatically.

PROJECT SPECIFICATION:
{spec}

RULES:
- Return ONLY valid JSON, no markdown fences.
- Return a list of steps. Each step must have a 'name', 'description', and a list of 'target_files' to generate/modify in that step.

Return exactly this JSON structure:
{{
  "steps": [
    {{
      "name": "Step 1: Setup",
      "description": "Initialize the project and define data models.",
      "target_files": ["package.json", "models.js"]
    }},
    ...
  ]
}}
"""

def extract_steps(state: PipelineState) -> PipelineState:
    """
    Analyzes the spec and extracts or builds implementation steps.
    Initializes step tracking variables.
    """
    spec_text = state.get("md_content", "")
    
    print(f"[extract_steps] Extracting steps from specification...")
    
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    
    prompt = EXTRACT_PROMPT.format(spec=spec_text)
    
    try:
        response = client.chat.completions.create(
            model=MODEL,
            max_tokens=4000,
            response_format={"type": "json_object"},
            messages=[{"role": "user", "content": prompt}],
        )
        
        raw = response.choices[0].message.content.strip()
        result = json.loads(raw)
        steps = result.get("steps", [])
    except Exception as e:
        print(f"[extract_steps] Error extracting steps: {e}")
        steps = [{
            "name": "Step 1: Complete Implementation",
            "description": "Generate all files based on the specification.",
            "target_files": ["app.js"]
        }]
        
    print(f"[extract_steps] Found {len(steps)} steps.")
    
    return {
        **state,
        "steps": steps,
        "current_step_index": 0,
        "review_feedback": "",
        "review_passed": False,
        "step_retry_count": 0,
    }
