import os
import hashlib
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, Request, Query
from fastapi.responses import FileResponse, StreamingResponse, Response
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings
from app.models.entities import Video, Camera, Investigation, User, AuditLog
from app.schemas.all_schemas import VideoResponse
from app.api.deps import get_current_user
from app.ml.anonymization.cel_stylizer import cel_stylizer

router = APIRouter()

ALLOWED_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}


def _resolve_video_path(video: Video) -> str:
    file_path = os.path.abspath(video.file_path)
    if os.path.exists(file_path):
        return file_path
    norm_p = video.file_path.replace("\\", "/")
    rel_tail = norm_p.split("Code/")[-1] if "Code/" in norm_p else norm_p.lstrip("/\\")
    for candidate in [
        os.path.join(settings.BASE_DIR, rel_tail),
        os.path.join(settings.BASE_DIR, "storage", "videos", os.path.basename(file_path)),
        os.path.join(settings.BASE_DIR, "sample_inputs", "videos", os.path.basename(file_path)),
    ]:
        if os.path.exists(candidate):
            return candidate
    return file_path


def _stream_file_with_range(file_path: str, request: Request, media_type: str = "video/mp4"):
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Video file not found")
    file_size = os.path.getsize(file_path)
    range_header = request.headers.get("range")

    if not range_header:
        def full_file_iterator():
            with open(file_path, "rb") as f:
                while chunk := f.read(256 * 1024):
                    yield chunk
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
            "Content-Type": media_type,
        }
        return StreamingResponse(full_file_iterator(), status_code=200, headers=headers)

    try:
        range_str = range_header.replace("bytes=", "").strip()
        parts = range_str.split("-")
        start = int(parts[0]) if parts[0] else 0
        end = int(parts[1]) if len(parts) > 1 and parts[1] else file_size - 1
        end = min(end, file_size - 1)
        if start > end or start >= file_size:
            raise HTTPException(status_code=416, detail="Requested Range Not Satisfiable")
    except (ValueError, IndexError):
        raise HTTPException(status_code=400, detail="Invalid Range header")

    chunk_size = end - start + 1

    def range_iterator():
        with open(file_path, "rb") as f:
            f.seek(start)
            bytes_left = chunk_size
            buf_size = 256 * 1024
            while bytes_left > 0:
                read_amount = min(buf_size, bytes_left)
                data = f.read(read_amount)
                if not data:
                    break
                bytes_left -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_size),
        "Content-Type": media_type,
    }
    return StreamingResponse(range_iterator(), status_code=206, headers=headers)

@router.post("/upload", response_model=VideoResponse)
async def upload_video(
    investigation_id: str = Form(...),
    camera_name: Optional[str] = Form(None),
    camera_location: Optional[str] = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    inv = db.query(Investigation).filter(Investigation.id == investigation_id).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Investigation not found")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format '{ext}'. Allowed formats: {', '.join(ALLOWED_EXTENSIONS)}"
        )

    # Associate or create Camera
    cam_id = None
    if camera_name:
        cam = db.query(Camera).filter(
            Camera.investigation_id == investigation_id,
            Camera.name == camera_name
        ).first()
        if not cam:
            cam = Camera(
                investigation_id=investigation_id,
                name=camera_name,
                location=camera_location
            )
            db.add(cam)
            db.flush()
        cam_id = cam.id

    # Save uploaded file
    safe_name = os.path.basename(file.filename).replace(" ", "_")
    storage_filename = f"{inv.id}_{hashlib.md5(safe_name.encode()).hexdigest()[:8]}_{safe_name}"
    save_path = os.path.join(settings.VIDEOS_DIR, storage_filename)

    hasher = hashlib.sha256()
    file_size = 0

    with open(save_path, "wb") as buffer:
        while chunk := await file.read(1024 * 1024):  # 1MB chunks
            file_size += len(chunk)
            hasher.update(chunk)
            buffer.write(chunk)

    video = Video(
        investigation_id=investigation_id,
        camera_id=cam_id,
        filename=storage_filename,
        original_name=file.filename,
        file_path=save_path,
        file_size=file_size,
        content_hash=hasher.hexdigest(),
        status="uploaded"
    )
    db.add(video)
    db.commit()
    db.refresh(video)

    return {
        "id": video.id,
        "investigation_id": video.investigation_id,
        "camera_id": video.camera_id,
        "camera_name": camera_name,
        "filename": video.filename,
        "original_name": video.original_name,
        "file_path": video.file_path,
        "file_size": video.file_size,
        "duration": video.duration,
        "fps": video.fps,
        "resolution": video.resolution,
        "frame_count": video.frame_count,
        "content_hash": video.content_hash,
        "anime_available": bool(video.anime_file_path and os.path.exists(video.anime_file_path)),
        "status": video.status,
        "created_at": video.created_at
    }

