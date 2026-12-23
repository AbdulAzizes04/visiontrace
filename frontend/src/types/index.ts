export interface User {
  id: string;
  username: string;
  email: string;
  full_name?: string;
  role: 'admin' | 'investigator';
}

export interface Investigation {
  id: string;
  title: string;
  description?: string;
  incident_type?: string;
  incident_location?: string;
  incident_date?: string;
  incident_summary?: string;
  consent_recorded?: boolean;
  consent_purpose?: string;
  legal_basis?: string;
  retention_days?: number;
  retention_expires_at?: string;
  anonymize_by_default?: boolean;
  status: 'active' | 'archived' | 'closed';
  creator_id: string;
  created_at: string;
  updated_at: string;
  video_count: number;
  track_count: number;
  event_count: number;
}

export interface Camera {
  id: string;
  investigation_id: string;
  name: string;
  location?: string;
  timezone: string;
  created_at: string;
}

export interface Video {
  id: string;
  investigation_id: string;
  camera_id?: string;
  camera_name?: string;
  filename: string;
  original_name: string;
  file_path: string;
  file_size: number;
  duration: number;
  fps: number;
  resolution: string;
  frame_count: number;
  content_hash?: string;
  anime_available?: boolean;
  status: 'uploaded' | 'processing' | 'processed' | 'failed';
  created_at: string;
}

export interface ProcessingJob {
  id: string;
  video_id: string;
  investigation_id: string;
  status: 'pending' | 'processing' | 'completed' | 'failed' | 'cancelled';
  stage: string;
  progress_pct: number;
  current_frame: number;
  total_frames: number;
  error_message?: string;
  logs: { timestamp: string; level: string; message: string }[];
  created_at: string;
  started_at?: string;
  completed_at?: string;
}

export interface TrackObservation {
  id: string;
  track_id: string;
  frame_id: string;
  frame_number: number;
  timestamp_seconds: number;
  bbox: [number, number, number, number]; // [x1, y1, x2, y2]
  confidence: number;
}

export interface PersonTrack {
  id: string;
  video_id: string;
  investigation_id: string;
  tracker_id: number;
  first_timestamp: number;
  last_timestamp: number;
  observation_count: number;
  best_crop_url?: string;
  appearance_similarity?: number;
  face_similarity?: number;
  gait_similarity?: number;
  data_quality: 'high' | 'moderate' | 'low';
  camera_name?: string;
  created_at: string;
}

export interface ActivityEvent {
  id: string;
  investigation_id: string;
  video_id: string;
  track_id?: string;
  suspect_id?: string | null;
  event_type:
    | 'first_appearance'
    | 'last_appearance'
    | 'walking'
    | 'running'
    | 'standing'
    | 'proximity'
    | 'interaction'
    | 'suspect_supporter_interaction';
  timestamp_seconds: number;
  duration_seconds: number;
  confidence: number;
  method: 'model_inferred' | 'rule_derived' | 'directly_observed';
  details: Record<string, any>;
  camera_name?: string;
  created_at: string;
}

export interface ExplainabilityFactor {
  key: string;
  name: string;
  available: boolean;
  raw_score: number | null;
  base_weight: number;
  effective_weight: number;
  contribution_pts: number;
  status: string;
  reason: string;
}

export interface ExplainabilityBreakdown {
  method_label: string;
  final_score_pct: number;
  summary: string;
  factors: ExplainabilityFactor[];
  limitations: string[];
  is_decision_support_only: boolean;
}

export interface SuspectCandidate {
  id: string;
  search_id: string;
  track_id: string;
  tracker_id: number;
  total_score: number;
  body_score: number;
  face_score?: number | null;
  gait_score?: number | null;
  height_score?: number | null;
  text_score?: number | null;
  confidence_label?: string | null;
  active_modalities?: string[];
  face_status?: string | null;
  gait_status?: string | null;
  height_status?: string | null;
  ranking_method?: string | null;
  explanation?: string;
  explainability?: ExplainabilityBreakdown;
  review_status: 'unreviewed' | 'flagged_investigative_lead' | 'dismissed' | 'confirmed_match' | 'rejected';
  reviewer_notes?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  first_timestamp: number;
  last_timestamp: number;
  best_crop_url?: string;
  video_id: string;
  camera_name?: string;
  data_quality: string;
}

export interface SearchResult {
  search_id: string;
  search_type: 'photo' | 'text';
  query?: string;
  candidates: SuspectCandidate[];
  model_name?: string;
  ranking_formula?: string;
  disclaimer?: string;
}

export interface EvidenceItem {
  id: string;
  investigation_id: string;
  track_id?: string;
  frame_id?: string;
  video_id: string;
  title: string;
  notes?: string;
  image_url: string;
  timestamp_seconds: number;
  created_at: string;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  content: string;
  sources: {
    type?: string;
    tracker_id?: number;
    video_id?: string;
    timestamp_seconds: number;
    title: string;
    jump_url?: string;
  }[];
  created_at: string;
}

export interface GeneratedReport {
  id: string;
  investigation_id: string;
  title: string;
  file_path: string;
  download_url: string;
  status: string;
  created_at: string;
}

export interface DashboardStats {
  total_investigations: number;
  uploaded_videos: number;
  processed_videos: number;
  active_processing_jobs: number;
  person_tracks_detected: number;
  completed_reports: number;
  recent_investigations: any[];
  recent_jobs: any[];
  model_statuses: {
    key: string;
    name: string;
    category: string;
    version: string;
    status: string;
    device: string;
    details: string;
  }[];
  recent_events: any[];
}
