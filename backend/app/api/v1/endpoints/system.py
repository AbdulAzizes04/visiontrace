import json
import datetime
from typing import Dict, Any, List
from fastapi import APIRouter, Depends, Body
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.ml.registry import model_registry_service
from app.models.entities import (
    Investigation, Video, ProcessingJob, PersonTrack, GeneratedReport,
    ActivityEvent, AuditLog, User
)
from app.schemas.all_schemas import DashboardStatsResponse
from app.services.compliance_service import compliance_service
from app.services.benchmark_service import get_benchmark_plan
from app.api.deps import get_current_user

router = APIRouter()

@router.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "VisionTrace AI",
        "version": "1.0.0"
    }

@router.get("/models/status")
def get_models_status():
    return model_registry_service.get_system_status()

@router.get("/dashboard/stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    total_inv = db.query(Investigation).count()
    uploaded_v = db.query(Video).count()
    processed_v = db.query(Video).filter(Video.status == "processed").count()
    active_j = db.query(ProcessingJob).filter(ProcessingJob.status.in_(["pending", "processing"])).count()
    total_tracks = db.query(PersonTrack).count()
    completed_rep = db.query(GeneratedReport).filter(GeneratedReport.status == "completed").count()

    recent_invs = db.query(Investigation).order_by(Investigation.created_at.desc()).limit(5).all()
    recent_jobs = db.query(ProcessingJob).order_by(ProcessingJob.created_at.desc()).limit(5).all()
    recent_events = db.query(ActivityEvent).order_by(ActivityEvent.created_at.desc()).limit(5).all()

    inv_list = []
    for inv in recent_invs:
        v_count = db.query(Video).filter(Video.investigation_id == inv.id).count()
        t_count = db.query(PersonTrack).filter(PersonTrack.investigation_id == inv.id).count()
        inv_list.append({
            "id": inv.id,
            "title": inv.title,
            "status": inv.status,
            "video_count": v_count,
            "track_count": t_count,
            "created_at": inv.created_at.strftime("%Y-%m-%d %H:%M")
        })

    job_list = []
    for j in recent_jobs:
        job_list.append({
            "id": j.id,
            "video_id": j.video_id,
            "status": j.status,
            "stage": j.stage,
            "progress_pct": j.progress_pct,
            "created_at": j.created_at.strftime("%H:%M:%S")
        })

    event_list = []
    for ev in recent_events:
        details = json.loads(ev.details_json) if ev.details_json else {}
        desc = details.get("description", ev.event_type)
        event_list.append({
            "id": ev.id,
            "investigation_id": ev.investigation_id,
            "event_type": ev.event_type,
            "timestamp_seconds": ev.timestamp_seconds,
            "description": desc,
            "created_at": ev.created_at.strftime("%H:%M:%S")
        })

    model_status_data = model_registry_service.get_system_status()

    return {
        "total_investigations": total_inv,
        "uploaded_videos": uploaded_v,
        "processed_videos": processed_v,
        "active_processing_jobs": active_j,
        "person_tracks_detected": total_tracks,
        "completed_reports": completed_rep,
        "recent_investigations": inv_list,
        "recent_jobs": job_list,
        "model_statuses": model_status_data["models"],
        "recent_events": event_list
    }

@router.get("/audit/logs")
def get_audit_logs(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    results = []
    for l in logs:
        try:
            details = json.loads(l.details_json) if l.details_json else {}
        except Exception:
            details = {}
        results.append({
            "id": l.id,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "details": details,
            "username": l.user.username if l.user else "System",
            "created_at": l.created_at.strftime("%Y-%m-%d %H:%M:%S")
        })
    return results


@router.get("/compliance/dpdp")
def get_dpdp_compliance(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return compliance_service.get_dpdp_overview(db)


@router.get("/compliance/bias-report")
def get_bias_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return compliance_service.run_bias_and_fairness_check(db)


@router.post("/compliance/retention/purge-expired")
def purge_expired_cases(
    dry_run: bool = Body(True, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    now = datetime.datetime.utcnow()
    expired_invs = db.query(Investigation).filter(
        Investigation.retention_expires_at.isnot(None),
        Investigation.retention_expires_at < now,
    ).all()
    purged_ids = []
    for inv in expired_invs:
        purged_ids.append({"id": inv.id, "title": inv.title})
        if not dry_run:
            db.delete(inv)
    if not dry_run and purged_ids:
        db.add(AuditLog(
            user_id=current_user.id,
            action="retention_purge_expired",
            target_type="system",
            details_json=json.dumps({"purged_count": len(purged_ids), "cases": purged_ids}),
        ))
        db.commit()
    return {
        "dry_run": dry_run,
        "expired_count": len(purged_ids),
        "cases": purged_ids,
        "message": "Dry-run complete. No records deleted." if dry_run else f"Purged {len(purged_ids)} expired case(s).",
    }


@router.get("/benchmarks")
def get_benchmarks(
    current_user: User = Depends(get_current_user)
):
    return get_benchmark_plan()
