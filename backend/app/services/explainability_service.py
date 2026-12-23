import os
import cv2
import numpy as np
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from app.models.entities import PersonTrack, AppearanceEmbedding, GaitSequence
from app.core.file_utils import to_web_url


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        return float(val)
    except Exception:
        return None


def build_explainability_breakdown(
    search_type: str,
    total_score: float,
    body_score: Optional[float] = None,
    face_score: Optional[float] = None,
    gait_score: Optional[float] = None,
    height_score: Optional[float] = None,
    text_score: Optional[float] = None,
    face_status: Optional[str] = None,
    gait_status: Optional[str] = None,
    height_status: Optional[str] = None,
    confidence_label: Optional[str] = None,
    explanation: Optional[str] = None,
    query_text: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Produces a structured, transparent Explainable AI breakdown for any
    photo or text suspect match candidate. All outputs are decision support only.
    """
    total_pct = round(float(total_score or 0.0) * 100, 1)
    factors: List[Dict[str, Any]] = []
    limitations: List[str] = []

    if search_type == "text":
        raw_text = _safe_float(text_score if text_score is not None else total_score) or 0.0
        exp_text = explanation or ""
        is_clip = ("heuristic" not in exp_text.lower()) and (
            "CLIP" in exp_text or (confidence_label is not None and "(CLIP)" in confidence_label)
        )
        method_label = "OpenAI CLIP ViT-B/32 Semantic Match" if is_clip else "Offline Clothing Color Heuristic"
        factors.append({
            "key": "text",
            "name": "Text Description (CLIP)" if is_clip else "Clothing Color Coverage",
            "available": True,
            "raw_score": round(raw_text * 100, 1),
            "base_weight": 100.0,
            "effective_weight": 100.0,
            "contribution_pts": round(raw_text * 100, 1),
            "status": "active",
            "reason": exp_text.replace("Decision support only — does not prove identity.", "").strip()
            or f"Matched against query '{query_text or ''}'.",
        })
        if not is_clip:
            limitations.append("CLIP neural model was offline; score comes from torso/garment HSV color coverage only.")
        limitations.append("Text/color matching finds visually compatible leads only, never legal proof of identity.")
        summary = (
            f"{total_pct:.0f}% match driven 100% by {method_label.lower()}"
            + (f" for '{query_text}'." if query_text else ".")
        )
        return {
            "method_label": method_label,
            "final_score_pct": total_pct,
            "summary": summary,
            "factors": factors,
            "limitations": limitations,
            "is_decision_support_only": True,
        }

    # Multi-modal Photo Fusion Breakdown (Face 40%, Body 35%, Gait 15%, Height 10%)
    specs = [
        ("face", "Face (FaceNet)", 0.40, _safe_float(face_score), face_status),
        ("body", "Body Appearance (OSNet)", 0.35, _safe_float(body_score), "active"),
        ("gait", "Gait (Walking Style)", 0.15, _safe_float(gait_score), gait_status),
        ("height", "Height Proportion", 0.10, _safe_float(height_score), height_status),
    ]

    # Treat DB default 0.0 as unavailable when status explicitly says skipped/unavailable
    normalized: List[Tuple[str, str, float, Optional[float], Optional[str]]] = []
    for key, name, bw, sc, st in specs:
        st_low = (st or "").lower()
        unavailable = sc is None or (
            key != "body"
            and sc <= 0.0
            and st_low in ("", "not_detected", "unavailable", "not_provided", "insufficient_frames", "stationary_track", "not_applicable")
        )
        if key == "body" and sc is None:
            unavailable = True
        normalized.append((key, name, bw, None if unavailable else sc, st))

    total_active_w = sum(bw for _, _, bw, sc, _ in normalized if sc is not None)
    active_desc: List[str] = []

    skip_reason_map = {
        "face": {
            "not_detected": "No clear frontal face detected in track crop or probe photo.",
            "unavailable": "Face model or clear face region unavailable.",
            "not_applicable": "Not applicable for this search mode.",
        },
        "gait": {
            "insufficient_frames": "Track duration was too short (<2.0s walking) for reliable gait cadence.",
            "stationary_track": "Subject stayed mostly stationary; walking gait could not be measured.",
            "not_provided": "No reference walking clip supplied for gait comparison.",
            "unavailable": "Gait sequence unavailable for this track.",
        },
        "height": {
            "not_provided": "No reference height supplied by reviewer.",
            "unavailable": "Camera perspective did not support reliable height estimation.",
        },
    }

    for key, name, bw, sc, st in normalized:
        if sc is not None and total_active_w > 0:
            eff_w = bw / total_active_w
            pts = sc * eff_w * 100.0
            factors.append({
                "key": key,
                "name": name,
                "available": True,
                "raw_score": round(sc * 100, 1),
                "base_weight": round(bw * 100, 1),
                "effective_weight": round(eff_w * 100, 1),
                "contribution_pts": round(pts, 1),
                "status": "active",
                "reason": f"Scored {round(sc * 100)}% with {round(eff_w * 100)}% effective weight (+{pts:.1f} pts).",
            })
            active_desc.append(f"{name.split(' (')[0]} ({round(eff_w * 100)}%)")
        else:
            st_key = (st or "unavailable").lower()
            reason = skip_reason_map.get(key, {}).get(st_key, f"Signal unavailable ({st or 'not recorded'}) — weight redistributed.")
            factors.append({
                "key": key,
                "name": name,
                "available": False,
                "raw_score": None,
                "base_weight": round(bw * 100, 1),
                "effective_weight": 0.0,
                "contribution_pts": 0.0,
                "status": "skipped",
                "reason": reason,
            })
            limitations.append(f"{name.split(' (')[0]} skipped: {reason}")

    limitations.append("Multi-modal confidence is an investigative lead requiring human corroboration, not proof.")
    summary = (
        f"{total_pct:.0f}% match combining {', '.join(active_desc)} "
        f"(base weights re-normalized over available signals)."
        if active_desc
        else f"{total_pct:.0f}% match from stored evidence metadata."
    )
    return {
        "method_label": "Multi-Modal Weighted Fusion",
        "final_score_pct": total_pct,
        "summary": summary,
        "factors": factors,
        "limitations": limitations,
        "is_decision_support_only": True,
    }


def _tracks_overlap(t1: PersonTrack, t2: PersonTrack, tolerance_s: float = 0.25) -> bool:
    """Cannot-link constraint: tracks present at the same instant cannot be the same person."""
    overlap = min(float(t1.last_timestamp), float(t2.last_timestamp)) - max(float(t1.first_timestamp), float(t2.first_timestamp))
    return overlap > tolerance_s


def _compute_track_centroid(db: Session, track: PersonTrack) -> Optional[np.ndarray]:
    embs = db.query(AppearanceEmbedding).filter(
        AppearanceEmbedding.track_id == track.id,
        AppearanceEmbedding.embedding_type == "reid",
    ).all()
    if not embs:
        embs = db.query(AppearanceEmbedding).filter(
            AppearanceEmbedding.track_id == track.id
        ).all()
    if not embs:
        return None
    vecs = [np.frombuffer(e.vector_blob, dtype=np.float32) for e in embs if e.vector_blob]
    if not vecs:
        return None
    first_shape = vecs[0].shape
    vecs = [v for v in vecs if v.shape == first_shape]
    if not vecs:
        return None
    centroid = np.mean(vecs, axis=0)
    norm = float(np.linalg.norm(centroid))
    if norm <= 1e-6:
        return None
    return centroid / norm


def group_unique_persons(
    db: Session,
    investigation_id: str,
    similarity_threshold: float = 0.78,
) -> Dict[str, Any]:
    """
    Non-destructive cross-track grouping.
    Preserves all raw ByteTrack IDs untouched while grouping non-overlapping tracks
    whose OSNet Re-ID embeddings exceed similarity_threshold as probable re-entries
    of the same unique person (human verification required).
    """
    tracks = db.query(PersonTrack).filter(
        PersonTrack.investigation_id == investigation_id
    ).order_by(PersonTrack.first_timestamp).all()

    if not tracks:
        return {
            "similarity_threshold": similarity_threshold,
            "total_raw_tracks": 0,
            "total_unique_persons": 0,
            "person_groups": [],
            "duplicate_track_links": [],
            "disclaimer": "Cross-track person grouping is decision support only — confirm visually before treating tracks as the same person.",
        }

    centroids: Dict[str, Optional[np.ndarray]] = {t.id: _compute_track_centroid(db, t) for t in tracks}
    gait_rows = db.query(GaitSequence).filter(
        GaitSequence.track_id.in_([t.id for t in tracks])
    ).all()
    gait_map: Dict[str, GaitSequence] = {g.track_id: g for g in gait_rows}

    # Build candidate pairs (non-overlapping only, similarity >= threshold)
    pair_links: List[Dict[str, Any]] = []
    sim_lookup: Dict[Tuple[str, str], float] = {}
    for i in range(len(tracks)):
        for j in range(i + 1, len(tracks)):
            t1, t2 = tracks[i], tracks[j]
            if _tracks_overlap(t1, t2):
                continue
            c1, c2 = centroids.get(t1.id), centroids.get(t2.id)
            if c1 is None or c2 is None or c1.shape != c2.shape:
                continue
            sim = float(np.dot(c1, c2))
            key = (t1.id, t2.id) if t1.id < t2.id else (t2.id, t1.id)
            sim_lookup[key] = sim
            if sim >= similarity_threshold:
                gap = max(0.0, max(float(t1.first_timestamp), float(t2.first_timestamp)) - min(float(t1.last_timestamp), float(t2.last_timestamp)))
                g1, g2 = gait_map.get(t1.id), gait_map.get(t2.id)
                cad1 = float(g1.stride_cadence or 0.0) if (g1 and g1.quality_status == "valid_sequence") else 0.0
                cad2 = float(g2.stride_cadence or 0.0) if (g2 and g2.quality_status == "valid_sequence") else 0.0
                cad_delta = round(abs(cad1 - cad2), 1) if (cad1 > 0 and cad2 > 0) else None
                cad_note = f" Cadence delta: {cad_delta:.1f} spm ({cad1:.1f} vs {cad2:.1f})." if cad_delta is not None else ""
                pair_links.append({
                    "track_a_id": t1.id,
                    "track_b_id": t2.id,
                    "tracker_a": int(t1.tracker_id),
                    "tracker_b": int(t2.tracker_id),
                    "similarity": round(sim, 3),
                    "similarity_pct": int(round(sim * 100)),
                    "cadence_delta_spm": cad_delta,
                    "time_gap_seconds": round(gap, 1),
                    "t_a_in": round(float(t1.first_timestamp), 2),
                    "t_a_out": round(float(t1.last_timestamp), 2),
                    "t_b_in": round(float(t2.first_timestamp), 2),
                    "t_b_out": round(float(t2.last_timestamp), 2),
                    "reason": f"Non-overlapping appearances ({gap:.1f}s apart) with {int(round(sim * 100))}% OSNet body similarity.{cad_note}",
                })

    pair_links.sort(key=lambda x: x["similarity"], reverse=True)

    # Complete-link greedy grouping so every track in a group is non-overlapping
    # and exceeds threshold with every existing member (prevents accidental chaining)
    track_by_id = {t.id: t for t in tracks}
    groups: List[List[PersonTrack]] = []
    assigned: Dict[str, int] = {}

    for link in pair_links:
        a_id, b_id = link["track_a_id"], link["track_b_id"]
        ga, gb = assigned.get(a_id), assigned.get(b_id)
        if ga is None and gb is None:
            idx = len(groups)
            groups.append([track_by_id[a_id], track_by_id[b_id]])
            assigned[a_id] = idx
            assigned[b_id] = idx
        elif ga is not None and gb is None:
            cand_t = track_by_id[b_id]
            ok = all(
                (not _tracks_overlap(m, cand_t))
                and sim_lookup.get((m.id, cand_t.id) if m.id < cand_t.id else (cand_t.id, m.id), 0.0) >= similarity_threshold
                for m in groups[ga]
            )
            if ok:
                groups[ga].append(cand_t)
                assigned[b_id] = ga
        elif ga is None and gb is not None:
            cand_t = track_by_id[a_id]
            ok = all(
                (not _tracks_overlap(m, cand_t))
                and sim_lookup.get((m.id, cand_t.id) if m.id < cand_t.id else (cand_t.id, m.id), 0.0) >= similarity_threshold
                for m in groups[gb]
            )
            if ok:
                groups[gb].append(cand_t)
                assigned[a_id] = gb

    # Add ungrouped singleton tracks
    for t in tracks:
        if t.id not in assigned:
            idx = len(groups)
            groups.append([t])
            assigned[t.id] = idx

    # Format and rank by appearance count desc, then total visible duration desc
    person_groups_out: List[Dict[str, Any]] = []
    for members in groups:
        members.sort(key=lambda x: float(x.first_timestamp))
        total_dur = sum(max(0.0, float(m.last_timestamp - m.first_timestamp)) for m in members)
        appearances = [
            {
                "track_id": m.id,
                "tracker_id": int(m.tracker_id),
                "video_id": m.video_id,
                "first_timestamp": round(float(m.first_timestamp), 2),
                "last_timestamp": round(float(m.last_timestamp), 2),
                "duration_seconds": round(max(0.0, float(m.last_timestamp - m.first_timestamp)), 2),
                "observation_count": int(m.observation_count or 0),
                "stride_cadence": round(float(gait_map[m.id].stride_cadence or 0.0), 1) if (m.id in gait_map and gait_map[m.id].quality_status == "valid_sequence") else None,
                "gait_status": gait_map[m.id].quality_status if m.id in gait_map else "insufficient_frames",
                "crop_url": to_web_url(m.best_crop_path) if m.best_crop_path else None,
            }
            for m in members
        ]
        # Average internal pairwise similarity
        internal_sims = []
        for i in range(len(members)):
            for j in range(i + 1, len(members)):
                key = (members[i].id, members[j].id) if members[i].id < members[j].id else (members[j].id, members[i].id)
                if key in sim_lookup:
                    internal_sims.append(sim_lookup[key])
        avg_sim = round(float(np.mean(internal_sims)), 3) if internal_sims else 1.0

        person_groups_out.append({
            "appearance_count": len(members),
            "tracker_ids": [int(m.tracker_id) for m in members],
            "total_duration_seconds": round(total_dur, 2),
            "first_seen": round(float(members[0].first_timestamp), 2),
            "last_seen": round(float(members[-1].last_timestamp), 2),
            "avg_similarity_pct": int(round(avg_sim * 100)),
            "primary_crop_url": appearances[0]["crop_url"],
            "appearances": appearances,
            "has_multiple_ids": len(members) > 1,
        })

    person_groups_out.sort(key=lambda g: (g["appearance_count"], g["total_duration_seconds"]), reverse=True)
    for idx, g in enumerate(person_groups_out, start=1):
        g["person_label"] = f"P{idx}"

    return {
        "similarity_threshold": similarity_threshold,
        "total_raw_tracks": len(tracks),
        "total_unique_persons": len(person_groups_out),
        "person_groups": person_groups_out,
        "duplicate_track_links": pair_links,
        "disclaimer": "Cross-track person grouping is decision support only — confirm visually before treating tracks as the same person.",
    }
