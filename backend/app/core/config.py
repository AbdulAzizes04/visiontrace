import os
from pathlib import Path
from typing import List, Union
from pydantic_settings import BaseSettings
from pydantic import AnyHttpUrl, validator

BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent
STORAGE_BASE = BASE_DIR / "storage"

class Settings(BaseSettings):
    BASE_DIR: str = str(BASE_DIR)
    PROJECT_NAME: str = "VisionTrace AI"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"
    
    SECRET_KEY: str = "visiontrace_super_secret_jwt_key_development_2026_change_in_production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # Database
    DATABASE_URL: str = f"sqlite:///{BASE_DIR}/visiontrace.db"
    
    # Storage
    STORAGE_DIR: str = str(STORAGE_BASE)
    VIDEOS_DIR: str = str(STORAGE_BASE / "videos")
    FRAMES_DIR: str = str(STORAGE_BASE / "frames")
    CROPS_DIR: str = str(STORAGE_BASE / "crops")
    SEARCHES_DIR: str = str(STORAGE_BASE / "searches")
    REPORTS_DIR: str = str(STORAGE_BASE / "reports")
    
    # ML / Pipeline settings
    DEVICE: str = "cpu"
    YOLO_MODEL_NAME: str = "yolov8n.pt"
    YOLO_POSE_MODEL: str = "yolov8n-pose.pt"
    DETECTION_CONF_THRESHOLD: float = 0.35
    IOU_THRESHOLD: float = 0.45
    FRAME_SAMPLE_RATE: int = 5  # Extract every Nth frame (e.g. 5 for ~5 fps from 25/30fps CCTV)
    
    # Gait settings
    GAIT_MIN_WALKING_FRAMES: int = 15
    GAIT_MIN_WALKING_SECONDS: float = 2.0
    
    # Search settings
    SIMILARITY_HIGH_THRESHOLD: float = 0.75
    SIMILARITY_MODERATE_THRESHOLD: float = 0.55
    
    # LLM Settings (optional API key; if empty, uses intelligent database-grounded rule fallback)
    LLM_API_KEY: str = ""
    LLM_PROVIDER: str = "fallback"  # 'fallback', 'openai', 'gemini'
    LLM_MODEL: str = "gpt-4o-mini"
    
    # Modules
    ENABLE_LOW_LIGHT_ENHANCEMENT: bool = True
    ENABLE_ANPR: bool = True
    
    # CORS
    BACKEND_CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000"
    ]

    class Config:
        env_file = ".env"
        extra = "allow"

settings = Settings()

# Ensure directories exist
for path in [
    settings.STORAGE_DIR,
    settings.VIDEOS_DIR,
    settings.FRAMES_DIR,
    settings.CROPS_DIR,
    settings.SEARCHES_DIR,
    settings.REPORTS_DIR,
]:
    os.makedirs(path, exist_ok=True)
