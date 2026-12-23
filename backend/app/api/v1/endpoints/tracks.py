import os
import json
import uuid
import shutil
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
# pyrefly: ignore[missing-import]
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import PersonTrack, TrackObservation, PersonCrop, Video, GaitSequence, User
from app.schemas.all_schemas import TrackResponse, TrackDetailResponse, ObservationResponse
from app.api.deps import get_current_user
from app.core.file_utils import to_web_url
from app.core.config import settings

router = APIRouter()

@router.get("/", response_model=List[TrackResponse])
def list_tracks(
    investigation_id: str,
    video_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(PersonTrack).filter(PersonTrack.investigation_id == investigation_id)
    if video_id:
        query = query.filter(PersonTrack.video_id == video_id)
    tracks = query.order_by(PersonTrack.tracker_id).all()

    results = []
    for trk in tracks:
        video = db.query(Video).filter(Video.id == trk.video_id).first()
        cam_name = video.camera.name if (video and video.camera) else "Default CCTV"
        crop_url = to_web_url(trk.best_crop_path)

        results.append({
            "id": trk.id,
            "video_id": trk.video_id,
            "investigation_id": trk.investigation_id,
            "tracker_id": trk.tracker_id,
            "first_timestamp": trk.first_timestamp,
            "last_timestamp": trk.last_timestamp,
            "observation_count": trk.observation_count,
            "best_crop_url": crop_url,
            "appearance_similarity": trk.appearance_similarity,
            "face_similarity": trk.face_similarity,
            "gait_similarity": trk.gait_similarity,
            "data_quality": trk.data_quality,
            "camera_name": cam_name,
            "created_at": trk.created_at
        })
    return results

@router.get("/video/{video_id}/observations")
def get_video_all_observations(
    video_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    obs = db.query(TrackObservation, PersonTrack.tracker_id).join(
        PersonTrack, TrackObservation.track_id == PersonTrack.id
    ).filter(
        PersonTrack.video_id == video_id
    ).order_by(TrackObservation.timestamp_seconds).all()

    results = []
    for o, tracker_id in obs:
        results.append({
            "id": o.id,
            "track_id": o.track_id,
            "tracker_id": tracker_id,
            "frame_id": o.frame_id,
            "frame_number": o.frame_number,
            "timestamp_seconds": o.timestamp_seconds,
            "bbox": [o.bbox_x1, o.bbox_y1, o.bbox_x2, o.bbox_y2],
            "confidence": o.confidence
        })
    return results

@router.get("/{id}", response_model=TrackDetailResponse)
def get_track_detail(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    trk = db.query(PersonTrack).filter(PersonTrack.id == id).first()
    if not trk:
        raise HTTPException(status_code=404, detail="Person track not found")

    video = db.query(Video).filter(Video.id == trk.video_id).first()
    cam_name = video.camera.name if (video and video.camera) else "Default CCTV"
    crop_url = to_web_url(trk.best_crop_path)

    # Load observations
    obs_list = db.query(TrackObservation).filter(
        TrackObservation.track_id == trk.id
    ).order_by(TrackObservation.timestamp_seconds).all()

    obs_responses = []
    for o in obs_list:
        obs_responses.append({
            "id": o.id,
            "track_id": o.track_id,
            "frame_id": o.frame_id,
            "frame_number": o.frame_number,
            "timestamp_seconds": o.timestamp_seconds,
            "bbox": [o.bbox_x1, o.bbox_y1, o.bbox_x2, o.bbox_y2],
            "confidence": o.confidence
        })

    # Load crops
    crops = db.query(PersonCrop).filter(PersonCrop.track_id == trk.id).all()
    crop_responses = []
    for c in crops:
        crop_responses.append({
            "id": c.id,
            "url": to_web_url(c.file_path),
            "bbox": [c.bbox_x1, c.bbox_y1, c.bbox_x2, c.bbox_y2],
            "quality_score": c.quality_score
        })

    # Gait status
    gait = db.query(GaitSequence).filter(GaitSequence.track_id == trk.id).first()
    gait_status = gait.quality_status if gait else "insufficient_frames"

    return {
        "id": trk.id,
        "video_id": trk.video_id,
        "investigation_id": trk.investigation_id,
        "tracker_id": trk.tracker_id,
        "first_timestamp": trk.first_timestamp,
        "last_timestamp": trk.last_timestamp,
        "observation_count": trk.observation_count,
        "best_crop_url": crop_url,
        "appearance_similarity": trk.appearance_similarity,
        "face_similarity": trk.face_similarity,
        "gait_similarity": trk.gait_similarity,
        "data_quality": trk.data_quality,
        "camera_name": cam_name,
        "created_at": trk.created_at,
        "observations": obs_responses,
        "crops": crop_responses,
        "gait_status": gait_status
    }

@router.get("/{id}/gait")
def get_track_gait(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    trk = db.query(PersonTrack).filter(PersonTrack.id == id).first()
    if not trk:
        raise HTTPException(status_code=404, detail="Track not found")

    gait = db.query(GaitSequence).filter(GaitSequence.track_id == trk.id).first()
    if not gait:
        return {
            "track_id": trk.id,
            "tracker_id": trk.tracker_id,
            "quality_status": "insufficient_frames",
            "frame_count": 0,
            "duration_seconds": 0.0,
            "stride_cadence": 0.0,
            "explanation": "No gait sequence could be calculated for this track."
        }

    seq_data = json.loads(gait.sequence_data_json) if gait.sequence_data_json else {}
    return {
        "track_id": trk.id,
        "tracker_id": trk.tracker_id,
        "quality_status": gait.quality_status,
        "frame_count": gait.frame_count,
        "duration_seconds": gait.duration_seconds,
        "stride_cadence": gait.stride_cadence,
        "explanation": seq_data.get("explanation", ""),
        "is_walking": seq_data.get("is_walking", False)
    }


@router.post("/{id}/gait/compare")
async def compare_track_gait(
    id: str,
    ref_video: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Compares a track's stored kinematic gait sequence against a real uploaded
    2-3s suspect walking video clip. Never fabricates biometric identity scores.
    """
    import numpy as np
    from app.ml.gait.gait_analyzer import gait_analyzer
    from app.services.search_service import SuspectSearchService

    trk = db.query(PersonTrack).filter(PersonTrack.id == id).first()
    if not trk:
        raise HTTPException(status_code=404, detail="Track not found")

    ext = os.path.splitext(ref_video.filename or "")[1].lower()
    if ext not in (".mp4", ".avi", ".mov", ".mkv", ".webm"):
        raise HTTPException(status_code=400, detail="Unsupported video format. Allowed: .mp4, .avi, .mov, .mkv, .webm")

    tmp_dir = os.path.join(settings.BASE_DIR, "storage", "searches")
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, f"gait_ref_{uuid.uuid4().hex[:8]}{ext}")

    try:
        with open(tmp_path, "wb") as buf:
            shutil.copyfileobj(ref_video.file, buf)

        ref_gait = SuspectSearchService._extract_reference_gait_from_video(tmp_path)
    finally:
        if os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except Exception:
                pass

    gait_row = db.query(GaitSequence).filter(GaitSequence.track_id == trk.id).first()
    cand_gait = json.loads(gait_row.sequence_data_json) if (gait_row and gait_row.sequence_data_json) else {
        "is_walking": False,
        "stride_cadence": 0.0,
        "quality_status": "insufficient_frames",
        "explanation": "No stored gait sequence for this track.",
    }

    _, status, explanation = gait_analyzer.compare_gait(cand_gait, ref_gait)

    cand_cad = float(cand_gait.get("stride_cadence", 0.0) or 0.0)
    ref_cad = float(ref_gait.get("stride_cadence", 0.0) or 0.0) if ref_gait else 0.0
    cad_delta = round(abs(cand_cad - ref_cad), 1) if (cand_cad > 0 and ref_cad > 0) else None
    kinematic_similarity = None

    if cand_gait.get("is_walking") and ref_gait and ref_gait.get("is_walking") and cad_delta is not None:
        cad_sim = max(0.0, 1.0 - (cad_delta / 60.0))
        v1 = cand_gait.get("temporal_vector")
        v2 = ref_gait.get("temporal_vector")
        if v1 and v2 and len(v1) == len(v2):
            a, b = np.array(v1, dtype=np.float32), np.array(v2, dtype=np.float32)
            denom = float(np.linalg.norm(a) * np.linalg.norm(b))
            vec_sim = max(0.0, min(1.0, float(np.dot(a, b) / denom))) if denom > 1e-6 else cad_sim
            kinematic_similarity = round(0.55 * cad_sim + 0.45 * vec_sim, 3)
        else:
            kinematic_similarity = round(cad_sim, 3)

    return {
        "track_id": trk.id,
        "tracker_id": trk.tracker_id,
        "status": status,
        "reference_filename": ref_video.filename,
        "reference_cadence": round(ref_cad, 1) if ref_cad > 0 else None,
        "reference_frames": int(ref_gait.get("frame_count", 0)) if ref_gait else 0,
        "reference_duration": float(ref_gait.get("duration_seconds", 0.0)) if ref_gait else 0.0,
        "reference_is_walking": bool(ref_gait.get("is_walking", False)) if ref_gait else False,
        "candidate_cadence": round(cand_cad, 1) if cand_cad > 0 else None,
        "candidate_is_walking": bool(cand_gait.get("is_walking", False)),
        "cadence_delta_spm": cad_delta,
        "kinematic_similarity": kinematic_similarity,
        "explanation": explanation,
        "disclaimer": "Kinematic cadence/cycle comparison is decision support only — no biometric gait-identity network (e.g., GaitSet/GaitGL) is installed.",
    }
