import os
import json
import uuid
import shutil
import cv2
import datetime
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import (
    Investigation, Video, PersonTrack, ActivityEvent, User, AuditLog,
    SuspectCandidate, EvidenceItem
)
from app.schemas.all_schemas import (
    InvestigationCreate, InvestigationUpdate, InvestigationResponse
)
from app.api.deps import get_current_user
from app.core.file_utils import to_web_url

router = APIRouter()

@router.get("/", response_model=List[InvestigationResponse])
def list_investigations(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    investigations = db.query(Investigation).order_by(Investigation.created_at.desc()).offset(skip).limit(limit).all()
    results = []
    for inv in investigations:
        v_count = db.query(Video).filter(Video.investigation_id == inv.id).count()
        t_count = db.query(PersonTrack).filter(PersonTrack.investigation_id == inv.id).count()
        e_count = db.query(ActivityEvent).filter(ActivityEvent.investigation_id == inv.id).count()
        
        results.append({
            "id": inv.id,
            "title": inv.title,
            "description": inv.description,
            "incident_type": inv.incident_type,
            "incident_location": inv.incident_location,
            "incident_date": inv.incident_date,
            "incident_summary": inv.incident_summary,
            "consent_recorded": bool(inv.consent_recorded) if inv.consent_recorded is not None else True,
            "consent_purpose": inv.consent_purpose,
            "legal_basis": inv.legal_basis,
            "retention_days": inv.retention_days or 90,
            "retention_expires_at": inv.retention_expires_at,
            "anonymize_by_default": bool(inv.anonymize_by_default) if inv.anonymize_by_default is not None else False,
            "status": inv.status,
            "creator_id": inv.creator_id,
            "created_at": inv.created_at,
            "updated_at": inv.updated_at,
            "video_count": v_count,
            "track_count": t_count,
            "event_count": e_count
        })
    return results

@router.post("/", response_model=InvestigationResponse)
def create_investigation(
    inv_in: InvestigationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    retention_days = inv_in.retention_days if inv_in.retention_days and inv_in.retention_days > 0 else 90
    expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=retention_days)
    inv = Investigation(
        title=inv_in.title,
        description=inv_in.description or inv_in.incident_summary,
        incident_type=inv_in.incident_type,
        incident_location=inv_in.incident_location,
        incident_date=inv_in.incident_date,
        incident_summary=inv_in.incident_summary or inv_in.description,
        consent_recorded=bool(inv_in.consent_recorded) if inv_in.consent_recorded is not None else True,
        consent_purpose=inv_in.consent_purpose,
        legal_basis=inv_in.legal_basis or "Authorized Investigative Review (Decision Support Only)",
        retention_days=retention_days,
        retention_expires_at=expires_at,
        anonymize_by_default=bool(inv_in.anonymize_by_default) if inv_in.anonymize_by_default is not None else False,
        creator_id=current_user.id,
        status="active"
    )
    db.add(inv)
    db.flush()

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=inv.id,
        action="create_investigation_intake",
        target_type="investigation",
        target_id=inv.id,
        details_json=json.dumps({
            "incident_type": inv.incident_type,
            "incident_location": inv.incident_location,
            "incident_date": inv.incident_date,
            "consent_recorded": inv.consent_recorded,
            "retention_days": inv.retention_days,
            "anonymize_by_default": inv.anonymize_by_default,
        })
    )
    db.add(audit)
    db.commit()
    db.refresh(inv)

    return {
        "id": inv.id,
        "title": inv.title,
        "description": inv.description,
        "incident_type": inv.incident_type,
        "incident_location": inv.incident_location,
        "incident_date": inv.incident_date,
        "incident_summary": inv.incident_summary,
        "consent_recorded": bool(inv.consent_recorded),
        "consent_purpose": inv.consent_purpose,
        "legal_basis": inv.legal_basis,
        "retention_days": inv.retention_days,
        "retention_expires_at": inv.retention_expires_at,
        "anonymize_by_default": bool(inv.anonymize_by_default),
        "status": inv.status,
        "creator_id": inv.creator_id,
        "created_at": inv.created_at,
        "updated_at": inv.updated_at,
        "video_count": 0,
        "track_count": 0,
        "event_count": 0
    }

