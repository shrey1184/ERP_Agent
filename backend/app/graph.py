"""LangGraph workflow:

  validate ──issues, rounds left──▶ request_client ─▶ END   (waits for the client's reply)
     │  ──issues, no rounds left──▶ escalate ───────▶ END
     │  ──clean, not staged───────▶ import_branch ──▶ validate   (re-validate after import)
     └──clean, staged─────────────▶ upload_to_erp ──▶ END

The DB (Submission) is the source of truth, so a reply email simply re-enters the graph at `validate`.
"""
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import tools
from .config import settings
from .template import get_template
from .validator import validate


class State(TypedDict, total=False):
    issues: list[dict]
    extra: list[dict]   # issues raised by the ERP during import_branch
    next: str


def _ctx(config):
    c = config["configurable"]
    return c["db"], c["sub"]


def validate_node(state: State, config) -> State:
    db, sub = _ctx(config)
    clean, issues = validate(sub.data, get_template())
    issues = issues + state.get("extra", [])
    sub.data, sub.issues = clean, issues
    db.commit()
    tools.log(db, sub, "validate", f"{len(issues)} issue(s)" if issues else "Valid against template")

    if issues:
        nxt = "request_client" if sub.rounds < settings.max_clarification_rounds else "escalate"
    else:
        nxt = "upload_to_erp" if sub.staged else "import_branch"
    return {"issues": issues, "extra": [], "next": nxt}


def request_client_node(state: State, config) -> State:
    db, sub = _ctx(config)
    tools.request_from_client(db, sub, state["issues"])
    return {}


def import_branch_node(state: State, config) -> State:
    db, sub = _ctx(config)
    return {"extra": tools.import_branch(db, sub)}


def upload_node(state: State, config) -> State:
    db, sub = _ctx(config)
    tools.upload_to_erp(db, sub)
    return {}


def escalate_node(state: State, config) -> State:
    db, sub = _ctx(config)
    tools.escalate(db, sub, state["issues"])
    return {}


def build_graph():
    g = StateGraph(State)
    g.add_node("validate", validate_node)
    g.add_node("request_client", request_client_node)
    g.add_node("import_branch", import_branch_node)
    g.add_node("upload_to_erp", upload_node)
    g.add_node("escalate", escalate_node)

    g.add_edge(START, "validate")
    g.add_conditional_edges(
        "validate",
        lambda s: s["next"],
        {k: k for k in ("request_client", "import_branch", "upload_to_erp", "escalate")},
    )
    g.add_edge("import_branch", "validate")
    for end_node in ("request_client", "upload_to_erp", "escalate"):
        g.add_edge(end_node, END)
    return g.compile()


GRAPH = build_graph()


def run_graph(db, sub) -> None:
    GRAPH.invoke(
        {"issues": [], "extra": []},
        config={"configurable": {"db": db, "sub": sub}, "recursion_limit": 20},
    )
