"""
VisionTrace AI — Development & Evaluation Benchmark Runner
Supports standard metrics for:
  - MOT17      (MOTA, IDSW, Precision, Recall)
  - CAVIAR     (Event F1, Interaction Precision/Recall, Zone Dwell MAE)
  - Market-1501 (Rank-1, Rank-5, Rank-10, mAP)
  - PRCC       (Same-Cloth & Cloth-Change Rank-1, mAP)

Usage:
    set PYTHONPATH=backend
    python scripts/evaluate_benchmarks.py --dataset all
"""
import os
import sys
import json
import argparse
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from app.services.benchmark_service import get_benchmark_plan, compute_rank_map, compute_mota


def run_synthetic_sanity_check() -> dict:
    """Verifies metric calculators independently even before datasets are downloaded."""
    rng = np.random.default_rng(42)
    ids = np.arange(10)
    q = rng.normal(size=(10, 64)).astype(np.float32)
    g = q + 0.05 * rng.normal(size=(10, 64)).astype(np.float32)
    reid_metrics = compute_rank_map(q, ids, g, ids)
    mota = compute_mota(gt_count=100, fn=4, fp=3, idsw=1)
    return {"synthetic_reid_check": reid_metrics, "synthetic_mota_check": mota}


def main():
    parser = argparse.ArgumentParser(description="VisionTrace AI Benchmark Evaluator")
    parser.add_argument("--dataset", choices=["all", "mot17", "caviar", "market1501", "prcc"], default="all")
    args = parser.parse_args()

    plan = get_benchmark_plan()
    sanity = run_synthetic_sanity_check()
    report = {
        "datasets_root": plan["datasets_root"],
        "selected": args.dataset,
        "sanity_checks": sanity,
        "benchmarks": [],
    }

    for b in plan["benchmarks"]:
        if args.dataset != "all" and b["key"] != args.dataset:
            continue
        report["benchmarks"].append({
            "dataset": b["name"],
            "status": b["status"],
            "metrics": b["metrics"],
            "expected_path": b["expected_path"],
            "notes": b["notes"],
        })

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
