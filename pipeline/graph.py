from langgraph.graph import StateGraph, END

from pipeline.state import PipelineState
from nodes.fetch_jira      import fetch_from_jira
from nodes.anti_injection  import anti_injection
from nodes.parse_spec      import parse_spec
from nodes.extract_steps   import extract_steps
from nodes.generate_code   import generate_code
from nodes.anti_hallucination import anti_hallucination
from nodes.review_code     import review_code
from nodes.generate_tests  import generate_tests
from nodes.run_tests       import run_tests
from nodes.fix_code        import fix_code
from nodes.generate_step_report import generate_step_report
from nodes.push_github     import push_github
from nodes.notify_jira     import notify_jira

MAX_RETRIES = 3
MAX_STEP_RETRIES = 3


def route_after_injection(state: PipelineState) -> str:
    if state.get("is_malicious"):
        return "notify_jira"
    return "parse_spec"


def route_after_hallucination(state: PipelineState) -> str:
    if state.get("hallucination_feedback"):
        if state.get("step_retry_count", 0) >= MAX_STEP_RETRIES:
            print(f"[graph] Max step retries ({MAX_STEP_RETRIES}) reached during hallucination check. Proceeding.")
            return "review_code"
        return "generate_code"
    return "review_code"


def route_after_review(state: PipelineState) -> str:
    """
    If review passed -> generate_tests for this step.
    If review failed & retries left -> generate_code.
    If review failed & max retries -> generate_tests (force proceed).
    """
    if state.get("review_passed"):
        return "generate_tests"
    else:
        if state.get("step_retry_count", 0) >= MAX_STEP_RETRIES:
            print(f"[graph] Max step retries ({MAX_STEP_RETRIES}) reached. Forcing to tests.")
            return "generate_tests"
        return "generate_code"


def route_after_tests(state: PipelineState) -> str:
    """
    If tests passed -> generate_step_report.
    If tests failed & retries left -> fix_code.
    If tests failed & max retries -> generate_step_report (force proceed).
    """
    if state.get("tests_passed"):
        return "generate_step_report"
    if state.get("retry_count", 0) >= MAX_RETRIES:
        print(f"[graph] Max retries ({MAX_RETRIES}) reached — proceeding with test failures.")
        return "generate_step_report"
    return "fix_code"


def route_after_report(state: PipelineState) -> str:
    """
    If there are more steps -> generate_code (next step).
    If no more steps -> push_github.
    Note: generate_step_report already incremented current_step_index.
    """
    steps = state.get("steps", [])
    step_idx = state.get("current_step_index", 0)
    
    if step_idx < len(steps):
        return "generate_code"
    return "push_github"


def build_graph() -> StateGraph:
    graph = StateGraph(PipelineState)

    # ── register all nodes ──
    graph.add_node("fetch_from_jira", fetch_from_jira)
    graph.add_node("anti_injection",  anti_injection)
    graph.add_node("parse_spec",      parse_spec)
    graph.add_node("extract_steps",   extract_steps)
    graph.add_node("generate_code",   generate_code)
    graph.add_node("anti_hallucination", anti_hallucination)
    graph.add_node("review_code",     review_code)
    graph.add_node("generate_tests",  generate_tests)
    graph.add_node("run_tests",       run_tests)
    graph.add_node("fix_code",        fix_code)
    graph.add_node("generate_step_report", generate_step_report)
    graph.add_node("push_github",     push_github)
    graph.add_node("notify_jira",     notify_jira)

    # ── entry point ──
    graph.set_entry_point("fetch_from_jira")

    # ── edges ──
    graph.add_edge("fetch_from_jira", "anti_injection")
    graph.add_conditional_edges("anti_injection", route_after_injection)
    
    graph.add_edge("parse_spec",      "extract_steps")
    graph.add_edge("extract_steps",   "generate_code")
    
    # Inner loop 1: Generation & Review
    graph.add_edge("generate_code",   "anti_hallucination")
    graph.add_conditional_edges("anti_hallucination", route_after_hallucination)
    graph.add_conditional_edges("review_code", route_after_review)
    
    # Inner loop 2: Testing & Fixing
    graph.add_edge("generate_tests",  "run_tests")
    graph.add_conditional_edges("run_tests", route_after_tests)
    graph.add_edge("fix_code", "run_tests")
    
    # Outer loop: Step increment
    graph.add_conditional_edges("generate_step_report", route_after_report)
    
    # Finalize
    graph.add_edge("push_github",     "notify_jira")
    graph.add_edge("notify_jira",     END)

    return graph


pipeline = build_graph().compile()
