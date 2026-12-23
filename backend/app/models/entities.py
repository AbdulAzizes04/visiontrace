import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Text, LargeBinary, Index
)
from sqlalchemy.orm import relationship
from app.db.session import Base

def generate_uuid() -> str:
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(128), unique=True, index=True, nullable=False)
    hashed_password = Column(String(256), nullable=False)
    full_name = Column(String(128), nullable=True)
    role = Column(String(32), default="investigator")  # admin, investigator
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    investigations = relationship("Investigation", back_populates="creator")
    audit_logs = relationship("AuditLog", back_populates="user")


class Investigation(Base):
    __tablename__ = "investigations"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    title = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    # Structured Case Intake fields
    incident_type = Column(String(100), nullable=True)
    incident_location = Column(String(256), nullable=True)
    incident_date = Column(String(64), nullable=True)
    incident_summary = Column(Text, nullable=True)
    # DPDP Act 2023 Privacy, Consent & Retention fields
    consent_recorded = Column(Boolean, default=True)
    consent_purpose = Column(Text, nullable=True)
    legal_basis = Column(String(256), default="Authorized Investigative Review (Decision Support Only)")
    retention_days = Column(Integer, default=90)
    retention_expires_at = Column(DateTime, nullable=True)
    anonymize_by_default = Column(Boolean, default=False)

    status = Column(String(32), default="active")  # active, archived, closed
    creator_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    creator = relationship("User", back_populates="investigations")
    videos = relationship("Video", back_populates="investigation", cascade="all, delete-orphan")
    cameras = relationship("Camera", back_populates="investigation", cascade="all, delete-orphan")
    tracks = relationship("PersonTrack", back_populates="investigation", cascade="all, delete-orphan")
    events = relationship("ActivityEvent", back_populates="investigation", cascade="all, delete-orphan")
    searches = relationship("SuspectSearch", back_populates="investigation", cascade="all, delete-orphan")
    evidence = relationship("EvidenceItem", back_populates="investigation", cascade="all, delete-orphan")
    reports = relationship("GeneratedReport", back_populates="investigation", cascade="all, delete-orphan")
    conversations = relationship("ChatbotConversation", back_populates="investigation", cascade="all, delete-orphan")
    zones = relationship("Zone", back_populates="investigation", cascade="all, delete-orphan")
    auto_cluster_matches = relationship("AutoClusterMatch", back_populates="investigation", cascade="all, delete-orphan")


class Camera(Base):
    __tablename__ = "cameras"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    name = Column(String(128), nullable=False)
    location = Column(String(256), nullable=True)
    timezone = Column(String(64), default="UTC")
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="cameras")
    videos = relationship("Video", back_populates="camera")


class Video(Base):
    __tablename__ = "videos"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    camera_id = Column(String(36), ForeignKey("cameras.id"), nullable=True)
    filename = Column(String(256), nullable=False)
    original_name = Column(String(256), nullable=False)
    file_path = Column(String(512), nullable=False)
    file_size = Column(Integer, default=0)
    duration = Column(Float, default=0.0)
    fps = Column(Float, default=0.0)
    resolution = Column(String(32), default="")
    frame_count = Column(Integer, default=0)
    content_hash = Column(String(64), nullable=True)
    anime_file_path = Column(String(512), nullable=True)
    status = Column(String(32), default="uploaded")  # uploaded, processing, processed, failed
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="videos")
    camera = relationship("Camera", back_populates="videos")
    frames = relationship("ExtractedFrame", back_populates="video", cascade="all, delete-orphan")
    tracks = relationship("PersonTrack", back_populates="video", cascade="all, delete-orphan")
    jobs = relationship("ProcessingJob", back_populates="video", cascade="all, delete-orphan")
    events = relationship("ActivityEvent", back_populates="video", cascade="all, delete-orphan")


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=False)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    status = Column(String(32), default="pending")  # pending, processing, completed, failed, cancelled
    stage = Column(String(64), default="initializing")
    progress_pct = Column(Integer, default=0)
    current_frame = Column(Integer, default=0)
    total_frames = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    logs_json = Column(Text, default="[]")
    config_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    video = relationship("Video", back_populates="jobs")


class ExtractedFrame(Base):
    __tablename__ = "extracted_frames"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=False)
    frame_number = Column(Integer, nullable=False)
    timestamp_seconds = Column(Float, nullable=False)
    file_path = Column(String(512), nullable=False)
    width = Column(Integer, default=0)
    height = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="frames")
    observations = relationship("TrackObservation", back_populates="frame", cascade="all, delete-orphan")
    crops = relationship("PersonCrop", back_populates="frame", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_frame_video_ts", "video_id", "timestamp_seconds"),
    )


