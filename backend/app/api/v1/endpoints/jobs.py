import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks, status
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import ProcessingJob, Video, User
from app.schemas.all_schemas import JobResponse, VideoProcessRequest
from app.api.deps import get_current_user
from app.workers.video_processor import process_video_job

router = APIRouter()

@router.post("/process/{video_id}", response_model=JobResponse)
def start_processing(
    video_id: str,
    request: VideoProcessRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    video = db.query(Video).filter(Video.id == video_id).first()
    if not video:
        raise HTTPException(status_code=404, detail="Video not found")

    # Create job
    job = ProcessingJob(
        video_id=video.id,
        investigation_id=video.investigation_id,
        status="pending",
        stage="queued",
        progress_pct=0,
        config_json=json.dumps(request.dict()),
        logs_json=json.dumps([{"timestamp": "00:00:00", "level": "INFO", "message": "Job queued for video processing."}])
    )
    db.add(job)
    video.status = "processing"
    db.commit()
    db.refresh(job)

    # Launch in background
    background_tasks.add_task(process_video_job, job.id)

    logs = json.loads(job.logs_json) if job.logs_json else []
    return {
        "id": job.id,
        "video_id": job.video_id,
        "investigation_id": job.investigation_id,
        "status": job.status,
        "stage": job.stage,
        "progress_pct": job.progress_pct,
        "current_frame": job.current_frame,
        "total_frames": job.total_frames,
        "error_message": job.error_message,
        "logs": logs,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at
    }

@router.get("/{job_id}", response_model=JobResponse)
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Processing job not found")

    logs = json.loads(job.logs_json) if job.logs_json else []
    return {
        "id": job.id,
        "video_id": job.video_id,
        "investigation_id": job.investigation_id,
        "status": job.status,
        "stage": job.stage,
        "progress_pct": job.progress_pct,
        "current_frame": job.current_frame,
        "total_frames": job.total_frames,
        "error_message": job.error_message,
        "logs": logs,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at
    }

@router.get("/video/{video_id}", response_model=Optional[JobResponse])
def get_latest_job_for_video(
    video_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    job = db.query(ProcessingJob).filter(ProcessingJob.video_id == video_id).order_by(ProcessingJob.created_at.desc()).first()
    if not job:
        return None

    logs = json.loads(job.logs_json) if job.logs_json else []
    return {
        "id": job.id,
        "video_id": job.video_id,
        "investigation_id": job.investigation_id,
        "status": job.status,
        "stage": job.stage,
        "progress_pct": job.progress_pct,
        "current_frame": job.current_frame,
        "total_frames": job.total_frames,
        "error_message": job.error_message,
        "logs": logs,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at
    }
