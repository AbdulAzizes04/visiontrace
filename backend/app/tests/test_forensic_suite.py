import os
import json
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.main import app, startup_db_and_seed
from app.db.session import SessionLocal
from app.models.entities import Investigation, User, Video, PersonTrack, ActivityEvent, EvidenceItem
from app.ml.reidentification.feature_extractor import appearance_extractor
from app.ml.tracking.bytetrack_tracker import ByteTracker
from app.ml.gait.gait_analyzer import gait_analyzer
from app.reporting.report_generator import report_generator
from app.services.chatbot_service import chatbot_service

client = TestClient(app)

@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    startup_db_and_seed()
    yield

def test_health_check():
    response = client.get("/api/v1/system/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["service"] == "VisionTrace AI"

def test_model_status():
    response = client.get("/api/v1/system/models/status")
    assert response.status_code == 200
    data = response.json()
    assert "device" in data
    assert "models" in data
    assert len(data["models"]) >= 5

def test_auth_login():
    response = client.post("/api/v1/auth/login", json={
        "username": "admin",
        "password": "admin123"
    })
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["user"]["role"] == "admin"

def test_investigation_lifecycle():
    # Login
    auth_resp = client.post("/api/v1/auth/login", json={
        "username": "investigator",
        "password": "investigator123"
    })
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create investigation
    create_resp = client.post("/api/v1/investigations/", json={
        "title": "North Gate Security Incident #402",
        "description": "CCTV investigation of unauthorized entry"
    }, headers=headers)
    assert create_resp.status_code == 200
    inv = create_resp.json()
    inv_id = inv["id"]
    assert inv["title"] == "North Gate Security Incident #402"

    # Get details
    get_resp = client.get(f"/api/v1/investigations/{inv_id}", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == inv_id

    # List investigations
    list_resp = client.get("/api/v1/investigations/", headers=headers)
    assert list_resp.status_code == 200
    assert any(i["id"] == inv_id for i in list_resp.json())

    # Clean up test case so workspace DB remains unpolluted
    client.delete(f"/api/v1/investigations/{inv_id}", headers=headers)

def test_bytetrack_tracker():
    tracker = ByteTracker(high_thresh=0.4, low_thresh=0.2)
    # Simulate frame 0
    dets_f0 = [
        {"bbox": [100.0, 100.0, 150.0, 220.0], "conf": 0.90},
        {"bbox": [300.0, 120.0, 360.0, 250.0], "conf": 0.85}
    ]
    tracks_f0 = tracker.update(dets_f0, frame_idx=0, timestamp=0.0)
    assert len(tracks_f0) == 2
    track_ids_f0 = {t["tracker_id"] for t in tracks_f0}

    # Simulate frame 1 with slight movement
    dets_f1 = [
        {"bbox": [105.0, 102.0, 155.0, 222.0], "conf": 0.92},
        {"bbox": [302.0, 122.0, 362.0, 252.0], "conf": 0.88}
    ]
    tracks_f1 = tracker.update(dets_f1, frame_idx=1, timestamp=0.1)
    assert len(tracks_f1) == 2
    track_ids_f1 = {t["tracker_id"] for t in tracks_f1}
    # Track IDs should remain consistent across frames
    assert track_ids_f0 == track_ids_f1

def test_appearance_feature_extractor():
    dummy_crop = np.full((128, 64, 3), 120, dtype=np.uint8)
    # Add colored top (red upper body)
    dummy_crop[:64, :, 2] = 220
    # Add dark bottom (dark trousers)
    dummy_crop[64:, :, :] = 30

    emb = appearance_extractor.extract_embedding(dummy_crop)
    assert len(emb) == 512
    assert np.isclose(np.linalg.norm(emb), 1.0, atol=1e-3)

    # Identical crop should have similarity ~1.0
    sim = appearance_extractor.compute_similarity(emb, emb)
    assert sim >= 0.98

def test_gait_analyzer_validation():
    # 1. Test insufficient frames (<15)
    short_obs = [
        {"bbox": [100.0, 100.0, 140.0, 220.0], "timestamp_seconds": float(i) * 0.1, "frame_number": i}
        for i in range(5)
    ]
    res_short = gait_analyzer.analyze_sequence(short_obs)
    assert res_short["quality_status"] == "insufficient_frames"
    assert res_short["is_walking"] is False

    # 2. Test missing reference gait
    sim, status, explanation = gait_analyzer.compare_gait(
        candidate_gait={"is_walking": True, "temporal_vector": [0.1]*30},
        reference_gait=None
    )
    assert sim is None
    assert status == "reference_unavailable"
    assert "still photographs cannot provide a gait baseline" in explanation.lower()

def test_chatbot_grounded_query():
    db = SessionLocal()
    # Create test investigation
    inv = db.query(Investigation).first()
    user = db.query(User).first()
    
    result = chatbot_service.answer_investigation_query(
        db=db,
        investigation_id=inv.id,
        user_id=user.id,
        question="What events occurred in the footage?"
    )
    db.close()
    assert "content" in result
    assert "[Notice: Database-Grounded Forensic Engine active]" in result["content"]

def test_report_generation():
    db = SessionLocal()
    inv = db.query(Investigation).first()
    user = db.query(User).first()

    report = report_generator.generate_pdf(
        db=db,
        investigation_id=inv.id,
        user_id=user.id,
        title="Automated Test Audit Report",
        investigator_notes="Verified by pytest automated forensic testing."
    )
    db.close()
    assert report.id is not None
    assert os.path.exists(report.file_path)
    assert os.path.getsize(report.file_path) > 1000

def test_video_upload_endpoint():
    auth_resp = client.post("/api/v1/auth/login", json={"username": "investigator", "password": "investigator123"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    inv = db.query(Investigation).first()
    db.close()

    mock_video_bytes = b"\x00" * 2048
    upload_resp = client.post(
        "/api/v1/videos/upload",
        data={"investigation_id": inv.id, "camera_name": "CAM-TEST-E2E", "camera_location": "Perimeter East"},
        files={"file": ("e2e_forensic_test.mp4", mock_video_bytes, "video/mp4")},
        headers=headers
    )
    assert upload_resp.status_code == 200
    vdata = upload_resp.json()
    assert vdata["camera_name"] == "CAM-TEST-E2E"
    assert "e2e_forensic_test.mp4" in vdata["filename"]
    if os.path.exists(vdata["file_path"]):
        os.remove(vdata["file_path"])
    db = SessionLocal()
    db.query(Video).filter(Video.id == vdata["id"]).delete()
    db.commit()
    db.close()

def test_suspect_search_endpoints():
    auth_resp = client.post("/api/v1/auth/login", json={"username": "investigator", "password": "investigator123"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    inv = db.query(Investigation).first()
    db.close()

    # 1. Photo search
    import cv2
    img = np.full((120, 60, 3), 120, dtype=np.uint8)
    img[:60, :, 2] = 210  # red torso
    _, encoded_jpg = cv2.imencode(".jpg", img)

    photo_resp = client.post(
        "/api/v1/search/photo",
        data={"investigation_id": inv.id, "threshold": 0.20},
        files={"file": ("suspect_probe.jpg", encoded_jpg.tobytes(), "image/jpeg")},
        headers=headers
    )
    assert photo_resp.status_code == 200
    pdata = photo_resp.json()
    assert pdata["search_type"] == "photo"
    assert "candidates" in pdata

    # 2. Text search
    text_resp = client.post(
        "/api/v1/search/text",
        json={
            "investigation_id": inv.id,
            "query_text": "individual in red jacket and dark pants",
            "threshold": 0.20
        },
        headers=headers
    )
    assert text_resp.status_code == 200
    tdata = text_resp.json()
    assert tdata["search_type"] == "text"
    assert "candidates" in tdata

    # 3. Status update if candidate exists
    if pdata["candidates"]:
        cand_id = pdata["candidates"][0]["id"]
        status_resp = client.post(
            f"/api/v1/search/candidate/{cand_id}/status",
            json={"status": "flagged_investigative_lead"},
            headers=headers
        )
        assert status_resp.status_code == 200
        assert status_resp.json()["status"] == "flagged_investigative_lead"

def test_activity_events_and_evidence():
    auth_resp = client.post("/api/v1/auth/login", json={"username": "investigator", "password": "investigator123"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    inv = db.query(Investigation).first()
    vid = db.query(Video).first()
    db.close()

    ev_resp = client.get(f"/api/v1/events/?investigation_id={inv.id}", headers=headers)
    assert ev_resp.status_code == 200
    assert isinstance(ev_resp.json(), list)

    evidence_resp = client.post(
        f"/api/v1/events/evidence?investigation_id={inv.id}",
        json={
            "video_id": vid.id if vid else "vid-001",
            "title": "Suspect entry snapshot",
            "notes": "Verified walking posture and clothing",
            "image_path": "/storage/frames/test_frame.jpg",
            "timestamp_seconds": 2.5
        },
        headers=headers
    )
    assert evidence_resp.status_code == 200
    assert evidence_resp.json()["title"] == "Suspect entry snapshot"
    db = SessionLocal()
    db.query(EvidenceItem).filter(EvidenceItem.id == evidence_resp.json()["id"]).delete()
    db.commit()
    db.close()

def test_track_gait_endpoint():
    auth_resp = client.post("/api/v1/auth/login", json={"username": "investigator", "password": "investigator123"})
    token = auth_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db = SessionLocal()
    track = db.query(PersonTrack).first()
    db.close()

    if track:
        gait_resp = client.get(f"/api/v1/tracks/{track.id}/gait", headers=headers)
        assert gait_resp.status_code == 200
        gdata = gait_resp.json()
        assert "quality_status" in gdata
        assert "duration_seconds" in gdata