class PersonTrack(Base):
    __tablename__ = "person_tracks"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=False)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    tracker_id = Column(Integer, nullable=False)
    first_timestamp = Column(Float, default=0.0)
    last_timestamp = Column(Float, default=0.0)
    observation_count = Column(Integer, default=0)
    best_crop_path = Column(String(512), nullable=True)
    appearance_similarity = Column(Float, nullable=True)
    face_similarity = Column(Float, nullable=True)
    gait_similarity = Column(Float, nullable=True)
    relative_height_ratio = Column(Float, nullable=True)
    dominant_upper_color = Column(String(64), nullable=True)
    dominant_lower_color = Column(String(64), nullable=True)
    cluster_id = Column(Integer, nullable=True)
    data_quality = Column(String(32), default="moderate")  # high, moderate, low
    created_at = Column(DateTime, default=datetime.utcnow)

    video = relationship("Video", back_populates="tracks")
    investigation = relationship("Investigation", back_populates="tracks")
    observations = relationship("TrackObservation", back_populates="track", cascade="all, delete-orphan")
    crops = relationship("PersonCrop", back_populates="track", cascade="all, delete-orphan")
    embeddings = relationship("AppearanceEmbedding", back_populates="track", cascade="all, delete-orphan")
    gait_sequences = relationship("GaitSequence", back_populates="track", cascade="all, delete-orphan")
    events = relationship("ActivityEvent", back_populates="track")

    __table_args__ = (
        Index("idx_track_inv", "investigation_id"),
        Index("idx_track_video_id", "video_id", "tracker_id"),
    )


class TrackObservation(Base):
    __tablename__ = "track_observations"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    frame_id = Column(String(36), ForeignKey("extracted_frames.id"), nullable=False)
    frame_number = Column(Integer, nullable=False)
    timestamp_seconds = Column(Float, nullable=False)
    bbox_x1 = Column(Float, nullable=False)
    bbox_y1 = Column(Float, nullable=False)
    bbox_x2 = Column(Float, nullable=False)
    bbox_y2 = Column(Float, nullable=False)
    confidence = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)

    track = relationship("PersonTrack", back_populates="observations")
    frame = relationship("ExtractedFrame", back_populates="observations")

    __table_args__ = (
        Index("idx_obs_track_time", "track_id", "timestamp_seconds"),
    )


class PersonCrop(Base):
    __tablename__ = "person_crops"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    frame_id = Column(String(36), ForeignKey("extracted_frames.id"), nullable=False)
    file_path = Column(String(512), nullable=False)
    bbox_x1 = Column(Float, nullable=False)
    bbox_y1 = Column(Float, nullable=False)
    bbox_x2 = Column(Float, nullable=False)
    bbox_y2 = Column(Float, nullable=False)
    quality_score = Column(Float, default=0.5)
    created_at = Column(DateTime, default=datetime.utcnow)

    track = relationship("PersonTrack", back_populates="crops")
    frame = relationship("ExtractedFrame", back_populates="crops")
    embeddings = relationship("AppearanceEmbedding", back_populates="crop", cascade="all, delete-orphan")


class AppearanceEmbedding(Base):
    __tablename__ = "appearance_embeddings"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    crop_id = Column(String(36), ForeignKey("person_crops.id"), nullable=True)
    model_name = Column(String(64), nullable=False)
    embedding_type = Column(String(32), default="body")  # body, face, clip
    vector_blob = Column(LargeBinary, nullable=False)
    dimensions = Column(Integer, default=512)
    created_at = Column(DateTime, default=datetime.utcnow)

    track = relationship("PersonTrack", back_populates="embeddings")
    crop = relationship("PersonCrop", back_populates="embeddings")


class GaitSequence(Base):
    __tablename__ = "gait_sequences"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    sequence_data_json = Column(Text, nullable=False)  # Keypoints sequence
    frame_count = Column(Integer, default=0)
    duration_seconds = Column(Float, default=0.0)
    stride_cadence = Column(Float, default=0.0)
    quality_status = Column(String(64), default="valid_sequence")
    gait_embedding_blob = Column(LargeBinary, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    track = relationship("PersonTrack", back_populates="gait_sequences")


class SuspectSearch(Base):
    __tablename__ = "suspect_searches"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    search_type = Column(String(32), default="photo")  # photo, text
    query_text = Column(Text, nullable=True)
    reference_image_path = Column(String(512), nullable=True)
    threshold = Column(Float, default=0.5)
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="searches")
    candidates = relationship("SuspectCandidate", back_populates="search", cascade="all, delete-orphan")


