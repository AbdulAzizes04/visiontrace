import os
import sys
import hashlib
import json
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'backend')))

from app.db.session import SessionLocal
from app.models.entities import Investigation, Camera, Video, ProcessingJob, User
from app.workers.video_processor import process_video_job

def seed_demo_case():
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "investigator").first()
        if not user:
            print("Please ensure database is initialized first.")
            return

        # Check if already seeded
        existing_inv = db.query(Investigation).filter(Investigation.title == "Incident #2026-B: Perimeter Gate Investigation").first()
        if existing_inv:
            print(f"Demo investigation already exists with ID: {existing_inv.id}")
            return

        print("Seeding demonstration investigation case...")
        inv = Investigation(
            title="Incident #2026-B: Perimeter Gate Investigation",
            description="Forensic review of unauthorized individual near North Perimeter Gate 01 during shift handover.",
            creator_id=user.id,
            status="active"
        )
        db.add(inv)
        db.flush()

        cam = Camera(
            investigation_id=inv.id,
            name="CAM-01-North-Gate",
            location="North Perimeter Gate, Sector 4",
            timezone="UTC"
        )
        db.add(cam)
        db.flush()

        sample_path = os.path.abspath("storage/videos/sample_cctv_demo.mp4")
        if not os.path.exists(sample_path):
            print(f"Sample video not found at {sample_path}")
            return

        file_size = os.path.getsize(sample_path)
        with open(sample_path, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()

        video = Video(
            investigation_id=inv.id,
            camera_id=cam.id,
            filename="sample_cctv_demo.mp4",
            original_name="cctv_gate_north_1415.mp4",
            file_path=sample_path,
            file_size=file_size,
            duration=12.0,
            fps=25.0,
            resolution="640x360",
            frame_count=300,
            content_hash=h,
            status="uploaded"
        )
        db.add(video)
        db.flush()

        job = ProcessingJob(
            video_id=video.id,
            investigation_id=inv.id,
            status="pending",
            stage="queued",
            progress_pct=0,
            config_json=json.dumps({"sample_rate": 5, "enable_enhancement": False}),
            logs_json=json.dumps([{"timestamp": "00:00:00", "level": "INFO", "message": "Demo case queued for video processing."}])
        )
        db.add(job)
        db.commit()

        print(f"Processing video job {job.id} synchronously for demo readiness...")
        process_video_job(job.id)
        print(f"Demo case seeded and processed successfully! Investigation ID: {inv.id}")

    finally:
        db.close()

if __name__ == "__main__":
    seed_demo_case()