@router.get("/automated/config")
def get_automated_config():
    from app.config.investigation_config import validate_config, SUSPECT_IMAGES, CCTV_VIDEO_PATH, OUTPUT_DIRECTORY
    try:
        cfg = validate_config()
        return {
            "status": "ready",
            "video_path": cfg["video_path"],
            "video_filename": os.path.basename(cfg["video_path"]),
            "suspects": [
                {
                    "suspect_id": s["suspect_id"],
                    "name": s["name"],
                    "reference_images": [os.path.basename(p) for p in s["image_paths"]],
                    "image_count": len(s["image_paths"]),
                    "notes": s.get("notes", "")
                } for s in cfg["suspects"]
            ],
            "output_directory": cfg.get("output_dir", OUTPUT_DIRECTORY),
            "sampling_interval": cfg.get("sampling_interval", 3),
            "detection_confidence": cfg.get("detection_confidence", 0.35),
            "reid_threshold": cfg.get("reid_threshold", 0.35)
        }
    except Exception as e:
        return {
            "status": "config_error",
            "error": str(e),
            "video_path": CCTV_VIDEO_PATH,
            "suspects_count": len(SUSPECT_IMAGES)
        }

@router.get("/automated/summary")
def get_automated_summary(db: Session = Depends(get_db)):
    from app.config.investigation_config import OUTPUT_DIRECTORY
    # Return the MOST RECENT completed investigation summary.json instead of hardcoding investigation_001
    if os.path.isdir(OUTPUT_DIRECTORY):
        candidates = []
        for entry in os.listdir(OUTPUT_DIRECTORY):
            sum_p = os.path.join(OUTPUT_DIRECTORY, entry, "summary.json")
            if os.path.isfile(sum_p):
                candidates.append((os.path.getmtime(sum_p), sum_p))
        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            with open(candidates[0][1], "r", encoding="utf-8") as f:
                return json.load(f)
    return {"status": "not_executed", "message": "No completed investigation summary yet. Upload a video and run an investigation."}

@router.get("/automated/suspects")
def get_automated_suspects(db: Session = Depends(get_db)):
    from app.config.investigation_config import validate_config
    try:
        cfg = validate_config()
    except FileNotFoundError:
        return []
    suspects_res = []
    for s in cfg["suspects"]:
        sid = s["suspect_id"]
        candidates = db.query(SuspectCandidate).filter(SuspectCandidate.suspect_id == sid).order_by(SuspectCandidate.total_score.desc()).all()
        cand_list = []
        for c in candidates:
            trk = c.track
            cand_list.append({
                "candidate_id": c.id,
                "tracker_id": trk.tracker_id if trk else None,
                "score": round(c.total_score, 3),
                "body_score": round(c.body_score, 3) if c.body_score is not None else round(c.total_score, 3),
                "face_score": round(c.face_score, 3) if c.face_score is not None else 0.0,
                "review_status": c.review_status,
                "first_timestamp": trk.first_timestamp if trk else 0.0,
                "last_timestamp": trk.last_timestamp if trk else 0.0,
                "observation_count": trk.observation_count if trk else 0,
                "best_crop_url": to_web_url(trk.best_crop_path) if trk and trk.best_crop_path else None
            })
        
        events = db.query(ActivityEvent).filter(ActivityEvent.suspect_id == sid).order_by(ActivityEvent.timestamp_seconds).all()
        ev_list = []
        for ev in events:
            details_dict = {}
            if ev.details_json:
                try:
                    details_dict = json.loads(ev.details_json)
                except Exception:
                    try:
                        import re
                        clean_json = re.sub(r'[a-zA-Z]:(?:\\\\|[\\/])[^"]+', lambda m: m.group(0).replace('\\\\', '/').replace('\\', '/'), ev.details_json)
                        details_dict = json.loads(clean_json)
                    except Exception:
                        details_dict = {}

            ev_list.append({
                "id": ev.id,
                "event_type": ev.event_type,
                "timestamp_seconds": ev.timestamp_seconds,
                "duration_seconds": ev.duration_seconds,
                "method": ev.method,
                "details": details_dict
            })

        evidence = db.query(EvidenceItem).filter(EvidenceItem.suspect_id == sid).all()
        evid_list = []
        for it in evidence:
            evid_list.append({
                "id": it.id,
                "title": it.title,
                "timestamp_seconds": it.timestamp_seconds,
                "similarity_score": it.similarity_score,
                "image_url": to_web_url(it.image_path) if it.image_path else None
            })

        suspects_res.append({
            "suspect_id": sid,
            "name": s["name"],
            "image_paths": [to_web_url(p) for p in s["image_paths"]],
            "notes": s.get("notes", ""),
            "candidates": cand_list,
            "activity_events": ev_list,
            "evidence_items": evid_list
        })

    return suspects_res

