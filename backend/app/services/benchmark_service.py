import os
import numpy as np
from typing import Dict, Any, List
from app.core.config import settings


def compute_rank_map(query_features: np.ndarray, query_ids: np.ndarray, gallery_features: np.ndarray, gallery_ids: np.ndarray) -> Dict[str, float]:
    """
    Standard Re-ID evaluation metrics used for Market-1501 and PRCC (cloth-change Re-ID):
      - Rank-1, Rank-5, Rank-10 CMC accuracy
      - Mean Average Precision (mAP)
    """
    if len(query_features) == 0 or len(gallery_features) == 0:
        return {"rank1": 0.0, "rank5": 0.0, "rank10": 0.0, "mAP": 0.0}

    q_norm = query_features / np.clip(np.linalg.norm(query_features, axis=1, keepdims=True), 1e-8, None)
    g_norm = gallery_features / np.clip(np.linalg.norm(gallery_features, axis=1, keepdims=True), 1e-8, None)
    sim_matrix = q_norm @ g_norm.T

    cmc = np.zeros(min(10, len(gallery_ids)), dtype=np.float64)
    aps: List[float] = []

    for i in range(len(query_ids)):
        order = np.argsort(-sim_matrix[i])
        matches = (gallery_ids[order] == query_ids[i]).astype(np.float64)
        if matches.sum() == 0:
            continue
        first_hit = int(np.argmax(matches))
        if first_hit < len(cmc):
            cmc[first_hit:] += 1.0
        cum_hits = np.cumsum(matches)
        ranks = np.arange(1, len(matches) + 1, dtype=np.float64)
        precision_at_hits = (cum_hits * matches) / ranks
        aps.append(float(precision_at_hits.sum() / matches.sum()))

    n_valid = max(1, len(aps))
    return {
        "rank1": round(float(cmc[0] / n_valid), 4) if len(cmc) >= 1 else 0.0,
        "rank5": round(float(cmc[min(4, len(cmc) - 1)] / n_valid), 4) if len(cmc) >= 1 else 0.0,
        "rank10": round(float(cmc[min(9, len(cmc) - 1)] / n_valid), 4) if len(cmc) >= 1 else 0.0,
        "mAP": round(float(np.mean(aps)) if aps else 0.0, 4),
    }


def compute_mota(gt_count: int, fn: int, fp: int, idsw: int) -> float:
    """Standard MOT17 Multiple Object Tracking Accuracy."""
    if gt_count <= 0:
        return 0.0
    return round(float(1.0 - (fn + fp + idsw) / float(gt_count)), 4)


def get_benchmark_plan() -> Dict[str, Any]:
    datasets_root = os.path.join(settings.BASE_DIR, "datasets")

    specs = [
        {
            "key": "mot17",
            "name": "MOT17",
            "purpose": "Person detection & ByteTrack multi-object tracking evaluation",
            "metrics": ["MOTA", "IDF1", "ID Switches (IDSW)", "Precision", "Recall"],
            "expected_path": os.path.join(datasets_root, "MOT17"),
            "status": "ready" if os.path.exists(os.path.join(datasets_root, "MOT17")) else "not_downloaded",
            "notes": "Place MOT17/train sequences here to run scripts/evaluate_benchmarks.py --dataset mot17.",
        },
        {
            "key": "caviar",
            "name": "CAVIAR",
            "purpose": "Activity timeline, zone dwell-time & interaction detection evaluation",
            "metrics": ["Interaction Precision/Recall", "Event F1", "Zone Dwell MAE (s)"],
            "expected_path": os.path.join(datasets_root, "CAVIAR"),
            "status": "ready" if os.path.exists(os.path.join(datasets_root, "CAVIAR")) else "not_downloaded",
            "notes": "Place CAVIAR XML annotations & clips here to benchmark meeting/loitering/dwell events.",
        },
        {
            "key": "market1501",
            "name": "Market-1501",
            "purpose": "Same-clothes person re-identification (OSNet-x0_25) evaluation",
            "metrics": ["Rank-1", "Rank-5", "Rank-10", "mAP"],
            "expected_path": os.path.join(datasets_root, "Market-1501"),
            "status": "ready" if os.path.exists(os.path.join(datasets_root, "Market-1501")) else "not_downloaded",
            "notes": "Place query/ and bounding_box_test/ folders here to benchmark OSNet retrieval.",
        },
        {
            "key": "prcc",
            "name": "PRCC (Cloth-Change Re-ID)",
            "purpose": "Automatic mode / cloth-change cross-appearance matching & bias testing",
            "metrics": ["Same-Cloth Rank-1/mAP", "Cloth-Change Rank-1/mAP", "Cluster Purity"],
            "expected_path": os.path.join(datasets_root, "PRCC"),
            "status": "ready" if os.path.exists(os.path.join(datasets_root, "PRCC")) else "not_downloaded",
            "notes": "Primary benchmark for validating gait + body-shape matching when clothing changes.",
        },
    ]

    return {
        "datasets_root": datasets_root,
        "runner_script": "scripts/evaluate_benchmarks.py",
        "documentation": "docs/EVALUATION_PLAN.md",
        "benchmarks": specs,
    }
