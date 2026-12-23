import os
import json
import cv2
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.entities import (
    PersonTrack, TrackObservation, GaitSequence, AutoClusterMatch, Video
)
from app.core.file_utils import to_web_url


def _classify_hsv_color_name(bgr_region: np.ndarray) -> str:
    if bgr_region is None or bgr_region.size == 0:
        return "Unknown"
    hsv = cv2.cvtColor(bgr_region, cv2.COLOR_BGR2HSV)
    # Sample center 60% horizontally to reduce background bleed
    h, w = hsv.shape[:2]
    x1, x2 = int(w * 0.2), max(int(w * 0.8), int(w * 0.2) + 1)
    core = hsv[:, x1:x2]
    if core.size == 0:
        core = hsv

    mean_s = float(np.median(core[:, :, 1]))
    mean_v = float(np.median(core[:, :, 2]))
    mean_h = float(np.median(core[:, :, 0]))

    if mean_v < 55:
        return "Black"
    if mean_s < 42:
        if mean_v > 185:
            return "White"
        return "Grey"
    if mean_h < 10 or mean_h >= 165:
        return "Red"
    if mean_h < 25:
        return "Orange/Brown"
    if mean_h < 38:
        return "Yellow"
    if mean_h < 82:
        return "Green"
    if mean_h < 130:
        return "Blue"
    return "Purple"


def _extract_garment_hist(crop_bgr: Optional[np.ndarray]) -> Tuple[Optional[np.ndarray], str, str]:
    if crop_bgr is None or crop_bgr.size == 0 or crop_bgr.shape[0] < 16 or crop_bgr.shape[1] < 8:
        return None, "Unknown", "Unknown"

    resized = cv2.resize(crop_bgr, (64, 128), interpolation=cv2.INTER_AREA)
    upper = resized[int(128 * 0.18):int(128 * 0.55), :]
    lower = resized[int(128 * 0.55):int(128 * 0.92), :]

    upper_name = _classify_hsv_color_name(upper)
    lower_name = _classify_hsv_color_name(lower)

    hsv_u = cv2.cvtColor(upper, cv2.COLOR_BGR2HSV)
    hsv_l = cv2.cvtColor(lower, cv2.COLOR_BGR2HSV)
    hist_u = cv2.calcHist([hsv_u], [0, 1], None, [12, 8], [0, 180, 0, 256]).flatten()
    hist_l = cv2.calcHist([hsv_l], [0, 1], None, [12, 8], [0, 180, 0, 256]).flatten()
    vec = np.concatenate([hist_u, hist_l]).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec = vec / norm
    return vec, upper_name, lower_name


def _cosine_sim(a: Optional[np.ndarray], b: Optional[np.ndarray]) -> float:
    if a is None or b is None or len(a) != len(b) or len(a) == 0:
        return 0.0
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0 or nb == 0:
        return 0.0
    return float(np.clip(np.dot(a, b) / (na * nb), 0.0, 1.0))


