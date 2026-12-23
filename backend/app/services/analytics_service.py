import os
import json
import cv2
import numpy as np
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.entities import (
    Investigation, Video, PersonTrack, TrackObservation,
    ActivityEvent, Zone, SuspectSearch, SuspectCandidate, GaitSequence,
    AutoClusterMatch, EvidenceItem, ExtractedFrame
)
from app.core.file_utils import to_web_url
from app.services.explainability_service import build_explainability_breakdown, group_unique_persons


DEFAULT_ZONES = [
    {"name": "Entrance", "x1_pct": 0.0, "y1_pct": 0.0, "x2_pct": 0.28, "y2_pct": 1.0, "color": "#10B981"},
    {"name": "Bench / Waiting Area", "x1_pct": 0.28, "y1_pct": 0.45, "x2_pct": 0.72, "y2_pct": 1.0, "color": "#F59E0B"},
    {"name": "Center Walkway", "x1_pct": 0.28, "y1_pct": 0.0, "x2_pct": 0.72, "y2_pct": 0.55, "color": "#22D3EE"},
    {"name": "Exit Zone", "x1_pct": 0.72, "y1_pct": 0.0, "x2_pct": 1.0, "y2_pct": 1.0, "color": "#F43F5E"},
]

TRACK_COLORS = [
    (238, 211, 34),   # Cyan (BGR)
    (129, 185, 16),   # Emerald
    (11, 158, 245),   # Amber
    (246, 130, 59),   # Blue
    (94, 63, 244),    # Rose
    (247, 85, 168),   # Purple
    (182, 114, 244),  # Pink
    (71, 200, 140),   # Lime
]