@router.post("/automated/run")
def trigger_automated_investigation():
    from app.services.investigation_engine import investigation_engine
    summary = investigation_engine.run_investigation()
    return summary

class CustomSuspectModel(BaseModel):
    suspect_id: str
    name: str
    image_paths: List[str]
    notes: Optional[str] = ""

class CustomInvestigationRequest(BaseModel):
    investigation_id: Optional[str] = None
    title: Optional[str] = "CCTV Suspect & Supporter Investigation"
    video_path: str
    suspects: List[CustomSuspectModel]
    sampling_interval: Optional[int] = 2
    detection_confidence: Optional[float] = 0.35
    reid_threshold: Optional[float] = 0.35
    supporter_proximity_threshold: Optional[float] = 2.2

@router.get("/available-inputs")
def get_available_inputs():
    from app.core.config import settings

    case_manifest_path = os.path.join(settings.BASE_DIR, "sample_inputs/cases/case_clay_bank_lobby/case_manifest.json")
    case_data = {
        "case_id": "case_clay_bank_lobby",
        "case_title": "Soft-Clay Bank Lobby Walkthrough (5 Characters)",
        "incident_type": "Bank Incident",
        "incident_location": "Miniature Clay Bank — Main Lobby",
        "incident_date": datetime.date.today().isoformat(),
        "description": "Select any real-person or soft-clay CCTV sample video, or upload your own surveillance footage."
    }
    if os.path.exists(case_manifest_path):
        try:
            with open(case_manifest_path, "r", encoding="utf-8") as f:
                case_data.update(json.load(f))
        except Exception:
            pass

    # Dynamically discover all videos inside sample_inputs/videos/
    discovered_videos = []
    sample_vids_dir = os.path.join(settings.BASE_DIR, "sample_inputs", "videos")
    meta_labels = {
        "clay_bank_suspect_walk.mp4": ("Soft-Clay Bank Lobby (5 Characters)", "CLAY DEMO"),
        "real_pedestrian_walkway_cctv.mp4": ("Real CCTV: Elevated Pedestrian Walkway (25 Tracks)", "REAL CCTV"),
        "real_lobby_walking_cctv.mp4": ("Real CCTV: Indoor Lobby Walking", "REAL CCTV"),
        "real_face_gait_walking.mp4": ("Real CCTV: Corridor Face & Gait Walking", "REAL CCTV"),
        "real_outdoor_walking_cctv.mp4": ("Real CCTV: Outdoor Parking Lot", "REAL CCTV"),
    }
    if os.path.isdir(sample_vids_dir):
        for fn in sorted(os.listdir(sample_vids_dir)):
            if not fn.lower().endswith((".mp4", ".avi", ".mov", ".mkv", ".webm")):
                continue
            label, badge = meta_labels.get(fn, (fn, "SAMPLE CCTV"))
            prev_fn = f"preview_{fn}.jpg"
            prev_url = f"/sample_inputs/videos/{prev_fn}" if os.path.exists(os.path.join(sample_vids_dir, prev_fn)) else f"/sample_inputs/videos/{fn}"
            discovered_videos.append({
                "id": fn,
                "name": label,
                "path": f"sample_inputs/videos/{fn}",
                "preview_url": prev_url,
                "resolution": "Auto-detected",
                "supports_co_travelers": True,
                "badge": badge,
                "description": f"Verified sample video: {fn}",
            })

    # Include any user-uploaded videos
    storage_vids = os.path.join(settings.BASE_DIR, "storage", "videos")
    if os.path.isdir(storage_vids):
        for fn in sorted(os.listdir(storage_vids)):
            if fn.lower().endswith((".mp4", ".avi", ".mov", ".mkv", ".webm")):
                discovered_videos.append({
                    "id": f"upload_{fn}",
                    "name": fn,
                    "path": f"storage/videos/{fn}",
                    "preview_url": f"/storage/videos/{fn}",
                    "resolution": "Custom Uploaded",
                    "badge": "USER UPLOADED",
                    "description": "Locally uploaded CCTV footage file.",
                })

    sample_video = discovered_videos[0] if discovered_videos else None

    # Dynamically discover suspect reference images inside sample_inputs/suspects/
    preset_suspects = []
    suspects_dir = os.path.join(settings.BASE_DIR, "sample_inputs", "suspects")
    suspect_labels = {
        "clay_bank_suspect_probe.jpg": ("Clay Bank Suspect (Red Hoodie)", "Clay Demo Probe", True),
        "real_suspect_probe.jpg": ("Corridor Subject (Frontal Probe)", "Real CCTV Probe", True),
    }
    if os.path.isdir(suspects_dir):
        idx = 1
        for fn in sorted(os.listdir(suspects_dir)):
            if not fn.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
                continue
            s_name, cat, is_tgt = suspect_labels.get(fn, (os.path.splitext(fn)[0].replace("_", " ").title(), "Sample Probe", False))
            preset_suspects.append({
                "id": f"SUSPECT_{idx:03d}",
                "name": s_name,
                "image_path": f"sample_inputs/suspects/{fn}",
                "preview_url": f"/sample_inputs/suspects/{fn}",
                "category": cat,
                "notes": f"Reference photograph: {fn}",
                "is_target": is_tgt,
            })
            idx += 1

    return {
        "case": case_data,
        "sample_video": sample_video,
        "videos": discovered_videos,
        "preset_suspects": preset_suspects,
        "default_config": {
            "sampling_interval": 3,
            "detection_confidence": 0.30,
            "reid_threshold": 0.35,
            "supporter_proximity_threshold": 2.2,
        },
    }


