import os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import GeneratedReport, User, AuditLog
from app.schemas.all_schemas import ReportGenerateRequest, ReportResponse
from app.reporting.report_generator import report_generator
from app.api.deps import get_current_user

router = APIRouter()

@router.post("/generate", response_model=ReportResponse)
def generate_report(
    investigation_id: str = Query(...),
    request: ReportGenerateRequest = Body(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    report = report_generator.generate_pdf(
        db=db,
        investigation_id=investigation_id,
        user_id=current_user.id,
        title=request.title,
        selected_track_ids=request.selected_track_ids,
        include_gait_summary=request.include_gait_summary,
        include_timeline=request.include_timeline,
        include_evidence_crops=request.include_evidence_crops,
        investigator_notes=request.investigator_notes
    )

    # Audit log
    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=investigation_id,
        action="generate_report",
        target_type="generated_report",
        target_id=report.id
    )
    db.add(audit)
    db.commit()

    return {
        "id": report.id,
        "investigation_id": report.investigation_id,
        "title": report.title,
        "file_path": report.file_path,
        "download_url": f"/api/v1/reports/{report.id}/download",
        "status": report.status,
        "created_at": report.created_at
    }

@router.get("/", response_model=List[ReportResponse])
def list_reports(
    investigation_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    reports = db.query(GeneratedReport).filter(
        GeneratedReport.investigation_id == investigation_id
    ).order_by(GeneratedReport.created_at.desc()).all()

    results = []
    for r in reports:
        results.append({
            "id": r.id,
            "investigation_id": r.investigation_id,
            "title": r.title,
            "file_path": r.file_path,
            "download_url": f"/api/v1/reports/{r.id}/download",
            "status": r.status,
            "created_at": r.created_at
        })
    return results

@router.get("/{id}/download")
def download_report(
    id: str,
    db: Session = Depends(get_db)
):
    report = db.query(GeneratedReport).filter(GeneratedReport.id == id).first()
    if not report or not os.path.exists(report.file_path):
        raise HTTPException(status_code=404, detail="Report file not found")

    filename = os.path.basename(report.file_path)
    return FileResponse(
        report.file_path,
        media_type="application/pdf",
        filename=filename
    )
