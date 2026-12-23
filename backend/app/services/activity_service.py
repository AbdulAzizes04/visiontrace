import json
import numpy as np
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.entities import ActivityEvent, PersonTrack, TrackObservation

class ActivityExtractionService:
    @staticmethod
    def analyze_track_body_language(obs_list: List[Any], crop_img: Optional[np.ndarray] = None) -> Dict[str, Any]:
        """
        Analyzes track kinematics and pose geometry to classify behavioral body language:
        - Crouching / low posture (perimeter breach / intrusion)
        - Stationary rummaging / looting (high upper-body activity while stationary)
        - Hurried / rapid fleeing (accelerated flight velocity)
        - Normal walking / patrolling
        """
        if not obs_list:
            return {
                "body_language_score": 0.50,
                "primary_behavior": "Unobserved",
                "behavior_tags": ["unobserved"],
                "crouching_detected": False,
                "fleeing_detected": False,
                "rummaging_detected": False,
                "median_speed_px_sec": 0.0,
                "median_aspect_ratio": 2.2,
                "details": "Insufficient observations."
            }

        aspect_ratios = []
        speeds = []
        for i in range(len(obs_list)):
            obs = obs_list[i]
            x1 = getattr(obs, "bbox_x1", None)
            if x1 is None and isinstance(obs, dict):
                bbox = obs.get("bbox", [0, 0, 0, 0])
                x1, y1, x2, y2 = bbox[0], bbox[1], bbox[2], bbox[3]
                ts = obs.get("timestamp_seconds", 0.0)
            else:
                x1 = getattr(obs, "bbox_x1", 0.0)
                y1 = getattr(obs, "bbox_y1", 0.0)
                x2 = getattr(obs, "bbox_x2", 0.0)
                y2 = getattr(obs, "bbox_y2", 0.0)
                ts = getattr(obs, "timestamp_seconds", 0.0)

            w = max(1.0, float(x2 - x1))
            h = max(1.0, float(y2 - y1))
            aspect_ratios.append(h / w)

            if i > 0:
                prev = obs_list[i - 1]
                px1 = getattr(prev, "bbox_x1", None)
                if px1 is None and isinstance(prev, dict):
                    p_bbox = prev.get("bbox", [0, 0, 0, 0])
                    px1, py1, px2, py2 = p_bbox[0], p_bbox[1], p_bbox[2], p_bbox[3]
                    pts = prev.get("timestamp_seconds", 0.0)
                else:
                    px1 = getattr(prev, "bbox_x1", 0.0)
                    py1 = getattr(prev, "bbox_y1", 0.0)
                    px2 = getattr(prev, "bbox_x2", 0.0)
                    py2 = getattr(prev, "bbox_y2", 0.0)
                    pts = getattr(prev, "timestamp_seconds", 0.0)

                dt = max(0.08, float(ts - pts))
                cp = ((float(px1) + float(px2)) / 2.0, (float(py1) + float(py2)) / 2.0)
                cc = ((float(x1) + float(x2)) / 2.0, (float(y1) + float(y2)) / 2.0)
                dist = float(np.sqrt((cc[0] - cp[0])**2 + (cc[1] - cp[1])**2))
                speeds.append(dist / dt)

        median_ar = float(np.median(aspect_ratios)) if aspect_ratios else 2.2
        min_ar = float(np.min(aspect_ratios)) if aspect_ratios else 2.2
        median_speed = float(np.median(speeds)) if speeds else 0.0
        max_speed = float(np.max(speeds)) if speeds else 0.0

        # Behavioral markers
        crouching = (min_ar < 1.95) or (median_ar < 2.05)
        fleeing = (max_speed > 140.0) or (median_speed > 110.0)
        rummaging = (median_speed < 45.0) and len(obs_list) >= 8

        tags = []
        if crouching:
            tags.append("Cautious Crouching Entry")
        if rummaging:
            tags.append("Stationary Rummaging")
        if fleeing:
            tags.append("Hurried Fleeing")
        if not tags:
            tags.append("Steady Locomotion")

        # Criminal intrusion behavior score:
        # Intruders in house robbery typically exhibit crouching entry, stationary rummaging, and/or rapid flight
        behavior_score = 0.50
        if crouching and rummaging:
            behavior_score = 0.88
        elif crouching and fleeing:
            behavior_score = 0.85
        elif rummaging or crouching:
            behavior_score = 0.80
        elif fleeing:
            behavior_score = 0.74

        primary_b = "Stationary Rummaging" if rummaging else ("Cautious Crouching Entry" if crouching else ("Hurried Fleeing" if fleeing else "Standard Movement"))

        return {
            "body_language_score": round(behavior_score, 3),
            "primary_behavior": primary_b,
            "behavior_tags": tags,
            "crouching_detected": crouching,
            "fleeing_detected": fleeing,
            "rummaging_detected": rummaging,
            "median_speed_px_sec": round(median_speed, 1),
            "median_aspect_ratio": round(median_ar, 2),
            "details": f"Body language exhibits {primary_b} (aspect ratio {median_ar:.2f}, median speed {median_speed:.1f} px/s)."
        }

    @staticmethod
    def extract_events_for_video(db: Session, video_id: str, investigation_id: str) -> List[ActivityEvent]:

        """
        Extracts chronological activity events from tracked person observations for a video.
        """
        # Delete existing events for this video to allow idempotent re-runs
        db.query(ActivityEvent).filter(ActivityEvent.video_id == video_id).delete()
        db.commit()

        tracks = db.query(PersonTrack).filter(PersonTrack.video_id == video_id).all()
        created_events: List[ActivityEvent] = []

        all_observations_by_time: Dict[float, List[TrackObservation]] = {}

        for track in tracks:
            obs_list = db.query(TrackObservation).filter(
                TrackObservation.track_id == track.id
            ).order_by(TrackObservation.timestamp_seconds).all()

            if not obs_list:
                continue

            # 1. First Appearance
            first_obs = obs_list[0]
            first_event = ActivityEvent(
                investigation_id=investigation_id,
                video_id=video_id,
                track_id=track.id,
                event_type="first_appearance",
                timestamp_seconds=round(first_obs.timestamp_seconds, 2),
                duration_seconds=0.0,
                confidence=1.0,
                method="directly_observed",
                details_json=json.dumps({
                    "tracker_id": track.tracker_id,
                    "location_bbox": [first_obs.bbox_x1, first_obs.bbox_y1, first_obs.bbox_x2, first_obs.bbox_y2],
                    "description": f"Person track #{track.tracker_id} first observed in frame {first_obs.frame_number}."
                })
            )
            created_events.append(first_event)

            # 2. Movement Classification (Standing / Walking / Running)
            if len(obs_list) >= 3:
                speeds = []
                for i in range(1, len(obs_list)):
                    prev = obs_list[i-1]
                    curr = obs_list[i]
                    dt = max(0.1, curr.timestamp_seconds - prev.timestamp_seconds)
                    c_prev = ((prev.bbox_x1 + prev.bbox_x2) / 2.0, (prev.bbox_y1 + prev.bbox_y2) / 2.0)
                    c_curr = ((curr.bbox_x1 + curr.bbox_x2) / 2.0, (curr.bbox_y1 + curr.bbox_y2) / 2.0)
                    dist = ((c_curr[0] - c_prev[0])**2 + (c_curr[1] - c_prev[1])**2)**0.5
                    speeds.append(dist / dt)

                median_speed = float(np.median(speeds)) if speeds else 0.0
                duration = round(obs_list[-1].timestamp_seconds - obs_list[0].timestamp_seconds, 2)

                if median_speed > 160.0:
                    mov_type = "running"
                    desc = f"Track #{track.tracker_id} showed elevated 2D displacement velocity (~{median_speed:.1f} px/s) consistent with rapid movement."
                elif median_speed > 25.0:
                    mov_type = "walking"
                    desc = f"Track #{track.tracker_id} engaged in steady walking trajectory (~{median_speed:.1f} px/s)."
                else:
                    mov_type = "standing"
                    desc = f"Track #{track.tracker_id} remained stationary in camera view."

                mov_event = ActivityEvent(
                    investigation_id=investigation_id,
                    video_id=video_id,
                    track_id=track.id,
                    event_type=mov_type,
                    timestamp_seconds=round(first_obs.timestamp_seconds, 2),
                    duration_seconds=duration,
                    confidence=0.85,
                    method="rule_derived",
                    details_json=json.dumps({
                        "tracker_id": track.tracker_id,
                        "median_speed_px_sec": round(median_speed, 1),
                        "duration_sec": duration,
                        "description": desc,
                        "disclaimer": "Trajectory velocity is computed in 2D image coordinates and does not represent calibrated real-world metric speed."
                    })
                )
                created_events.append(mov_event)

            # 3. Last Appearance
            if len(obs_list) > 1:
                last_obs = obs_list[-1]
                last_event = ActivityEvent(
                    investigation_id=investigation_id,
                    video_id=video_id,
                    track_id=track.id,
                    event_type="last_appearance",
                    timestamp_seconds=round(last_obs.timestamp_seconds, 2),
                    duration_seconds=0.0,
                    confidence=1.0,
                    method="directly_observed",
                    details_json=json.dumps({
                        "tracker_id": track.tracker_id,
                        "location_bbox": [last_obs.bbox_x1, last_obs.bbox_y1, last_obs.bbox_x2, last_obs.bbox_y2],
                        "description": f"Person track #{track.tracker_id} last observed in frame {last_obs.frame_number}."
                    })
                )
                created_events.append(last_event)

            # Collect observations for proximity checking
            for obs in obs_list:
                ts_key = round(obs.timestamp_seconds, 1)
                all_observations_by_time.setdefault(ts_key, []).append(obs)

        # 4. Detect Possible Proximity & Interactions across tracks
        for ts_key, obs_group in all_observations_by_time.items():
            if len(obs_group) >= 2:
                for i in range(len(obs_group)):
                    for j in range(i + 1, len(obs_group)):
                        obsA = obs_group[i]
                        obsB = obs_group[j]
                        if obsA.track_id == obsB.track_id:
                            continue
                        cA = ((obsA.bbox_x1 + obsA.bbox_x2) / 2.0, (obsA.bbox_y1 + obsA.bbox_y2) / 2.0)
                        cB = ((obsB.bbox_x1 + obsB.bbox_x2) / 2.0, (obsB.bbox_y1 + obsB.bbox_y2) / 2.0)
                        dist = ((cA[0] - cB[0])**2 + (cA[1] - cB[1])**2)**0.5
                        if dist < 85.0:  # In close proximity
                            trackA = db.query(PersonTrack).filter(PersonTrack.id == obsA.track_id).first()
                            trackB = db.query(PersonTrack).filter(PersonTrack.id == obsB.track_id).first()
                            if trackA and trackB:
                                prox_event = ActivityEvent(
                                    investigation_id=investigation_id,
                                    video_id=video_id,
                                    track_id=trackA.id,
                                    event_type="proximity",
                                    timestamp_seconds=round(ts_key, 2),
                                    duration_seconds=1.0,
                                    confidence=0.85,
                                    method="rule_derived",
                                    details_json=json.dumps({
                                        "tracker_id": trackA.tracker_id,
                                        "interacting_tracker_id": trackB.tracker_id,
                                        "distance_px": round(dist, 1),
                                        "description": f"Track #{trackA.tracker_id} and Track #{trackB.tracker_id} observed in close spatial proximity ({dist:.1f}px apart)."
                                    })
                                )
                                created_events.append(prox_event)
                                break  # limit duplicate proximity events per timestamp

        # Bulk save
        db.add_all(created_events)
        db.commit()
        return created_events

activity_service = ActivityExtractionService()