@router.post("/upload-video")
async def upload_cctv_video(file: UploadFile = File(...)):
    from app.core.config import settings
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
        raise HTTPException(status_code=400, detail="Unsupported video format. Allowed: .mp4, .avi, .mov, .mkv")

    storage_vids = os.path.join(settings.BASE_DIR, "storage", "videos")
    os.makedirs(storage_vids, exist_ok=True)

    unique_fn = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    save_path = os.path.join(storage_vids, unique_fn)

    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Inspect video metadata
    cap = cv2.VideoCapture(save_path)
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    total_f = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    duration = float(total_f / fps if fps > 0 else 0.0)

    preview_rel = f"/storage/videos/{unique_fn}"
    ret, frame = cap.read()
    if ret:
        thumb_fn = f"thumb_{unique_fn}.jpg"
        thumb_path = os.path.join(settings.BASE_DIR, "storage", "frames", thumb_fn)
        os.makedirs(os.path.dirname(thumb_path), exist_ok=True)
        cv2.imwrite(thumb_path, frame)
        preview_rel = f"/storage/frames/{thumb_fn}"
    cap.release()

    rel_path = f"storage/videos/{unique_fn}"
    return {
        "status": "success",
        "video_path": rel_path,
        "filename": file.filename,
        "resolution": f"{w}x{h}",
        "fps": round(fps, 1),
        "total_frames": total_f,
        "duration_seconds": round(duration, 2),
        "preview_url": preview_rel
    }

