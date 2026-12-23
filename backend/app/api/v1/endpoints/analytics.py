import json
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.models.entities import Zone, User, AuditLog
from app.schemas.all_schemas import ZoneCreate, ZoneResponse
from app.services.analytics_service import analytics_service
from app.api.deps import get_current_user

router = APIRouter()


@router.get("/overview")
def get_analytics_overview(
    investigation_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    data = analytics_service.compute_investigation_analytics(db, investigation_id, generate_images=True)
    if "error" in data:
        raise HTTPException(status_code=404, detail=data["error"])
    return data


@router.get("/zones", response_model=List[ZoneResponse])
def list_zones(
    investigation_id: str = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return analytics_service.ensure_default_zones(db, investigation_id)


@router.post("/zones", response_model=ZoneResponse)
def create_zone(
    zone_in: ZoneCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    z = Zone(
        investigation_id=zone_in.investigation_id,
        video_id=zone_in.video_id,
        name=zone_in.name,
        x1_pct=max(0.0, min(1.0, zone_in.x1_pct)),
        y1_pct=max(0.0, min(1.0, zone_in.y1_pct)),
        x2_pct=max(0.0, min(1.0, zone_in.x2_pct)),
        y2_pct=max(0.0, min(1.0, zone_in.y2_pct)),
        color=zone_in.color or "#22D3EE",
    )
    db.add(z)
    db.add(AuditLog(
        user_id=current_user.id,
        investigation_id=zone_in.investigation_id,
        action="create_zone",
        target_type="zone",
        target_id=z.name,
        details_json=json.dumps({"name": z.name, "bounds": [z.x1_pct, z.y1_pct, z.x2_pct, z.y2_pct]})
    ))
    db.commit()
    db.refresh(z)
    return z


@router.delete("/zones/{zone_id}")
def delete_zone(
    zone_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    z = db.query(Zone).filter(Zone.id == zone_id).first()
    if not z:
        raise HTTPException(status_code=404, detail="Zone not found")
    db.delete(z)
    db.commit()
    return {"message": "Zone deleted", "zone_id": zone_id}
