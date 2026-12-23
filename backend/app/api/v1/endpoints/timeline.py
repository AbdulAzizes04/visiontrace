import os
import base64
import uuid
import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings
from app.models.entities import ActivityEvent, EvidenceItem, Video, User
from app.schemas.all_schemas import ActivityEventResponse, EvidenceItemCreate, EvidenceItemResponse
from app.api.deps import get_current_user
from app.core.file_utils import to_web_url

router = APIRouter()

@router.get("/", response_model=List[ActivityEventResponse])
def get_activity_events(
    investigation_id: str,
    video_id: Optional[str] = None,
    track_id: Optional[str] = None,
    event_type: Optional[str] = None,
    start_time: Optional[float] = None,
    end_time: Optional[float] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(ActivityEvent).filter(ActivityEvent.investigation_id == investigation_id)

    if video_id:
        query = query.filter(ActivityEvent.video_id == video_id)
    if track_id:
        query = query.filter(ActivityEvent.track_id == track_id)
    if event_type:
        query = query.filter(ActivityEvent.event_type == event_type)
    if start_time is not None:
        query = query.filter(ActivityEvent.timestamp_seconds >= start_time)
    if end_time is not None:
        query = query.filter(ActivityEvent.timestamp_seconds <= end_time)

    events = query.order_by(ActivityEvent.timestamp_seconds).all()

    results = []
    for ev in events:
        details = json.loads(ev.details_json) if ev.details_json else {}
        cam_name = ev.video.camera.name if (ev.video and ev.video.camera) else "Default CCTV"
        results.append({
            "id": ev.id,
            "investigation_id": ev.investigation_id,
            "video_id": ev.video_id,
            "track_id": ev.track_id,
            "suspect_id": ev.suspect_id,
            "event_type": ev.event_type,
            "timestamp_seconds": ev.timestamp_seconds,
            "duration_seconds": ev.duration_seconds,
            "confidence": ev.confidence,
            "method": ev.method,
            "details": details,
            "camera_name": cam_name,
            "created_at": ev.created_at
        })
    return results

@router.post("/evidence", response_model=EvidenceItemResponse)
def save_evidence_item(
    item_in: EvidenceItemCreate,
    investigation_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    image_path = item_in.image_path
    if image_path and image_path.startswith("data:image/"):
        try:
            header, encoded = image_path.split(",", 1)
            ext = ".jpg"
            if "png" in header:
                ext = ".png"
            fname = f"snapshot_{uuid.uuid4().hex[:12]}{ext}"
            os.makedirs(settings.FRAMES_DIR, exist_ok=True)
            target_fpath = os.path.join(settings.FRAMES_DIR, fname)
            with open(target_fpath, "wb") as f:
                f.write(base64.b64decode(encoded))
            image_path = f"/storage/frames/{fname}"
        except Exception:
            pass

    item = EvidenceItem(
        investigation_id=investigation_id,
        track_id=item_in.track_id,
        frame_id=item_in.frame_id,
        video_id=item_in.video_id,
        title=item_in.title,
        notes=item_in.notes,
        image_path=image_path,
        timestamp_seconds=item_in.timestamp_seconds
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    return {
        "id": item.id,
        "investigation_id": item.investigation_id,
        "track_id": item.track_id,
        "frame_id": item.frame_id,
        "video_id": item.video_id,
        "title": item.title,
        "notes": item.notes,
        "image_url": to_web_url(item.image_path),
        "timestamp_seconds": item.timestamp_seconds,
        "created_at": item.created_at
    }

@router.get("/evidence", response_model=List[EvidenceItemResponse])
def list_evidence_items(
    investigation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    items = db.query(EvidenceItem).filter(EvidenceItem.investigation_id == investigation_id).order_by(EvidenceItem.created_at.desc()).all()
    results = []
    for it in items:
        results.append({
            "id": it.id,
            "investigation_id": it.investigation_id,
            "track_id": it.track_id,
            "frame_id": it.frame_id,
            "video_id": it.video_id,
            "title": it.title,
            "notes": it.notes,
            "image_url": to_web_url(it.image_path),
            "timestamp_seconds": it.timestamp_seconds,
            "created_at": it.created_at
        })
    return results
