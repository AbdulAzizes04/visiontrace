import os
import json
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Body, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.core.config import settings
from app.models.entities import SuspectSearch, SuspectCandidate, AutoClusterMatch, User, AuditLog
from app.schemas.all_schemas import SearchResultResponse
from app.services.search_service import suspect_search_service
from app.services.auto_cluster_service import auto_cluster_service
from app.api.deps import get_current_user

router = APIRouter()


@router.post("/photo", response_model=SearchResultResponse)
async def search_by_photo(
    investigation_id: str = Form(...),
    threshold: Optional[float] = Form(0.40),
    reference_height_cm: Optional[float] = Form(None),
    file: UploadFile = File(...),
    gait_video: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    safe_name = os.path.basename(file.filename).replace(" ", "_")
    storage_name = f"ref_{investigation_id}_{safe_name}"
    save_path = os.path.join(settings.SEARCHES_DIR, storage_name)

    content = await file.read()
    with open(save_path, "wb") as f:
        f.write(content)

    gait_path = None
    if gait_video and gait_video.filename:
        g_name = f"gait_{investigation_id}_{os.path.basename(gait_video.filename).replace(' ', '_')}"
        gait_path = os.path.join(settings.SEARCHES_DIR, g_name)
        g_bytes = await gait_video.read()
        with open(gait_path, "wb") as gf:
            gf.write(g_bytes)

    results = suspect_search_service.search_by_photo(
        db=db,
        investigation_id=investigation_id,
        user_id=current_user.id,
        reference_image_path=save_path,
        threshold=threshold if threshold is not None else 0.40,
        reference_gait_video_path=gait_path,
        reference_height_cm=reference_height_cm,
    )

    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=investigation_id,
        action="suspect_photo_search",
        target_type="suspect_search",
        target_id=results["search_id"],
        details_json=json.dumps({
            "threshold": threshold,
            "reference_file": safe_name,
            "gait_video_supplied": bool(gait_path),
            "reference_height_cm": reference_height_cm,
            "candidate_count": len(results["candidates"]),
        })
    )
    db.add(audit)
    db.commit()

    return results


