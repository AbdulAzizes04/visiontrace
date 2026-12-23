from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, EmailStr, Field

# --- Auth & User ---
class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: Dict[str, Any]

class TokenPayload(BaseModel):
    sub: Optional[str] = None

class LoginRequest(BaseModel):
    username: str
    password: str

class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: Optional[str] = None
    role: Optional[str] = "investigator"

class UserResponse(BaseModel):
    id: str
    username: str
    email: str
    full_name: Optional[str]
    role: str
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True

# --- Camera ---
class CameraCreate(BaseModel):
    name: str
    location: Optional[str] = None
    timezone: Optional[str] = "UTC"

class CameraResponse(BaseModel):
    id: str
    investigation_id: str
    name: str
    location: Optional[str]
    timezone: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- Video ---
class VideoResponse(BaseModel):
    id: str
    investigation_id: str
    camera_id: Optional[str]
    camera_name: Optional[str] = None
    filename: str
    original_name: str
    file_path: str
    file_size: int
    duration: float
    fps: float
    resolution: str
    frame_count: int
    content_hash: Optional[str] = None
    anime_available: bool = False
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

class VideoProcessRequest(BaseModel):
    sample_rate: Optional[int] = 5
    conf_threshold: Optional[float] = 0.35
    enable_gait: Optional[bool] = True
    enable_clip: Optional[bool] = True
    enable_enhancement: Optional[bool] = False

# --- Processing Job ---
class JobLogEntry(BaseModel):
    timestamp: str
    level: str
    message: str

class JobResponse(BaseModel):
    id: str
    video_id: str
    investigation_id: str
    status: str
    stage: str
    progress_pct: int
    current_frame: int
    total_frames: int
    error_message: Optional[str]
    logs: List[Dict[str, Any]] = []
    created_at: datetime
    started_at: Optional[datetime]
    completed_at: Optional[datetime]

    class Config:
        from_attributes = True

# --- Observation & Track ---
class ObservationResponse(BaseModel):
    id: str
    track_id: str
    frame_id: str
    frame_number: int
    timestamp_seconds: float
    bbox: List[float]  # [x1, y1, x2, y2]
    confidence: float

class TrackResponse(BaseModel):
    id: str
    video_id: str
    investigation_id: str
    tracker_id: int
    first_timestamp: float
    last_timestamp: float
    observation_count: int
    best_crop_url: Optional[str]
    appearance_similarity: Optional[float]
    face_similarity: Optional[float]
    gait_similarity: Optional[float]
    relative_height_ratio: Optional[float] = None
    dominant_upper_color: Optional[str] = None
    dominant_lower_color: Optional[str] = None
    cluster_id: Optional[int] = None
    data_quality: str
    camera_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

class TrackDetailResponse(TrackResponse):
    observations: List[ObservationResponse] = []
    crops: List[Dict[str, Any]] = []
    gait_status: Optional[str] = None

# --- Activity Events ---
class ActivityEventResponse(BaseModel):
    id: str
    investigation_id: str
    video_id: str
    track_id: Optional[str]
    suspect_id: Optional[str] = None
    event_type: str
    timestamp_seconds: float
    duration_seconds: float
    confidence: float
    method: str
    details: Dict[str, Any]
    camera_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True

# --- Searches & Candidates ---
class SuspectTextSearchRequest(BaseModel):
    query_text: str
    threshold: Optional[float] = 0.50

class CandidateResponse(BaseModel):
    id: str
    search_id: str
    track_id: str
    tracker_id: int
    total_score: float
    body_score: float
    face_score: Optional[float] = None
    gait_score: Optional[float] = None
    height_score: Optional[float] = None
    text_score: Optional[float] = None
    confidence_label: Optional[str] = None
    active_modalities: List[str] = []
    face_status: Optional[str] = None
    gait_status: Optional[str] = None
    height_status: Optional[str] = None
    ranking_method: Optional[str] = None
    explanation: Optional[str] = None
    review_status: str
    reviewer_notes: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    first_timestamp: float
    last_timestamp: float
    best_crop_url: Optional[str] = None
    video_id: str
    camera_name: Optional[str] = None
    data_quality: str