class AutoClusterService:
    """
    Automatic / No-Photo Mode:
    Clusters detected people by walking style (gait cadence, speed, temporal oscillation)
    and body shape (height/width aspect ratio profile), then flags pairs that appear at
    different times in DIFFERENT-COLORED clothes yet move with a similar gait and build.
    Returns side-by-side crops for human review.
    """

    @staticmethod
    def _build_track_signature(db: Session, track: PersonTrack) -> Dict[str, Any]:
        obs_list = db.query(TrackObservation).filter(
            TrackObservation.track_id == track.id
        ).order_by(TrackObservation.timestamp_seconds).all()

        aspect_ratios = []
        norm_speeds = []
        heights = []
        for i, o in enumerate(obs_list):
            w = max(1.0, o.bbox_x2 - o.bbox_x1)
            h = max(1.0, o.bbox_y2 - o.bbox_y1)
            aspect_ratios.append(h / w)
            heights.append(h)
            if i > 0:
                p = obs_list[i - 1]
                dt = max(0.05, o.timestamp_seconds - p.timestamp_seconds)
                cx1, cy1 = (p.bbox_x1 + p.bbox_x2) / 2.0, (p.bbox_y1 + p.bbox_y2) / 2.0
                cx2, cy2 = (o.bbox_x1 + o.bbox_x2) / 2.0, (o.bbox_y1 + o.bbox_y2) / 2.0
                dist = float(np.sqrt((cx2 - cx1) ** 2 + (cy2 - cy1) ** 2))
                norm_speeds.append((dist / max(1.0, h)) / dt)

        median_ar = float(np.median(aspect_ratios)) if aspect_ratios else 2.2
        std_ar = float(np.std(aspect_ratios)) if len(aspect_ratios) > 1 else 0.1
        median_speed = float(np.median(norm_speeds)) if norm_speeds else 0.0
        median_height = float(np.median(heights)) if heights else 100.0

        # Gait sequence if stored
        gait_seq = db.query(GaitSequence).filter(GaitSequence.track_id == track.id).first()
        cadence = float(gait_seq.stride_cadence) if gait_seq and gait_seq.stride_cadence else 0.0
        temporal_vec = None
        if gait_seq and gait_seq.sequence_data_json:
            try:
                gdata = json.loads(gait_seq.sequence_data_json)
                tv = gdata.get("temporal_vector")
                if tv:
                    temporal_vec = np.array(tv, dtype=np.float32)
            except Exception:
                temporal_vec = None

        if temporal_vec is None and len(aspect_ratios) >= 3:
            inv_ar = np.array([1.0 / max(0.5, a) for a in aspect_ratios], dtype=np.float32)
            tv = np.interp(np.linspace(0, len(inv_ar) - 1, 30), np.arange(len(inv_ar)), inv_ar).astype(np.float32)
            norm = float(np.linalg.norm(tv))
            temporal_vec = (tv / norm) if norm > 0 else tv

        # Clothing color descriptor
        crop_bgr = None
        if track.best_crop_path and os.path.exists(track.best_crop_path):
            crop_bgr = cv2.imread(track.best_crop_path)
        color_hist, upper_color, lower_color = _extract_garment_hist(crop_bgr)

        # Persist useful descriptors on track
        track.relative_height_ratio = round(median_ar, 2)
        track.dominant_upper_color = upper_color
        track.dominant_lower_color = lower_color

        return {
            "track": track,
            "median_ar": median_ar,
            "std_ar": std_ar,
            "median_speed": median_speed,
            "median_height": median_height,
            "cadence": cadence,
            "temporal_vec": temporal_vec,
            "color_hist": color_hist,
            "upper_color": upper_color,
            "lower_color": lower_color,
            "crop_url": to_web_url(track.best_crop_path),
        }

    @staticmethod
    def run_auto_clustering(
        db: Session,
        investigation_id: str,
        similarity_threshold: float = 0.62,
        color_diff_threshold: float = 0.30,
        min_time_gap_seconds: float = 0.2,
    ) -> Dict[str, Any]:
        tracks = db.query(PersonTrack).filter(
            PersonTrack.investigation_id == investigation_id
        ).order_by(PersonTrack.first_timestamp).all()

        if len(tracks) == 0:
            return {
                "investigation_id": investigation_id,
                "total_tracks": 0,
                "clusters": [],
                "cloth_change_flags": [],
                "message": "No tracked persons found in this investigation. Process a video first.",
                "disclaimer": "Automatic clustering is decision support only — confirm visually using side-by-side crops.",
            }

        # Clear previous auto-cluster results for fresh run
        db.query(AutoClusterMatch).filter(
            AutoClusterMatch.investigation_id == investigation_id
        ).delete()
        db.commit()

        sigs = [AutoClusterService._build_track_signature(db, t) for t in tracks]

        # Union-Find for clustering by walking style + body shape
        parent = list(range(len(sigs)))

        def find(i: int) -> int:
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        def union(i: int, j: int):
            ri, rj = find(i), find(j)
            if ri != rj:
                parent[rj] = ri

        pairwise_matches: List[Dict[str, Any]] = []

        for i in range(len(sigs)):
            for j in range(i + 1, len(sigs)):
                sA, sB = sigs[i], sigs[j]
                tA, tB = sA["track"], sB["track"]

                # Body shape similarity (aspect ratio + height stability)
                ar_diff = abs(sA["median_ar"] - sB["median_ar"])
                ar_sim = float(np.clip(1.0 - (ar_diff / 1.4), 0.0, 1.0))
                std_diff = abs(sA["std_ar"] - sB["std_ar"])
                std_sim = float(np.clip(1.0 - (std_diff / 0.8), 0.0, 1.0))
                body_shape_sim = round(0.75 * ar_sim + 0.25 * std_sim, 3)

                # Walking style similarity (cadence + speed + temporal oscillation vector)
                speed_diff = abs(sA["median_speed"] - sB["median_speed"])
                speed_sim = float(np.clip(1.0 - (speed_diff / 1.2), 0.0, 1.0))
                if sA["cadence"] > 0 and sB["cadence"] > 0:
                    cad_diff = abs(sA["cadence"] - sB["cadence"])
                    cad_sim = float(np.clip(1.0 - (cad_diff / 75.0), 0.0, 1.0))
                else:
                    cad_sim = speed_sim
                tv_sim = _cosine_sim(sA["temporal_vec"], sB["temporal_vec"]) if (
                    sA["temporal_vec"] is not None and sB["temporal_vec"] is not None
                ) else speed_sim
                gait_sim = round(0.35 * tv_sim + 0.35 * speed_sim + 0.30 * cad_sim, 3)

                # Combined walking-style + body-shape score (NO clothing color!)
                combined_score = round(0.55 * gait_sim + 0.45 * body_shape_sim, 3)

                # Clothing color distance (1 - histogram cosine similarity)
                if sA["color_hist"] is not None and sB["color_hist"] is not None:
                    color_sim = _cosine_sim(sA["color_hist"], sB["color_hist"])
                    color_dist = round(1.0 - color_sim, 3)
                else:
                    color_dist = 0.0

                # Temporal separation
                if tA.last_timestamp < tB.first_timestamp:
                    time_gap = round(tB.first_timestamp - tA.last_timestamp, 2)
                elif tB.last_timestamp < tA.first_timestamp:
                    time_gap = round(tA.first_timestamp - tB.last_timestamp, 2)
                else:
                    time_gap = round(abs(tB.first_timestamp - tA.first_timestamp), 2)

                non_overlapping = (tA.last_timestamp < tB.first_timestamp) or (tB.last_timestamp < tA.first_timestamp)
                color_name_diff = (
                    sA["upper_color"] != "Unknown"
                    and sB["upper_color"] != "Unknown"
                    and sA["upper_color"] != sB["upper_color"]
                )
                cloth_change_flagged = bool(
                    combined_score >= similarity_threshold
                    and (color_dist >= color_diff_threshold or color_name_diff)
                    and (non_overlapping or time_gap >= min_time_gap_seconds)
                )

                if combined_score >= similarity_threshold:
                    union(i, j)
                    pairwise_matches.append({
                        "idx_a": i,
                        "idx_b": j,
                        "sA": sA,
                        "sB": sB,
                        "gait_sim": gait_sim,
                        "body_shape_sim": body_shape_sim,
                        "color_dist": color_dist,
                        "combined_score": combined_score,
                        "time_gap": time_gap,
                        "cloth_change_flagged": cloth_change_flagged,
                    })

        # Assign compact 1-indexed cluster IDs
        root_to_cluster: Dict[int, int] = {}
        next_cid = 1
        clusters_map: Dict[int, List[Dict[str, Any]]] = {}

        for idx, s in enumerate(sigs):
            root = find(idx)
            if root not in root_to_cluster:
                root_to_cluster[root] = next_cid
                next_cid += 1
            cid = root_to_cluster[root]
            s["track"].cluster_id = cid
            s["cluster_id"] = cid
            clusters_map.setdefault(cid, []).append(s)

        # Persist flagged pairs and top cluster pairs
        pairwise_matches.sort(key=lambda m: (m["cloth_change_flagged"], m["combined_score"]), reverse=True)
        saved_flags: List[Dict[str, Any]] = []

        for m in pairwise_matches[:30]:
            sA, sB = m["sA"], m["sB"]
            tA, tB = sA["track"], sB["track"]
            cid = sA["cluster_id"]
            if m["cloth_change_flagged"]:
                expl = (
                    f"{int(round(m['combined_score'] * 100))}% movement/body similarity — "
                    f"CLOTH-CHANGE ALERT: Track #{tA.tracker_id} ({sA['upper_color']}/{sA['lower_color']}) and "
                    f"Track #{tB.tracker_id} ({sB['upper_color']}/{sB['lower_color']}) appeared {m['time_gap']:.1f}s apart "
                    f"in different-colored clothing (color diff {round(m['color_dist'] * 100)}%) with similar gait & build."
                )
            else:
                expl = (
                    f"{int(round(m['combined_score'] * 100))}% match, based on walking style ({round(m['gait_sim'] * 100)}%) "
                    f"and body shape ({round(m['body_shape_sim'] * 100)}%)."
                )

            rec = AutoClusterMatch(
                investigation_id=investigation_id,
                video_id=tA.video_id,
                cluster_id=cid,
                track_a_id=tA.id,
                track_b_id=tB.id,
                gait_similarity=m["gait_sim"],
                body_shape_similarity=m["body_shape_sim"],
                clothing_color_distance=m["color_dist"],
                combined_score=m["combined_score"],
                cloth_change_flagged=m["cloth_change_flagged"],
                time_gap_seconds=m["time_gap"],
                explanation=expl,
                review_status="unreviewed",
            )
            db.add(rec)
            db.flush()

            saved_flags.append({
                "id": rec.id,
                "cluster_id": cid,
                "gait_similarity": m["gait_sim"],
                "body_shape_similarity": m["body_shape_sim"],
                "clothing_color_distance": m["color_dist"],
                "combined_score": m["combined_score"],
                "confidence_label": f"{int(round(m['combined_score'] * 100))}% match, based on walking style and body shape",
                "cloth_change_flagged": m["cloth_change_flagged"],
                "time_gap_seconds": m["time_gap"],
                "explanation": expl,
                "review_status": rec.review_status,
                "reviewer_notes": rec.reviewer_notes,
                "track_a": {
                    "id": tA.id,
                    "tracker_id": tA.tracker_id,
                    "first_timestamp": tA.first_timestamp,
                    "last_timestamp": tA.last_timestamp,
                    "upper_color": sA["upper_color"],
                    "lower_color": sA["lower_color"],
                    "cadence": round(sA["cadence"], 1),
                    "aspect_ratio": round(sA["median_ar"], 2),
                    "crop_url": sA["crop_url"],
                },
                "track_b": {
                    "id": tB.id,
                    "tracker_id": tB.tracker_id,
                    "first_timestamp": tB.first_timestamp,
                    "last_timestamp": tB.last_timestamp,
                    "upper_color": sB["upper_color"],
                    "lower_color": sB["lower_color"],
                    "cadence": round(sB["cadence"], 1),
                    "aspect_ratio": round(sB["median_ar"], 2),
                    "crop_url": sB["crop_url"],
                },
            })

        db.commit()

        clusters_out = []
        for cid, members in sorted(clusters_map.items(), key=lambda kv: len(kv[1]), reverse=True):
            unique_colors = sorted({f"{m['upper_color']}/{m['lower_color']}" for m in members})
            clusters_out.append({
                "cluster_id": cid,
                "size": len(members),
                "has_clothing_variation": len({m["upper_color"] for m in members if m["upper_color"] != "Unknown"}) > 1,
                "clothing_variants": unique_colors,
                "members": [
                    {
                        "track_id": m["track"].id,
                        "tracker_id": m["track"].tracker_id,
                        "first_timestamp": m["track"].first_timestamp,
                        "last_timestamp": m["track"].last_timestamp,
                        "upper_color": m["upper_color"],
                        "lower_color": m["lower_color"],
                        "cadence": round(m["cadence"], 1),
                        "aspect_ratio": round(m["median_ar"], 2),
                        "crop_url": m["crop_url"],
                    }
                    for m in members
                ],
            })

        flagged_only = [f for f in saved_flags if f["cloth_change_flagged"]]
        return {
            "investigation_id": investigation_id,
            "total_tracks": len(sigs),
            "cluster_count": len(clusters_out),
            "similarity_threshold": similarity_threshold,
            "color_diff_threshold": color_diff_threshold,
            "clusters": clusters_out,
            "cloth_change_flags": flagged_only,
            "all_pairs": saved_flags,
            "disclaimer": "Automatic clustering flags potential cross-appearance leads based on walking style and body shape. Always verify side-by-side crops manually.",
        }

    @staticmethod
    def list_existing_matches(db: Session, investigation_id: str) -> List[Dict[str, Any]]:
        matches = db.query(AutoClusterMatch).filter(
            AutoClusterMatch.investigation_id == investigation_id
        ).order_by(AutoClusterMatch.cloth_change_flagged.desc(), AutoClusterMatch.combined_score.desc()).all()

        out = []
        for rec in matches:
            tA = rec.track_a
            tB = rec.track_b
            if not tA or not tB:
                continue
            out.append({
                "id": rec.id,
                "cluster_id": rec.cluster_id,
                "gait_similarity": rec.gait_similarity,
                "body_shape_similarity": rec.body_shape_similarity,
                "clothing_color_distance": rec.clothing_color_distance,
                "combined_score": rec.combined_score,
                "confidence_label": f"{int(round(rec.combined_score * 100))}% match, based on walking style and body shape",
                "cloth_change_flagged": rec.cloth_change_flagged,
                "time_gap_seconds": rec.time_gap_seconds,
                "explanation": rec.explanation,
                "review_status": rec.review_status,
                "reviewer_notes": rec.reviewer_notes,
                "reviewed_by": rec.reviewed_by,
                "track_a": {
                    "id": tA.id,
                    "tracker_id": tA.tracker_id,
                    "first_timestamp": tA.first_timestamp,
                    "last_timestamp": tA.last_timestamp,
                    "upper_color": tA.dominant_upper_color or "Unknown",
                    "lower_color": tA.dominant_lower_color or "Unknown",
                    "aspect_ratio": tA.relative_height_ratio or 2.2,
                    "crop_url": to_web_url(tA.best_crop_path),
                },
                "track_b": {
                    "id": tB.id,
                    "tracker_id": tB.tracker_id,
                    "first_timestamp": tB.first_timestamp,
                    "last_timestamp": tB.last_timestamp,
                    "upper_color": tB.dominant_upper_color or "Unknown",
                    "lower_color": tB.dominant_lower_color or "Unknown",
                    "aspect_ratio": tB.relative_height_ratio or 2.2,
                    "crop_url": to_web_url(tB.best_crop_path),
                },
            })
        return out


auto_cluster_service = AutoClusterService()
