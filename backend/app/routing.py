"""Bounded source selection. Each graph invocation has a single request and no persistence."""
import re
from typing import TypedDict

from langgraph.graph import StateGraph, START, END

from .documents import database
from .search import SearchRequest, search

HINTS = {"slack": r"slack|messages?|discussion|channel|conversation",
         "notion": r"notion|wiki|policy|policies|handbook|guidelines",
         "drive": r"drive|spreadsheet|slides|budget|report|deadline|plan|approved|date",
         "upload": r"uploads?|uploaded|resume|local"}


class Route(TypedDict, total=False):
    request: SearchRequest
    remaining: list[str]
    selected: list[str]
    checked: list[str]
    hits: list[dict]


def choose(state):
    request = state["request"]
    if request.provider or request.document_id:
        return {"selected": [request.provider], "remaining": []}
    with database() as db:
        available = [r[0] for r in db.execute("SELECT DISTINCT provider FROM source_items ORDER BY provider")]
    if (re.search(r"\b(?:in|from|search|check) (?:my )?notion\b", request.query, re.I)
            and not re.search(r"\b(?:slack|drive|uploads?|across|all sources)\b", request.query, re.I)):
        return {"selected": ["notion"], "remaining": []}
    mentioned = [p for p in available if re.search(r"\b(" + HINTS[p] + r")\b", request.query, re.I)]
    selected = mentioned or available
    if re.search(r"\b(compare|across|all sources|why|both)\b", request.query, re.I):
        selected = list(dict.fromkeys(selected + available))
    return {"selected": selected, "remaining": [p for p in available if p not in selected]}


def collect(state):
    req = state["request"]
    groups = [search(req.model_copy(update={"provider": p})) for p in state["selected"]]
    # Reserve the strongest hit from each selected provider before filling remaining slots.
    candidates = [g[0] for g in groups if g]
    rest = [h for g in groups for h in g[1:]]
    score = lambda h: h.get("relevance", h["score"])
    candidates.sort(key=score, reverse=True)
    candidates.extend(sorted(rest, key=score, reverse=True))
    return {"hits": candidates[:req.top_k],
            "checked": [p or "selected file" for p in state["selected"]]}


def broaden(state):
    return {"selected": state["selected"] + state["remaining"], "remaining": []}


def decide(state):
    hits = state["hits"]
    if state["remaining"] and (not hits or max(h["score"] for h in hits) < 0.32):
        return "broaden"
    return END


builder = StateGraph(Route)
builder.add_node("choose", choose)
builder.add_node("collect", collect)
builder.add_node("broaden", broaden)
builder.add_edge(START, "choose")
builder.add_edge("choose", "collect")
builder.add_conditional_edges("collect", decide, {"broaden": "broaden", END: END})
builder.add_edge("broaden", "collect")
graph = builder.compile()


def routed(request):
    return graph.invoke({"request": request})