class SearchResultResponse(BaseModel):
    search_id: str
    search_type: str
    query: Optional[str] = None
    candidates: List[CandidateResponse]
    model_name: Optional[str] = None
    ranking_formula: Optional[str] = None
    disclaimer: Optional[str] = None

# --- Investigation ---
class InvestigationCreate(BaseModel):
    title: str
    description: Optional[str] = None
    incident_type: Optional[str] = None
    incident_location: Optional[str] = None
    incident_date: Optional[str] = None
    incident_summary: Optional[str] = None
    consent_recorded: Optional[bool] = True
    consent_purpose: Optional[str] = None
    legal_basis: Optional[str] = "Authorized Investigative Review (Decision Support Only)"
    retention_days: Optional[int] = 90
    anonymize_by_default: Optional[bool] = False

class InvestigationUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    incident_type: Optional[str] = None
    incident_location: Optional[str] = None
    incident_date: Optional[str] = None
    incident_summary: Optional[str] = None
    consent_recorded: Optional[bool] = None
    consent_purpose: Optional[str] = None
    legal_basis: Optional[str] = None
    retention_days: Optional[int] = None
    anonymize_by_default: Optional[bool] = None
    status: Optional[str] = None

class InvestigationResponse(BaseModel):
    id: str
    title: str
    description: Optional[str]
    incident_type: Optional[str] = None
    incident_location: Optional[str] = None
    incident_date: Optional[str] = None
    incident_summary: Optional[str] = None
    consent_recorded: Optional[bool] = True
    consent_purpose: Optional[str] = None
    legal_basis: Optional[str] = None
    retention_days: Optional[int] = 90
    retention_expires_at: Optional[datetime] = None
    anonymize_by_default: Optional[bool] = False
    status: str
    creator_id: str
    created_at: datetime
    updated_at: datetime
    video_count: int = 0
    track_count: int = 0
    event_count: int = 0

    class Config:
        from_attributes = True


# --- Zones ---
class ZoneCreate(BaseModel):
    investigation_id: str
    video_id: Optional[str] = None
    name: str
    x1_pct: float = 0.0
    y1_pct: float = 0.0
    x2_pct: float = 1.0
    y2_pct: float = 1.0
    color: Optional[str] = "#22D3EE"

class ZoneResponse(BaseModel):
    id: str
    investigation_id: str
    video_id: Optional[str] = None
    name: str
    x1_pct: float
    y1_pct: float
    x2_pct: float
    y2_pct: float
    color: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- Evidence ---
class EvidenceItemCreate(BaseModel):
    track_id: Optional[str] = None
    frame_id: Optional[str] = None
    video_id: str
    title: str
    notes: Optional[str] = None
    image_path: str
    timestamp_seconds: float

class EvidenceItemResponse(BaseModel):
    id: str
    investigation_id: str
    track_id: Optional[str]
    frame_id: Optional[str]
    video_id: str
    title: str
    notes: Optional[str]
    image_url: str
    timestamp_seconds: float
    created_at: datetime

    class Config:
        from_attributes = True

# --- Chatbot ---
class ChatQueryRequest(BaseModel):
    question: str
    conversation_id: Optional[str] = None

class ChatMessageResponse(BaseModel):
    id: str
    sender: str
    content: str
    sources: List[Dict[str, Any]] = []
    created_at: datetime

    class Config:
        from_attributes = True

class ChatConversationResponse(BaseModel):
    id: str
    investigation_id: str
    title: str
    messages: List[ChatMessageResponse] = []
    created_at: datetime

# --- Reports ---
class ReportGenerateRequest(BaseModel):
    title: Optional[str] = None
    selected_track_ids: Optional[List[str]] = None
    include_gait_summary: bool = True
    include_timeline: bool = True
    include_evidence_crops: bool = True
    investigator_notes: Optional[str] = None

class ReportResponse(BaseModel):
    id: str
    investigation_id: str
    title: str
    file_path: str
    download_url: str
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

# --- Dashboard Stats ---
class DashboardStatsResponse(BaseModel):
    total_investigations: int
    uploaded_videos: int
    processed_videos: int
    active_processing_jobs: int
    person_tracks_detected: int
    completed_reports: int
    recent_investigations: List[Dict[str, Any]]
    recent_jobs: List[Dict[str, Any]]
    model_statuses: List[Dict[str, Any]]
    recent_events: List[Dict[str, Any]]