@router.post("/text", response_model=SearchResultResponse)
def search_by_text(
    investigation_id: str = Body(..., embed=True),
    query_text: str = Body(..., embed=True),
    threshold: Optional[float] = Body(0.35, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    results = suspect_search_service.search_by_text(
        db=db,
        investigation_id=investigation_id,
        user_id=current_user.id,
        query_text=query_text,
        threshold=threshold if threshold is not None else 0.35,
    )

    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=investigation_id,
        action="suspect_text_search",
        target_type="suspect_search",
        target_id=results["search_id"],
        details_json=json.dumps({
            "query_text": query_text,
            "threshold": threshold,
            "candidate_count": len(results["candidates"]),
        })
    )
    db.add(audit)
    db.commit()

    return results


@router.post("/auto-cluster")
def run_auto_cluster_search(
    investigation_id: str = Body(..., embed=True),
    similarity_threshold: Optional[float] = Body(0.62, embed=True),
    color_diff_threshold: Optional[float] = Body(0.30, embed=True),
    min_time_gap_seconds: Optional[float] = Body(0.2, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Automatic (No-Photo) Mode: clusters people by walking style and body shape,
    flagging different-colored clothing appearances of similar movers with side-by-side crops.
    """
    result = auto_cluster_service.run_auto_clustering(
        db=db,
        investigation_id=investigation_id,
        similarity_threshold=similarity_threshold or 0.62,
        color_diff_threshold=color_diff_threshold or 0.30,
        min_time_gap_seconds=min_time_gap_seconds if min_time_gap_seconds is not None else 0.2,
    )

    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=investigation_id,
        action="auto_cluster_cloth_change_scan",
        target_type="investigation",
        target_id=investigation_id,
        details_json=json.dumps({
            "similarity_threshold": similarity_threshold,
            "color_diff_threshold": color_diff_threshold,
            "clusters": result.get("cluster_count", 0),
            "cloth_change_flags": len(result.get("cloth_change_flags", [])),
        })
    )
    db.add(audit)
    db.commit()

    return result


@router.get("/auto-cluster")
def get_auto_cluster_matches(
    investigation_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    matches = auto_cluster_service.list_existing_matches(db, investigation_id)
    return {
        "investigation_id": investigation_id,
        "matches": matches,
        "cloth_change_flags": [m for m in matches if m["cloth_change_flagged"]],
    }


@router.post("/auto-cluster/{match_id}/status")
def update_auto_cluster_status(
    match_id: str,
    status: str = Body(..., embed=True),
    notes: Optional[str] = Body(None, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    allowed = {"unreviewed", "confirmed_same_person", "rejected_different_person"}
    if status not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid status. Allowed: {', '.join(allowed)}")

    rec = db.query(AutoClusterMatch).filter(AutoClusterMatch.id == match_id).first()
    if not rec:
        raise HTTPException(status_code=404, detail="Auto-cluster match not found")

    old_status = rec.review_status
    rec.review_status = status
    rec.reviewer_notes = notes
    rec.reviewed_by = current_user.username
    rec.reviewed_at = datetime.utcnow()

    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=rec.investigation_id,
        action=f"auto_cluster_{status}",
        target_type="auto_cluster_match",
        target_id=rec.id,
        details_json=json.dumps({
            "old_status": old_status,
            "new_status": status,
            "combined_score": rec.combined_score,
            "cloth_change_flagged": rec.cloth_change_flagged,
            "notes": notes or "",
        })
    )
    db.add(audit)
    db.commit()

    return {"message": "Review decision saved to audit log", "match_id": rec.id, "status": status}


@router.post("/candidate/{candidate_id}/status")
def update_candidate_review_status(
    candidate_id: str,
    status: str = Body(..., embed=True),
    notes: Optional[str] = Body(None, embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    allowed_statuses = {"unreviewed", "flagged_investigative_lead", "dismissed", "confirmed_match", "rejected"}
    if status not in allowed_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid review status. Allowed: {', '.join(allowed_statuses)}")

    cand = db.query(SuspectCandidate).filter(SuspectCandidate.id == candidate_id).first()
    if not cand:
        raise HTTPException(status_code=404, detail="Candidate not found")

    old_status = cand.review_status
    cand.review_status = status
    if notes is not None:
        cand.reviewer_notes = notes
    cand.reviewed_by = current_user.username
    cand.reviewed_at = datetime.utcnow()

    search_rec = cand.search
    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=search_rec.investigation_id if search_rec else None,
        action=f"candidate_review_{status}",
        target_type="suspect_candidate",
        target_id=cand.id,
        details_json=json.dumps({
            "old_status": old_status,
            "new_status": status,
            "total_score": cand.total_score,
            "confidence_label": cand.confidence_label,
            "notes": notes or "",
        })
    )
    db.add(audit)
    db.commit()

    return {
        "message": "Candidate status updated and logged",
        "candidate_id": candidate_id,
        "status": status,
        "reviewed_by": current_user.username,
    }


@router.post("/threshold/log")
def log_threshold_adjustment(
    investigation_id: str = Body(..., embed=True),
    threshold: float = Body(..., embed=True),
    context: Optional[str] = Body("suspect_search", embed=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Records reviewer confidence-threshold adjustments in the immutable audit log."""
    audit = AuditLog(
        user_id=current_user.id,
        investigation_id=investigation_id,
        action="adjust_confidence_threshold",
        target_type="investigation",
        target_id=investigation_id,
        details_json=json.dumps({
            "threshold": round(float(threshold), 3),
            "context": context,
            "reviewer": current_user.username,
        })
    )
    db.add(audit)
    db.commit()
    return {"logged": True, "threshold": round(float(threshold), 3)}
