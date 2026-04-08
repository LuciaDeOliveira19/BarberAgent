"""
Scorers for automatic agent evaluation.

Each scorer receives the graph's final state dict and an expected value,
and returns a float in [0.0, 1.0]:
  1.0 = correct / not applicable
  0.0 = incorrect

Usage:
    from app.evals.scorers import score_case, aggregate
"""
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# Individual scorers
# ---------------------------------------------------------------------------

def score_intent(result: Dict[str, Any], expected_intent: Optional[str]) -> float:
    """1.0 if the resolved intent matches the expected one."""
    if expected_intent is None:
        return 1.0
    entities = result.get("resolved_entities") or result.get("extracted_intent") or {}
    actual = entities.get("intent")
    # Intent can arrive as enum ("Intent.create_appointment") or plain string
    if actual and "." in str(actual):
        actual = str(actual).split(".")[-1]
    return 1.0 if actual == expected_intent else 0.0


def score_action(result: Dict[str, Any], expected_action: Optional[str]) -> float:
    """1.0 if selected_action matches the expected value."""
    if expected_action is None:
        return 1.0
    actual = result.get("selected_action")
    return 1.0 if actual == expected_action else 0.0


def score_tool_success(result: Dict[str, Any], expected_success: Optional[bool]) -> float:
    """
    1.0 if the tool result matches expected_success.
    Accepts both the 'success' field (create/reschedule) and 'available' (check_availability).
    Returns 1.0 if expected_success is None (not applicable to the case).
    """
    if expected_success is None:
        return 1.0
    tr = result.get("tool_result") or {}
    if "success" in tr:
        actual = bool(tr["success"])
    elif "available" in tr:
        actual = bool(tr["available"])
    else:
        # No tool_result → the tool was not called; if success was expected, it fails
        return 0.0 if expected_success else 1.0
    return 1.0 if actual == expected_success else 0.0


def score_clarification(result: Dict[str, Any], expected_clarification: Optional[bool]) -> float:
    """1.0 if the presence of pending_clarification matches the expected boolean."""
    if expected_clarification is None:
        return 1.0
    has_clarification = bool(result.get("pending_clarification"))
    return 1.0 if has_clarification == expected_clarification else 0.0


def score_response_keywords(result: Dict[str, Any], keywords: Optional[List[str]]) -> float:
    """Fraction of keywords present in response_text (case-insensitive)."""
    if not keywords:
        return 1.0
    response = (result.get("response_text") or "").lower()
    hits = sum(1 for kw in keywords if kw.lower() in response)
    return hits / len(keywords)


# ---------------------------------------------------------------------------
# Case-level scoring
# ---------------------------------------------------------------------------

def score_case(result: Dict[str, Any], expected: Dict[str, Any]) -> Dict[str, float]:
    """
    Executes all applicable scorers and returns {metric: score}.

    MMetrics with expected=None are omitted from the denominator (they return 1.0 but
    aggregate counts them with full weight — they are trivially satisfied).
    """
    return {
        "intent":            score_intent(result, expected.get("intent")),
        "action":            score_action(result, expected.get("selected_action")),
        "tool_success":      score_tool_success(result, expected.get("tool_success")),
        "clarification":     score_clarification(result, expected.get("clarification_needed")),
        "response_keywords": score_response_keywords(result, expected.get("response_contains")),
    }


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def aggregate(case_scores: List[Dict[str, float]]) -> Dict[str, Any]:
    """
    Calculates the average per metric and the overall average across all cases.

    Returns::
        {
          "overall": 0.87,
          "metrics": {"intent": 1.0, "action": 0.9, ...}
        }
    """
    if not case_scores:
        return {"overall": 0.0, "metrics": {}}
    metrics = list(case_scores[0].keys())
    per_metric = {}
    for m in metrics:
        vals = [s[m] for s in case_scores]
        per_metric[m] = round(sum(vals) / len(vals), 3)
    overall = round(sum(per_metric.values()) / len(per_metric), 3)
    return {"overall": overall, "metrics": per_metric}