@router.post("/upload-photo")
async def upload_suspect_photo(file: UploadFile = File(...)):
    from app.core.config import settings
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".jpg", ".jpeg", ".png", ".webp", ".bmp"]:
        raise HTTPException(status_code=400, detail="Unsupported photo format. Allowed: .jpg, .jpeg, .png, .webp")

    storage_searches = os.path.join(settings.BASE_DIR, "storage", "searches")
    os.makedirs(storage_searches, exist_ok=True)

    unique_fn = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    save_path = os.path.join(storage_searches, unique_fn)

    with open(save_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    rel_path = f"storage/searches/{unique_fn}"
    return {
        "status": "success",
        "photo_path": rel_path,
        "photo_url": f"/{rel_path}",
        "filename": file.filename
    }

@router.post("/run-custom")
def run_custom_investigation(req: CustomInvestigationRequest):
    from app.services.investigation_engine import AutomatedInvestigationEngine
    from app.core.config import settings

    # Resolve video path
    vpath = req.video_path
    if not os.path.isabs(vpath):
        vpath = os.path.join(settings.BASE_DIR, vpath.lstrip("/\\"))
    if not os.path.exists(vpath):
        norm_v = req.video_path.replace("\\", "/")
        rel_tail = norm_v.split("Code/")[-1] if "Code/" in norm_v else norm_v.lstrip("/\\")
        candidate = os.path.join(settings.BASE_DIR, rel_tail)
        if os.path.exists(candidate):
            vpath = candidate
    if not os.path.exists(vpath):
        raise HTTPException(status_code=400, detail=f"CCTV Video not found on disk at: {req.video_path}")

    # Resolve suspect images
    resolved_suspects = []
    for s in req.suspects:
        res_paths = []
        for p in s.image_paths:
            full_p = p
            if not os.path.isabs(p):
                full_p = os.path.join(settings.BASE_DIR, p.lstrip("/\\"))
            if not os.path.exists(full_p):
                norm_p = p.replace("\\", "/")
                rel_tail = norm_p.split("Code/")[-1] if "Code/" in norm_p else norm_p.lstrip("/\\")
                candidate = os.path.join(settings.BASE_DIR, rel_tail)
                if os.path.exists(candidate):
                    full_p = candidate
            if not os.path.exists(full_p):
                raise HTTPException(status_code=400, detail=f"Suspect image not found on disk at: {p}")
            res_paths.append(full_p)

        resolved_suspects.append({
            "suspect_id": s.suspect_id,
            "name": s.name,
            "image_paths": res_paths,
            "notes": s.notes or ""
        })

    inv_id = req.investigation_id or f"inv_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"

    config_override = {
        "investigation_id": inv_id,
        "title": req.title or "Automated CCTV Suspect Investigation",
        "video_path": vpath,
        "suspects": resolved_suspects,
        "sampling_interval": req.sampling_interval or 2,
        "detection_confidence": req.detection_confidence or 0.35,
        "reid_threshold": req.reid_threshold or 0.35,
        "supporter_proximity_threshold": req.supporter_proximity_threshold or 2.2,
        "output_dir": os.path.join(settings.BASE_DIR, "outputs", "investigations")
    }

    engine = AutomatedInvestigationEngine(investigation_id=inv_id)
    summary = engine.run_investigation(config_override=config_override)
    return summary

@router.get("/{id}", response_model=InvestigationResponse)
def get_investigation(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    inv = db.query(Investigation).filter(Investigation.id == id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    v_count = db.query(Video).filter(Video.investigation_id == inv.id).count()
    t_count = db.query(PersonTrack).filter(PersonTrack.investigation_id == inv.id).count()
    e_count = db.query(ActivityEvent).filter(ActivityEvent.investigation_id == inv.id).count()

    return {
        "id": inv.id,
        "title": inv.title,
        "description": inv.description,
        "incident_type": inv.incident_type,
        "incident_location": inv.incident_location,
        "incident_date": inv.incident_date,
        "incident_summary": inv.incident_summary,
        "consent_recorded": bool(inv.consent_recorded) if inv.consent_recorded is not None else True,
        "consent_purpose": inv.consent_purpose,
        "legal_basis": inv.legal_basis,
        "retention_days": inv.retention_days or 90,
        "retention_expires_at": inv.retention_expires_at,
        "anonymize_by_default": bool(inv.anonymize_by_default) if inv.anonymize_by_default is not None else False,
        "status": inv.status,
        "creator_id": inv.creator_id,
        "created_at": inv.created_at,
        "updated_at": inv.updated_at,
        "video_count": v_count,
        "track_count": t_count,
        "event_count": e_count
    }

@router.put("/{id}", response_model=InvestigationResponse)
def update_investigation(
    id: str,
    inv_update: InvestigationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    inv = db.query(Investigation).filter(Investigation.id == id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    if inv_update.title is not None:
        inv.title = inv_update.title
    if inv_update.description is not None:
        inv.description = inv_update.description
    if inv_update.incident_type is not None:
        inv.incident_type = inv_update.incident_type
    if inv_update.incident_location is not None:
        inv.incident_location = inv_update.incident_location
    if inv_update.incident_date is not None:
        inv.incident_date = inv_update.incident_date
    if inv_update.incident_summary is not None:
        inv.incident_summary = inv_update.incident_summary
    if inv_update.consent_recorded is not None:
        inv.consent_recorded = inv_update.consent_recorded
    if inv_update.consent_purpose is not None:
        inv.consent_purpose = inv_update.consent_purpose
    if inv_update.legal_basis is not None:
        inv.legal_basis = inv_update.legal_basis
    if inv_update.retention_days is not None and inv_update.retention_days > 0:
        inv.retention_days = inv_update.retention_days
        inv.retention_expires_at = datetime.datetime.utcnow() + datetime.timedelta(days=inv_update.retention_days)
    if inv_update.anonymize_by_default is not None:
        inv.anonymize_by_default = inv_update.anonymize_by_default
    if inv_update.status is not None:
        inv.status = inv_update.status

    db.commit()
    db.refresh(inv)
    return get_investigation(id, db, current_user)

@router.delete("/{id}")
def delete_investigation(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    inv = db.query(Investigation).filter(Investigation.id == id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")
    db.delete(inv)
    db.commit()
    return {"message": "Investigation deleted successfully"}