class AnalyticsService:
    @staticmethod
    def ensure_default_zones(db: Session, investigation_id: str, video_id: Optional[str] = None) -> List[Zone]:
        existing = db.query(Zone).filter(Zone.investigation_id == investigation_id).all()
        if existing:
            return existing
        created = []
        for dz in DEFAULT_ZONES:
            z = Zone(
                investigation_id=investigation_id,
                video_id=video_id,
                name=dz["name"],
                x1_pct=dz["x1_pct"],
                y1_pct=dz["y1_pct"],
                x2_pct=dz["x2_pct"],
                y2_pct=dz["y2_pct"],
                color=dz["color"],
            )
            db.add(z)
            created.append(z)
        db.commit()
        for z in created:
            db.refresh(z)
        return created

    @staticmethod
    def _load_background_frame(db: Session, video: Optional[Video], width: int = 854, height: int = 480) -> np.ndarray:
        if video:
            frame_rec = db.query(ExtractedFrame).filter(ExtractedFrame.video_id == video.id).first()
            if frame_rec and frame_rec.file_path and os.path.exists(frame_rec.file_path):
                img = cv2.imread(frame_rec.file_path)
                if img is not None:
                    return img
            # Fallback to reading frame directly from video
            if video.file_path and os.path.exists(video.file_path):
                cap = cv2.VideoCapture(video.file_path)
                ret, frame = cap.read()
                cap.release()
                if ret and frame is not None:
                    return frame
            # Check fallback path under BASE_DIR
            norm_p = (video.file_path or "").replace("\\", "/")
            rel_tail = norm_p.split("Code/")[-1] if "Code/" in norm_p else norm_p.lstrip("/\\")
            for cand in [
                os.path.join(settings.BASE_DIR, rel_tail),
                os.path.join(settings.BASE_DIR, "storage", "videos", os.path.basename(video.file_path or "")),
                os.path.join(settings.BASE_DIR, "sample_inputs", "videos", os.path.basename(video.file_path or "")),
            ]:
                if os.path.exists(cand):
                    cap = cv2.VideoCapture(cand)
                    ret, frame = cap.read()
                    cap.release()
                    if ret and frame is not None:
                        return frame
        bg = np.full((height, width, 3), (32, 24, 17), dtype=np.uint8)
        return bg

    @staticmethod
    def _parse_resolution(video: Optional[Video], bg: np.ndarray):
        h, w = bg.shape[:2]
        if video and video.resolution and "x" in video.resolution:
            try:
                rw, rh = video.resolution.lower().split("x")
                rw, rh = int(rw.strip()), int(rh.strip())
                if rw > 0 and rh > 0:
                    return rw, rh
            except Exception:
                pass
        return w, h

    @staticmethod
    def _hex_to_bgr(hex_color: str):
        hx = (hex_color or "#22D3EE").lstrip("#")
        if len(hx) == 6:
            return (int(hx[4:6], 16), int(hx[2:4], 16), int(hx[0:2], 16))
        return (238, 211, 34)

    @staticmethod
    def compute_investigation_analytics(db: Session, investigation_id: str, generate_images: bool = True) -> Dict[str, Any]:
        inv = db.query(Investigation).filter(Investigation.id == investigation_id).first()
        if not inv:
            return {"error": "Investigation not found"}

        video = db.query(Video).filter(Video.investigation_id == investigation_id).first()
        zones = AnalyticsService.ensure_default_zones(db, investigation_id, video.id if video else None)
        tracks = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id).order_by(PersonTrack.first_timestamp).all()

        # Load background frame and coordinate dimensions
        bg_frame = AnalyticsService._load_background_frame(db, video)
        vid_w, vid_h = AnalyticsService._parse_resolution(video, bg_frame)
        img_h, img_w = bg_frame.shape[:2]
        sx = img_w / float(max(1, vid_w))
        sy = img_h / float(max(1, vid_h))

        # Gather observations
        track_obs_map: Dict[str, List[TrackObservation]] = {}
        entry_exit: List[Dict[str, Any]] = []
        dwell_rows: List[Dict[str, Any]] = []
        zone_totals: Dict[str, float] = {z.name: 0.0 for z in zones}
        zone_top_track: Dict[str, Dict[str, Any]] = {}

        # Heatmap accumulation grid
        heat_acc = np.zeros((img_h, img_w), dtype=np.float32)

        gait_map = {
            g.track_id: g
            for g in db.query(GaitSequence).filter(
                GaitSequence.track_id.in_([t.id for t in tracks])
            ).all()
        } if tracks else {}

        for trk in tracks:
            obs_list = db.query(TrackObservation).filter(
                TrackObservation.track_id == trk.id
            ).order_by(TrackObservation.timestamp_seconds).all()
            track_obs_map[trk.id] = obs_list

            g_row = gait_map.get(trk.id)
            duration = max(0.0, float(trk.last_timestamp - trk.first_timestamp))
            entry_exit.append({
                "track_id": trk.id,
                "tracker_id": trk.tracker_id,
                "first_entry": round(float(trk.first_timestamp), 2),
                "last_exit": round(float(trk.last_timestamp), 2),
                "duration_seconds": round(duration, 2),
                "observation_count": trk.observation_count,
                "stride_cadence": round(float(g_row.stride_cadence or 0.0), 1) if (g_row and g_row.quality_status == "valid_sequence") else None,
                "gait_status": g_row.quality_status if g_row else "insufficient_frames",
                "upper_color": trk.dominant_upper_color or "Unknown",
                "lower_color": trk.dominant_lower_color or "Unknown",
                "crop_url": to_web_url(trk.best_crop_path),
                "crop_path": trk.best_crop_path,
            })

            # Dwell time per zone using foot-point (bottom-center of bbox)
            per_zone: Dict[str, float] = {z.name: 0.0 for z in zones}
            for i, obs in enumerate(obs_list):
                fx = ((obs.bbox_x1 + obs.bbox_x2) / 2.0) / float(max(1, vid_w))
                fy = float(obs.bbox_y2) / float(max(1, vid_h))

                # Accumulate heatmap center
                px = int(np.clip(((obs.bbox_x1 + obs.bbox_x2) / 2.0) * sx, 0, img_w - 1))
                py = int(np.clip(((obs.bbox_y1 + obs.bbox_y2) / 2.0) * sy, 0, img_h - 1))
                cv2.circle(heat_acc, (px, py), max(12, int(min(img_w, img_h) * 0.045)), 1.0, -1)

                dt = 0.2
                if i + 1 < len(obs_list):
                    dt = max(0.05, min(2.5, float(obs_list[i + 1].timestamp_seconds - obs.timestamp_seconds)))
                elif i > 0:
                    dt = max(0.05, min(2.5, float(obs.timestamp_seconds - obs_list[i - 1].timestamp_seconds)))

                for z in zones:
                    if z.x1_pct <= fx <= z.x2_pct and z.y1_pct <= fy <= z.y2_pct:
                        per_zone[z.name] += dt

            for z_name, secs in per_zone.items():
                if secs > 0:
                    secs_r = round(secs, 2)
                    zone_totals[z_name] += secs_r
                    dwell_rows.append({
                        "track_id": trk.id,
                        "tracker_id": trk.tracker_id,
                        "zone_name": z_name,
                        "dwell_seconds": secs_r,
                    })
                    prev_top = zone_top_track.get(z_name)
                    if not prev_top or secs_r > prev_top["dwell_seconds"]:
                        zone_top_track[z_name] = {
                            "tracker_id": trk.tracker_id,
                            "track_id": trk.id,
                            "dwell_seconds": secs_r,
                            "first_timestamp": round(float(trk.first_timestamp), 2),
                        }

        # Interactions between people (aggregated from proximity events + direct observation check)
        interactions_map: Dict[tuple, Dict[str, Any]] = {}
        prox_events = db.query(ActivityEvent).filter(
            ActivityEvent.investigation_id == investigation_id,
            ActivityEvent.event_type.in_(["proximity", "interaction", "suspect_supporter_interaction"])
        ).order_by(ActivityEvent.timestamp_seconds).all()

        for ev in prox_events:
            try:
                det = json.loads(ev.details_json) if ev.details_json else {}
            except Exception:
                det = {}
            t1 = det.get("tracker_id")
            t2 = det.get("interacting_tracker_id") or det.get("associate_tracker_id")
            if t1 is None or t2 is None or t1 == t2:
                continue
            pair = (min(int(t1), int(t2)), max(int(t1), int(t2)))
            entry = interactions_map.get(pair)
            if not entry:
                interactions_map[pair] = {
                    "tracker_a": pair[0],
                    "tracker_b": pair[1],
                    "first_timestamp": round(float(ev.timestamp_seconds), 2),
                    "last_timestamp": round(float(ev.timestamp_seconds), 2),
                    "event_count": 1,
                    "min_distance_px": round(float(det.get("distance_px", 0.0)), 1),
                    "interaction_type": ev.event_type,
                    "description": det.get("description", f"Track #{pair[0]} and Track #{pair[1]} observed in proximity."),
                }
            else:
                entry["last_timestamp"] = max(entry["last_timestamp"], round(float(ev.timestamp_seconds), 2))
                entry["event_count"] += 1
                dist = float(det.get("distance_px", 9999.0))
                if dist > 0 and (entry["min_distance_px"] == 0 or dist < entry["min_distance_px"]):
                    entry["min_distance_px"] = round(dist, 1)

        interactions = sorted(
            interactions_map.values(),
            key=lambda x: (x["event_count"], -x["first_timestamp"]),
            reverse=True,
        )

        # Generate visual Heatmap PNG and Movement Paths PNG
        heatmap_path = None
        paths_path = None
        if generate_images:
            out_dir = os.path.join(settings.REPORTS_DIR, "analytics")
            os.makedirs(out_dir, exist_ok=True)
            heatmap_path = os.path.join(out_dir, f"heatmap_{investigation_id}.png")
            paths_path = os.path.join(out_dir, f"paths_{investigation_id}.png")

            # --- Heatmap Overlay ---
            if float(np.max(heat_acc)) > 0:
                blurred = cv2.GaussianBlur(heat_acc, (0, 0), sigmaX=max(10, img_w // 45), sigmaY=max(10, img_h // 45))
                norm = cv2.normalize(blurred, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
                colored = cv2.applyColorMap(norm, cv2.COLORMAP_JET)
                alpha = np.clip((norm.astype(np.float32) / 255.0) * 0.72, 0.0, 0.72)[:, :, None]
                heat_overlay = (bg_frame.astype(np.float32) * (1.0 - alpha) + colored.astype(np.float32) * alpha).astype(np.uint8)
            else:
                heat_overlay = bg_frame.copy()

            # Draw zones on heatmap with crisp dark label backing for readability on bright walls
            for z in zones:
                zx1, zy1 = int(z.x1_pct * img_w), int(z.y1_pct * img_h)
                zx2, zy2 = int(z.x2_pct * img_w), int(z.y2_pct * img_h)
                cv2.rectangle(heat_overlay, (zx1, zy1), (zx2, zy2), (240, 240, 240), 1, cv2.LINE_AA)
                cv2.rectangle(heat_overlay, (zx1 + 2, zy1 + 2), (min(img_w - 2, zx1 + len(z.name) * 8 + 12), zy1 + 22), (16, 16, 20), -1)
                cv2.putText(heat_overlay, z.name, (zx1 + 6, zy1 + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.44, (245, 245, 245), 1, cv2.LINE_AA)
            cv2.rectangle(heat_overlay, (0, img_h - 24), (img_w, img_h), (16, 16, 20), -1)
            cv2.putText(heat_overlay, "HEATMAP LEGEND:  Blue = Brief passage   |   Yellow = Moderate   |   Red = Highest dwell / longest stay", (10, img_h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 235), 1, cv2.LINE_AA)
            cv2.imwrite(heatmap_path, heat_overlay)

            # --- Movement Paths Overlay ---
            paths_img = bg_frame.copy()
            paths_img = (paths_img.astype(np.float32) * 0.52).astype(np.uint8)
            for z in zones:
                zx1, zy1 = int(z.x1_pct * img_w), int(z.y1_pct * img_h)
                zx2, zy2 = int(z.x2_pct * img_w), int(z.y2_pct * img_h)
                zcol = AnalyticsService._hex_to_bgr(z.color)
                cv2.rectangle(paths_img, (zx1, zy1), (zx2, zy2), zcol, 1, cv2.LINE_AA)
                cv2.rectangle(paths_img, (zx1 + 2, zy1 + 2), (min(img_w - 2, zx1 + len(z.name) * 8 + 12), zy1 + 22), (16, 16, 20), -1)
                cv2.putText(paths_img, z.name, (zx1 + 6, zy1 + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.44, zcol, 1, cv2.LINE_AA)

            for idx, trk in enumerate(tracks):
                obs_list = track_obs_map.get(trk.id, [])
                if not obs_list:
                    continue
                color = TRACK_COLORS[idx % len(TRACK_COLORS)]
                pts = []
                for o in obs_list:
                    # Use lower-center point so trajectories stay visible even on close-up cropped clips
                    px = int(np.clip(((o.bbox_x1 + o.bbox_x2) / 2.0) * sx, 0, img_w - 1))
                    py_raw = (o.bbox_y1 * 0.35 + o.bbox_y2 * 0.65)
                    py = int(np.clip(py_raw * sy, 28, img_h - 32))
                    pts.append((px, py))
                for k in range(1, len(pts)):
                    cv2.line(paths_img, pts[k - 1], pts[k], color, 2, cv2.LINE_AA)
                cv2.circle(paths_img, pts[0], 5, (16, 185, 129), -1, cv2.LINE_AA)
                cv2.circle(paths_img, pts[-1], 6, (63, 63, 244), 2, cv2.LINE_AA)
                cv2.putText(paths_img, f"T#{trk.tracker_id}", (pts[0][0] + 6, max(38, pts[0][1] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)
            cv2.rectangle(paths_img, (0, img_h - 24), (img_w, img_h), (16, 16, 20), -1)
            cv2.putText(paths_img, "PATHS LEGEND:  Green dot = First entry   |   Red ring = Last exit   |   Lines = Person trajectory", (10, img_h - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 235), 1, cv2.LINE_AA)
            cv2.imwrite(paths_path, paths_img)

        # Build timeline with thumbnails
        events = db.query(ActivityEvent).filter(
            ActivityEvent.investigation_id == investigation_id
        ).order_by(ActivityEvent.timestamp_seconds).limit(40).all()

        track_crop_lookup = {t.id: t.best_crop_path for t in tracks}
        timeline_items = []
        for ev in events:
            try:
                det = json.loads(ev.details_json) if ev.details_json else {}
            except Exception:
                det = {}
            crop_p = track_crop_lookup.get(ev.track_id)
            timeline_items.append({
                "id": ev.id,
                "timestamp_seconds": round(float(ev.timestamp_seconds), 2),
                "event_type": ev.event_type,
                "tracker_id": det.get("tracker_id", ev.track.tracker_id if ev.track else None),
                "description": det.get("description", ev.event_type.replace("_", " ").title()),
                "method": ev.method,
                "thumbnail_path": crop_p,
                "thumbnail_url": to_web_url(crop_p) if crop_p else None,
            })

        # Zone summary
        zone_summary = []
        for z in zones:
            zone_summary.append({
                "id": z.id,
                "name": z.name,
                "x1_pct": z.x1_pct,
                "y1_pct": z.y1_pct,
                "x2_pct": z.x2_pct,
                "y2_pct": z.y2_pct,
                "color": z.color,
                "total_dwell_seconds": round(zone_totals.get(z.name, 0.0), 2),
                "longest_stay": zone_top_track.get(z.name),
            })

        # Suspect candidates (latest / confirmed)
        latest_search = db.query(SuspectSearch).filter(
            SuspectSearch.investigation_id == investigation_id
        ).order_by(SuspectSearch.created_at.desc()).first()
        search_map = {
            s.id: s for s in db.query(SuspectSearch).filter(SuspectSearch.investigation_id == investigation_id).all()
        }
        search_ids = list(search_map.keys())
        candidates_out = []
        if search_ids:
            cands = db.query(SuspectCandidate).filter(
                SuspectCandidate.search_id.in_(search_ids)
            ).order_by(SuspectCandidate.total_score.desc()).limit(15).all()
            for c in cands:
                trk = c.track
                srch = search_map.get(c.search_id)
                s_type = srch.search_type if srch else "photo"
                s_query = srch.query_text if srch else None
                f_sc = float(c.face_score) if c.face_score is not None else 0.0
                g_sc = float(c.gait_score) if c.gait_score is not None else 0.0
                h_sc = float(c.height_score) if c.height_score is not None else 0.0
                candidates_out.append({
                    "id": c.id,
                    "search_id": c.search_id,
                    "search_type": s_type,
                    "query_text": s_query,
                    "tracker_id": trk.tracker_id if trk else None,
                    "track_id": trk.id if trk else None,
                    "total_score": round(float(c.total_score or 0.0), 3),
                    "body_score": round(float(c.body_score or 0.0), 3),
                    "face_score": round(f_sc, 3),
                    "gait_score": round(g_sc, 3),
                    "height_score": round(h_sc, 3),
                    "text_score": round(float(c.text_score or 0.0), 3),
                    "confidence_label": c.confidence_label or f"{int(round((c.total_score or 0) * 100))}% match",
                    "explanation": c.explanation or "",
                    "explainability": build_explainability_breakdown(
                        search_type=s_type,
                        total_score=float(c.total_score or 0.0),
                        body_score=float(c.body_score or 0.0),
                        face_score=f_sc if f_sc > 0 else None,
                        gait_score=g_sc if g_sc > 0 else None,
                        height_score=h_sc if h_sc > 0 else None,
                        text_score=float(c.text_score or 0.0),
                        face_status="active" if f_sc > 0 else "not_detected",
                        gait_status="active" if g_sc > 0 else "insufficient_frames",
                        height_status="active" if h_sc > 0 else "not_provided",
                        confidence_label=c.confidence_label,
                        explanation=c.explanation,
                        query_text=s_query,
                    ),
                    "review_status": c.review_status,
                    "reviewer_notes": c.reviewer_notes or "",
                    "first_timestamp": round(float(trk.first_timestamp), 2) if trk else 0.0,
                    "last_timestamp": round(float(trk.last_timestamp), 2) if trk else 0.0,
                    "crop_url": to_web_url(trk.best_crop_path) if trk else None,
                })

        # Non-destructive cross-track unique person grouping
        person_grouping = group_unique_persons(db, investigation_id, similarity_threshold=0.78)

        return {
            "investigation": {
                "id": inv.id,
                "title": inv.title,
                "incident_type": inv.incident_type or "General Surveillance",
                "incident_location": inv.incident_location or "Not specified",
                "incident_date": inv.incident_date or inv.created_at.strftime("%Y-%m-%d"),
                "incident_summary": inv.incident_summary or inv.description or "",
                "consent_recorded": bool(inv.consent_recorded),
                "legal_basis": inv.legal_basis or "Authorized Investigative Review (Decision Support Only)",
                "retention_days": inv.retention_days or 90,
                "retention_expires_at": inv.retention_expires_at.strftime("%Y-%m-%d") if inv.retention_expires_at else None,
            },
            "latest_search": {
                "id": latest_search.id,
                "search_type": latest_search.search_type,
                "query_text": latest_search.query_text,
            } if latest_search else None,
            "entry_exit": entry_exit,
            "zones": zone_summary,
            "dwell_by_track_zone": sorted(dwell_rows, key=lambda r: r["dwell_seconds"], reverse=True),
            "interactions": interactions,
            "timeline": timeline_items,
            "suspect_candidates": candidates_out,
            "person_grouping": person_grouping,
            "heatmap_path": heatmap_path,
            "heatmap_url": to_web_url(heatmap_path) if heatmap_path else None,
            "paths_path": paths_path,
            "paths_url": to_web_url(paths_path) if paths_path else None,
        }


analytics_service = AnalyticsService()
