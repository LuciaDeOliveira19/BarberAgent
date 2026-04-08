"""
Eval Runner — runs YAML datasets against the real agent graph
and reports scores by metric.

Usage:
    python -m app.evals.runner                     # all datasets
    python -m app.evals.runner --dataset booking   # only booking_cases.yaml
    python -m app.evals.runner --dataset conflict
    python -m app.evals.runner --dataset ambiguity
    python -m app.evals.runner --verbose           # detailed by metric and case

Requirement:
    GROQ_API_KEY must be set in the environment or in .env
    The runner creates an isolated temporary SQLite and pre-loads it with seed data.
"""

import argparse
import os
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from app.evals.scorers import aggregate, score_case

DATASETS_DIR = Path(__file__).parent / "datasets"
DATASET_FILES: Dict[str, Path] = {
    "booking":   DATASETS_DIR / "booking_cases.yaml",
    "conflict":  DATASETS_DIR / "conflict_cases.yaml",
    "ambiguity": DATASETS_DIR / "ambiguity_cases.yaml",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_dataset(path: Path) -> List[Dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data.get("cases", [])


def _setup_isolated_db(tmp_dir: str) -> None:
    """
    Monkeypatches DB_PATH and initialises a fresh SQLite with seed data.
    Must be called before any repository or graph code is executed.
    """
    import app.data.repositories as repo_module

    db_path = os.path.join(tmp_dir, "eval.db")
    repo_module.DB_PATH = db_path

    from app.data.repositories import init_db
    from app.data.seed import seed_if_empty

    init_db()
    seed_if_empty()


def _build_graph():
    from app.dependencies import build_dependencies
    from app.graph.graph import build_agent_graph

    deps = build_dependencies()
    return build_agent_graph(deps)


def _run_case(graph, case: Dict[str, Any]) -> Dict[str, Any]:
    initial_state = {
        "session_id":    str(uuid.uuid4()),
        "user_input":    case["input"],
        "short_history": [],
        "session_context": case.get("session_context") or {},
    }
    return graph.invoke(initial_state)


def _check_llm_available() -> bool:
    return bool(os.getenv("GROQ_API_KEY") or os.getenv("OPENAI_API_KEY"))


# ---------------------------------------------------------------------------
# Per-dataset runner
# ---------------------------------------------------------------------------

def run_dataset(
    name: str,
    path: Path,
    graph,
    verbose: bool,
) -> Dict[str, Any]:
    cases = _load_dataset(path)
    if not cases:
            print(f"  [SKIP] {name}: empty dataset")

    results: List[Dict[str, Any]] = []

    for case in cases:
        case_id = case.get("id", "?")
        description = case.get("description", "")
        try:
            result = _run_case(graph, case)
            scores = score_case(result, case.get("expected", {}))
            overall = round(sum(scores.values()) / len(scores), 3)
            status = "PASS" if overall >= 0.8 else "FAIL"
            results.append({
                "id":      case_id,
                "status":  status,
                "overall": overall,
                "scores":  scores,
            })
            symbol = "✓" if status == "PASS" else "✗"
            print(f"    {symbol} [{case_id}] {description[:60]}  (score={overall})")
            if verbose:
                for metric, score in scores.items():
                    bar = "█" * int(score * 10) + "░" * (10 - int(score * 10))
                    print(f"          {metric:<20s} {bar}  {score:.1f}")
        except Exception as exc:
            results.append({
                "id":      case_id,
                "status":  "ERROR",
                "overall": 0.0,
                "error":   str(exc),
            })
            print(f"    ✗ [ERROR] {case_id}: {exc}")

    agg = aggregate([r["scores"] for r in results if "scores" in r])
    return {
        "dataset":   name,
        "cases":     len(cases),
        "results":   results,
        "aggregate": agg,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Salon IA — Eval Runner",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dataset",
        choices=list(DATASET_FILES.keys()),
        help="Dataset to evaluate (default: all)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Show breakdown by metric for each case",
    )
    args = parser.parse_args(argv)

    if not _check_llm_available():
        print(
            "Error: GROQ_API_KEY not found.\n"
            "The eval runner requires access to the real LLM.\n"
            "Set it in .env or as an environment variable."
        )
        return 1

    datasets_to_run = (
        {args.dataset: DATASET_FILES[args.dataset]}
        if args.dataset
        else DATASET_FILES
    )

    all_summaries: List[Dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as tmp_dir:
        print("═" * 56)
        print("  Salon IA — Eval Runner")
        print("═" * 56)
        print("▶ Initializing isolated evaluation database…")
        _setup_isolated_db(tmp_dir)
        print("▶ Building agent graph…")
        graph = _build_graph()
        print()

        for name, path in datasets_to_run.items():
            print(f"── Dataset: {name} " + "─" * (40 - len(name)))
            summary = run_dataset(name, path, graph, args.verbose)
            all_summaries.append(summary)
            agg = summary.get("aggregate", {})
            overall = agg.get("overall", 0.0)
            per_metric = agg.get("metrics", {})
            if per_metric:
                print(f"   Metrics: " + "  ".join(
                    f"{k}={v}" for k, v in per_metric.items()
                ))
            print(f"   Dataset overall score: {overall}\n")

    print("═" * 56)
    print("  RESUMEN FINAL")
    print("═" * 56)
    total_cases = 0
    total_pass  = 0
    for s in all_summaries:
        passes      = sum(1 for r in s["results"] if r.get("status") == "PASS")
        total_cases += s["cases"]
        total_pass  += passes
        overall     = s.get("aggregate", {}).get("overall", 0.0)
        label       = s["dataset"]
        bar         = "█" * passes + "░" * (s["cases"] - passes)
        print(f"  {label:<12s}: {passes}/{s['cases']} PASS  [{bar}]  score={overall}")

    print(f"\n  TOTAL: {total_pass}/{total_cases} PASS")
    return 0 if total_pass == total_cases else 1


if __name__ == "__main__":
    sys.exit(main())