@router.get("/", response_model=List[VideoResponse])
def list_videos(
    investigation_id: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    query = db.query(Video)
    if investigation_id:
        query = query.filter(Video.investigation_id == investigation_id)
    videos = query.order_by(Video.created_at.desc()).all()

    results = []
    for v in videos:
        cam_name = v.camera.name if v.camera else None
        results.append({
            "id": v.id,
            "investigation_id": v.investigation_id,
            "camera_id": v.camera_id,
            "camera_name": cam_name,
            "filename": v.filename,
            "original_name": v.original_name,
            "file_path": v.file_path,
            "file_size": v.file_size,
            "duration": v.duration,
            "fps": v.fps,
            "resolution": v.resolution,
            "frame_count": v.frame_count,
            "content_hash": v.content_hash,
            "anime_available": bool(v.anime_file_path and os.path.exists(v.anime_file_path)),
            "status": v.status,
            "created_at": v.created_at
        })
    return results

@router.get("/{id}/stream")
@router.head("/{id}/stream")
async def stream_video(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    file_path = _resolve_video_path(video)
    return _stream_file_with_range(file_path, request)


@router.post("/{id}/anime/generate")
def generate_anime_view(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Generates a separate privacy-preserving anime/cel-cartoon review copy of the video.
    Original evidence file and its SHA-256 hash remain completely untouched.
    """
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    src_path = _resolve_video_path(video)
    if not os.path.exists(src_path):
        raise HTTPException(status_code=404, detail="Original source video not found on disk")

    anon_dir = os.path.join(settings.VIDEOS_DIR, "anonymized")
    os.makedirs(anon_dir, exist_ok=True)
    anime_filename = f"anime_{video.id}.mp4"
    anime_path = os.path.join(anon_dir, anime_filename)

    if not os.path.exists(anime_path):
        cel_stylizer.generate_anime_video(src_path, anime_path)

    video.anime_file_path = anime_path
    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=video.investigation_id,
        action="generate_anime_anonymized_view",
        target_type="video",
        target_id=video.id,
        details_json=f'{{"original_hash": "{video.content_hash or "unhashed"}", "anime_file": "{anime_filename}"}}'
    )
    db.add(audit)
    db.commit()

    return {
        "video_id": video.id,
        "anime_available": True,
        "stream_url": f"/api/v1/videos/{video.id}/stream-anime",
        "frame_url": f"/api/v1/videos/{video.id}/frame-anime",
        "original_evidence_modified": False,
        "original_content_hash": video.content_hash,
        "message": "Anonymized anime/cel-cartoon review video generated. Original evidence untouched."
    }


@router.get("/{id}/stream-anime")
@router.head("/{id}/stream-anime")
async def stream_anime_video(
    id: str,
    request: Request,
    db: Session = Depends(get_db)
):
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    if not video.anime_file_path or not os.path.exists(video.anime_file_path):
        src_path = _resolve_video_path(video)
        if not os.path.exists(src_path):
            raise HTTPException(status_code=404, detail="Original source video not found")
        anon_dir = os.path.join(settings.VIDEOS_DIR, "anonymized")
        os.makedirs(anon_dir, exist_ok=True)
        anime_path = os.path.join(anon_dir, f"anime_{video.id}.mp4")
        cel_stylizer.generate_anime_video(src_path, anime_path)
        video.anime_file_path = anime_path
        db.commit()

    return _stream_file_with_range(video.anime_file_path, request)


@router.get("/{id}/frame-anime")
def get_anime_frame(
    id: str,
    t: float = Query(0.0, ge=0.0),
    db: Session = Depends(get_db)
):
    """
    Instant single-frame anime/cel-cartoon preview for live anonymized scrubbing.
    Reads original frame strictly read-only.
    """
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    src_path = _resolve_video_path(video)
    if not os.path.exists(src_path):
        raise HTTPException(status_code=404, detail="Original source video file not found on disk")
    jpeg_bytes = cel_stylizer.render_anime_frame_jpeg(src_path, timestamp_seconds=t)
    return Response(content=jpeg_bytes, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get("/{id}/verify-integrity")
def verify_video_integrity(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    src_path = _resolve_video_path(video)
    if not os.path.exists(src_path):
        raise HTTPException(status_code=404, detail="Video file not found on disk")

    hasher = hashlib.sha256()
    with open(src_path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            hasher.update(chunk)
    current_hash = hasher.hexdigest()

    matches = (video.content_hash == current_hash) if video.content_hash else True
    if not video.content_hash:
        video.content_hash = current_hash
        db.commit()

    return {
        "video_id": video.id,
        "stored_hash": video.content_hash,
        "current_hash": current_hash,
        "integrity_verified": matches,
        "message": "Original evidence SHA-256 verified untouched." if matches else "WARNING: Hash mismatch detected!"
    }

@router.delete("/{id}")
def delete_video(
    id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    video = db.query(Video).filter(Video.id == id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")
    if os.path.exists(video.file_path):
        try:
            os.remove(video.file_path)
        except Exception:
            pass
    db.delete(video)
    db.commit()
    return {"message": "Video deleted successfully"}