class SuspectCandidate(Base):
    __tablename__ = "suspect_candidates"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    search_id = Column(String(36), ForeignKey("suspect_searches.id"), nullable=False)
    suspect_id = Column(String(64), nullable=True)  # Configured Suspect ID (e.g. SUSPECT_001)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    total_score = Column(Float, default=0.0)
    body_score = Column(Float, default=0.0)
    face_score = Column(Float, default=0.0)
    gait_score = Column(Float, default=0.0)
    height_score = Column(Float, default=0.0)
    text_score = Column(Float, default=0.0)
    confidence_label = Column(String(256), nullable=True)
    explanation = Column(Text, nullable=True)
    review_status = Column(String(32), default="unreviewed")  # unreviewed, flagged_investigative_lead, dismissed, confirmed_match, rejected
    reviewer_notes = Column(Text, nullable=True)
    reviewed_by = Column(String(64), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    search = relationship("SuspectSearch", back_populates="candidates")
    track = relationship("PersonTrack")


class ActivityEvent(Base):
    __tablename__ = "activity_events"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    suspect_id = Column(String(64), nullable=True)  # Associated Suspect ID if candidate
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=False)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=True)
    event_type = Column(String(64), nullable=False)  # first_appearance, last_appearance, walking, running, standing, proximity, interaction
    timestamp_seconds = Column(Float, nullable=False)
    duration_seconds = Column(Float, default=0.0)
    confidence = Column(Float, default=1.0)
    method = Column(String(32), default="rule_derived")  # model_inferred, rule_derived, directly_observed
    details_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="events")
    video = relationship("Video", back_populates="events")
    track = relationship("PersonTrack", back_populates="events")

    __table_args__ = (
        Index("idx_events_inv_time", "investigation_id", "timestamp_seconds"),
        Index("idx_events_track", "track_id"),
    )


class EvidenceItem(Base):
    __tablename__ = "evidence_items"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    suspect_id = Column(String(64), nullable=True)
    track_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=True)
    frame_id = Column(String(36), ForeignKey("extracted_frames.id"), nullable=True)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=False)
    title = Column(String(256), nullable=False)
    notes = Column(Text, nullable=True)
    image_path = Column(String(512), nullable=False)
    timestamp_seconds = Column(Float, default=0.0)
    similarity_score = Column(Float, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="evidence")


class ChatbotConversation(Base):
    __tablename__ = "chatbot_conversations"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    title = Column(String(256), default="Investigation Assistant")
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="conversations")
    messages = relationship("ChatbotMessage", back_populates="conversation", cascade="all, delete-orphan")


class ChatbotMessage(Base):
    __tablename__ = "chatbot_messages"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column(String(36), ForeignKey("chatbot_conversations.id"), nullable=False)
    sender = Column(String(16), nullable=False)  # user, assistant
    content = Column(Text, nullable=False)
    sources_json = Column(Text, default="[]")  # Links to timestamps, tracks, cameras
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("ChatbotConversation", back_populates="messages")


class GeneratedReport(Base):
    __tablename__ = "generated_reports"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=False)
    title = Column(String(256), nullable=False)
    file_path = Column(String(512), nullable=False)
    status = Column(String(32), default="completed")
    metadata_json = Column(Text, default="{}")
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="reports")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=True)
    action = Column(String(64), nullable=False)
    target_type = Column(String(64), nullable=True)
    target_id = Column(String(64), nullable=True)
    details_json = Column(Text, default="{}")
    ip_address = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="audit_logs")


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    
    id = Column(String(36), primary_key=True, default=generate_uuid)
    model_key = Column(String(64), unique=True, nullable=False)
    name = Column(String(128), nullable=False)
    version = Column(String(64), default="1.0.0")
    status = Column(String(32), default="ready")  # ready, unavailable, fallback
    details = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Zone(Base):
    __tablename__ = "zones"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=True)
    name = Column(String(128), nullable=False)  # e.g., "Bench", "Entrance", "Main Walkway", "Exit"
    x1_pct = Column(Float, nullable=False, default=0.0)
    y1_pct = Column(Float, nullable=False, default=0.0)
    x2_pct = Column(Float, nullable=False, default=1.0)
    y2_pct = Column(Float, nullable=False, default=1.0)
    color = Column(String(32), default="#22D3EE")
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="zones")


class AutoClusterMatch(Base):
    __tablename__ = "auto_cluster_matches"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    investigation_id = Column(String(36), ForeignKey("investigations.id"), nullable=False)
    video_id = Column(String(36), ForeignKey("videos.id"), nullable=True)
    cluster_id = Column(Integer, nullable=False)
    track_a_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    track_b_id = Column(String(36), ForeignKey("person_tracks.id"), nullable=False)
    gait_similarity = Column(Float, default=0.0)
    body_shape_similarity = Column(Float, default=0.0)
    clothing_color_distance = Column(Float, default=0.0)
    combined_score = Column(Float, default=0.0)
    cloth_change_flagged = Column(Boolean, default=False)
    time_gap_seconds = Column(Float, default=0.0)
    explanation = Column(Text, nullable=True)
    review_status = Column(String(32), default="unreviewed")  # unreviewed, confirmed_same_person, rejected_different_person
    reviewer_notes = Column(Text, nullable=True)
    reviewed_by = Column(String(64), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    investigation = relationship("Investigation", back_populates="auto_cluster_matches")
    track_a = relationship("PersonTrack", foreign_keys=[track_a_id])
    track_b = relationship("PersonTrack", foreign_keys=[track_b_id])
