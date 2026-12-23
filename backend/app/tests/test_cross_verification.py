import os
import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app, startup_db_and_seed
from app.db.session import SessionLocal
from app.models.entities import Investigation, Video, AuditLog, Zone
from app.ml.anonymization.cel_stylizer import cel_stylizer
from app.services.analytics_service import analytics_service
from app.services.auto_cluster_service import auto_cluster_service
from app.services.chatbot_service import chatbot_service
from app.services.benchmark_service import compute_rank_map, compute_mota, get_benchmark_plan

client = TestClient(app)


@pytest.fixture(scope="session", autouse=True)
def setup_db():
    startup_db_and_seed()
    yield


def _get_auth_headers():
    r = client.post("/api/v1/auth/login", json={"username": "investigator", "password": "investigator123"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_structured_case_intake_and_dpdp():
    headers = _get_auth_headers()
    resp = client.post("/api/v1/investigations/", json={
        "title": "City Bank Lobby Review",
        "incident_type": "Bank Incident",
        "incident_location": "Main Branch Lobby",
        "incident_date": "2026-12-20",
        "incident_summary": "Individual loitered near ATM counter then exited.",
        "consent_recorded": True,
        "consent_purpose": "Authorized security audit",
        "retention_days": 60,
        "anonymize_by_default": True,
    }, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["incident_type"] == "Bank Incident"
    assert data["incident_location"] == "Main Branch Lobby"
    assert data["retention_days"] == 60
    assert data["anonymize_by_default"] is True
    assert data["retention_expires_at"] is not None
    # Clean up
    client.delete(f"/api/v1/investigations/{data['id']}", headers=headers)


def test_anime_cel_cartoon_stylizer():
    img = np.full((240, 320, 3), 140, dtype=np.uint8)
    cv2.rectangle(img, (80, 60), (200, 220), (30, 60, 210), -1)
    cv2.circle(img, (140, 45), 22, (180, 200, 230), -1)
    stylized = cel_stylizer.stylize_frame(img, blur_faces=True)
    assert stylized.shape == img.shape
    assert stylized.dtype == np.uint8
    assert not np.array_equal(stylized, img)


def test_auto_cluster_and_side_by_side_api():
    headers = _get_auth_headers()
    db = SessionLocal()
    inv = db.query(Investigation).filter(Investigation.id == "de3817e7-aea7-40ac-81ea-f1ef1ebd8a84").first() or db.query(Investigation).first()
    db.close()

    resp = client.post("/api/v1/search/auto-cluster", json={
        "investigation_id": inv.id,
        "similarity_threshold": 0.50,
        "color_diff_threshold": 0.25,
    }, headers=headers)
    assert resp.status_code == 200
    data = resp.json()
    assert "clusters" in data
    assert "cloth_change_flags" in data


def test_reviewer_threshold_and_confirm_audit_log():
    headers = _get_auth_headers()
    db = SessionLocal()
    inv = db.query(Investigation).first()
    before = db.query(AuditLog).count()
    db.close()

    r = client.post("/api/v1/search/threshold/log", json={
        "investigation_id": inv.id,
        "threshold": 0.65,
        "context": "pytest_fusion_slider",
    }, headers=headers)
    assert r.status_code == 200

    db = SessionLocal()
    after = db.query(AuditLog).count()
    db.close()
    assert after == before + 1


def test_zones_heatmap_paths_and_full_pdf():
    headers = _get_auth_headers()
    db = SessionLocal()
    inv = db.query(Investigation).filter(Investigation.id == "de3817e7-aea7-40ac-81ea-f1ef1ebd8a84").first() or db.query(Investigation).first()
    db.close()

    ov_resp = client.get(f"/api/v1/analytics/overview?investigation_id={inv.id}", headers=headers)
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    assert len(ov["zones"]) >= 1
    assert ov["heatmap_path"] and os.path.exists(ov["heatmap_path"])
    assert ov["paths_path"] and os.path.exists(ov["paths_path"])

    rep_resp = client.post(
        f"/api/v1/reports/generate?investigation_id={inv.id}",
        json={"title": "Cross-Verification Full PDF Dossier", "include_timeline": True, "include_evidence_crops": True},
        headers=headers,
    )
    assert rep_resp.status_code == 200
    rep = rep_resp.json()
    assert os.path.exists(rep["file_path"])
    assert os.path.getsize(rep["file_path"]) > 5000


def test_chatbot_zone_time_interaction_and_abstention():
    headers = _get_auth_headers()
    db = SessionLocal()
    inv = db.query(Investigation).filter(Investigation.id == "de3817e7-aea7-40ac-81ea-f1ef1ebd8a84").first() or db.query(Investigation).first()
    db.close()

    # 1. Zone dwell query
    r1 = client.post("/api/v1/chat/query", json={"investigation_id": inv.id, "question": "Who stayed longest near the bench?"}, headers=headers)
    assert r1.status_code == 200
    assert "bench" in r1.json()["content"].lower()

    # 2. Time range entry query
    r2 = client.post("/api/v1/chat/query", json={"investigation_id": inv.id, "question": "Who entered between 00:00 and 00:10?"}, headers=headers)
    assert r2.status_code == 200
    assert "00:00" in r2.json()["content"]

    # 3. Interaction query
    r3 = client.post("/api/v1/chat/query", json={"investigation_id": inv.id, "question": "Did the suspect meet anyone?"}, headers=headers)
    assert r3.status_code == 200

    # 4. Strict abstention on unanswerable question
    r4 = client.post("/api/v1/chat/query", json={"investigation_id": inv.id, "question": "What did they say in the conversation?"}, headers=headers)
    assert r4.status_code == 200
    assert "cannot answer" in r4.json()["content"].lower()


def test_dpdp_bias_and_benchmarks():
    headers = _get_auth_headers()
    assert client.get("/api/v1/system/compliance/dpdp", headers=headers).status_code == 200
    assert client.get("/api/v1/system/compliance/bias-report", headers=headers).status_code == 200
    b = client.get("/api/v1/system/benchmarks", headers=headers)
    assert b.status_code == 200
    names = [x["name"] for x in b.json()["benchmarks"]]
    assert any("MOT17" in n for n in names)
    assert any("CAVIAR" in n for n in names)
    assert any("Market-1501" in n for n in names)
    assert any("PRCC" in n for n in names)
