import {
  User, Investigation, Video, ProcessingJob, PersonTrack,
  ActivityEvent, SearchResult, EvidenceItem, ChatMessage,
  GeneratedReport, DashboardStats
} from '../types';

const API_BASE = '/api/v1';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

class ApiService {
  private token: string | null = null;

  constructor() {
    this.token = localStorage.getItem('visiontrace_token');
  }

  setToken(token: string | null) {
    this.token = token;
    if (token) {
      localStorage.setItem('visiontrace_token', token);
    } else {
      localStorage.removeItem('visiontrace_token');
    }
  }

  getToken(): string | null {
    return this.token;
  }

  private async request<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      ...(options.headers as Record<string, string>),
    };

    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    if (!(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
    }

    let response = await fetch(`${API_BASE}${endpoint}`, {
      ...options,
      headers,
    });

    // Auto-authenticate on 401 for seamless prototype experience
    if (response.status === 401 && endpoint !== '/auth/login') {
      try {
        const loginRes = await fetch(`${API_BASE}/auth/login`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username: 'investigator', password: 'investigator123' }),
        });
        if (loginRes.ok) {
          const authData = await loginRes.json();
          this.setToken(authData.access_token);
          headers['Authorization'] = `Bearer ${authData.access_token}`;
          response = await fetch(`${API_BASE}${endpoint}`, {
            ...options,
            headers,
          });
        }
      } catch {
        // Fall through to regular error handling
      }
    }

    if (!response.ok) {
      let errorMsg = `Request failed: ${response.statusText}`;
      try {
        const errJson = await response.json();
        errorMsg = errJson.detail || errorMsg;
      } catch {
        // ignore
      }
      throw new ApiError(errorMsg, response.status);
    }

    return response.json();
  }

  // --- Auth ---
  async login(username: string, password: string): Promise<{ access_token: string; user: User }> {
    const res = await this.request<{ access_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password }),
    });
    this.setToken(res.access_token);
    return res;
  }

  async getMe(): Promise<User> {
    return this.request<User>('/auth/me');
  }

  logout() {
    this.setToken(null);
  }

  // --- Dashboard & System ---
  async getDashboardStats(): Promise<DashboardStats> {
    return this.request<DashboardStats>('/system/dashboard/stats');
  }

  async getModelStatus(): Promise<any> {
    return this.request<any>('/system/models/status');
  }

  async getAuditLogs(): Promise<any[]> {
    return this.request<any[]>('/system/audit/logs');
  }

  async getDpdpCompliance(): Promise<any> {
    return this.request<any>('/system/compliance/dpdp');
  }

  async getBiasReport(): Promise<any> {
    return this.request<any>('/system/compliance/bias-report');
  }

  async purgeExpiredCases(dryRun: boolean = true): Promise<any> {
    return this.request<any>('/system/compliance/retention/purge-expired', {
      method: 'POST',
      body: JSON.stringify({ dry_run: dryRun }),
    });
  }

  async getBenchmarks(): Promise<any> {
    return this.request<any>('/system/benchmarks');
  }

  // --- Investigations ---
  async listInvestigations(): Promise<Investigation[]> {
    return this.request<Investigation[]>('/investigations/');
  }

  async getInvestigation(id: string): Promise<Investigation> {
    return this.request<Investigation>(`/investigations/${id}`);
  }

  async createInvestigation(
    titleOrPayload: string | Partial<Investigation>,
    description?: string
  ): Promise<Investigation> {
    const body = typeof titleOrPayload === 'string'
      ? { title: titleOrPayload, description }
      : titleOrPayload;
    return this.request<Investigation>('/investigations/', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  async deleteInvestigation(id: string): Promise<void> {
    return this.request<void>(`/investigations/${id}`, { method: 'DELETE' });
  }

  // --- Videos ---
  async listVideos(investigationId?: string): Promise<Video[]> {
    const q = investigationId ? `?investigation_id=${investigationId}` : '';
    return this.request<Video[]>(`/videos/${q}`);
  }

  async uploadVideo(investigationId: string, file: File, cameraName?: string, cameraLocation?: string): Promise<Video> {
    const formData = new FormData();
    formData.append('investigation_id', investigationId);
    formData.append('file', file);
    if (cameraName) formData.append('camera_name', cameraName);
    if (cameraLocation) formData.append('camera_location', cameraLocation);

    return this.request<Video>('/videos/upload', {
      method: 'POST',
      body: formData,
    });
  }

  async generateAnimeView(videoId: string): Promise<any> {
    return this.request<any>(`/videos/${videoId}/anime/generate`, {
      method: 'POST',
    });
  }

  async verifyVideoIntegrity(videoId: string): Promise<any> {
    return this.request<any>(`/videos/${videoId}/verify-integrity`);
  }

  // --- Jobs ---
  async startProcessing(videoId: string, config: { sample_rate?: number; conf_threshold?: number; enable_enhancement?: boolean }): Promise<ProcessingJob> {
    return this.request<ProcessingJob>(`/jobs/process/${videoId}`, {
      method: 'POST',
      body: JSON.stringify(config),
    });
  }

  async getJobStatus(jobId: string): Promise<ProcessingJob> {
    return this.request<ProcessingJob>(`/jobs/${jobId}`);
  }

  async getLatestJobForVideo(videoId: string): Promise<ProcessingJob | null> {
    return this.request<ProcessingJob | null>(`/jobs/video/${videoId}`);
  }

  // --- Person Tracks ---
  async listTracks(investigationId: string, videoId?: string): Promise<PersonTrack[]> {
    let url = `/tracks/?investigation_id=${investigationId}`;
    if (videoId) url += `&video_id=${videoId}`;
    return this.request<PersonTrack[]>(url);
  }

  async getTrackDetail(trackId: string): Promise<any> {
    return this.request<any>(`/tracks/${trackId}`);
  }

  async getVideoObservations(videoId: string): Promise<any[]> {
    return this.request<any[]>(`/tracks/video/${videoId}/observations`);
  }

  async getTrackGait(trackId: string): Promise<any> {
    return this.request<any>(`/tracks/${trackId}/gait`);
  }

  async compareTrackGait(trackId: string, refVideo: File): Promise<any> {
    const formData = new FormData();
    formData.append('ref_video', refVideo);
    return this.request<any>(`/tracks/${trackId}/gait/compare`, {
      method: 'POST',
      body: formData,
    });
  }

  // --- Suspect Search ---
  async searchByPhoto(
    investigationId: string,
    photoFile: File,
    threshold: number = 0.40,
    gaitVideoFile?: File | null,
    referenceHeightCm?: number | null
  ): Promise<SearchResult> {
    const formData = new FormData();
    formData.append('investigation_id', investigationId);
    formData.append('threshold', threshold.toString());
    formData.append('file', photoFile);
    if (gaitVideoFile) formData.append('gait_video', gaitVideoFile);
    if (referenceHeightCm) formData.append('reference_height_cm', referenceHeightCm.toString());

    return this.request<SearchResult>('/search/photo', {
      method: 'POST',
      body: formData,
    });
  }

  async searchByText(investigationId: string, queryText: string, threshold: number = 0.35): Promise<SearchResult> {
    return this.request<SearchResult>('/search/text', {
      method: 'POST',
      body: JSON.stringify({
        investigation_id: investigationId,
        query_text: queryText,
        threshold: threshold,
      }),
    });
  }

  async runAutoCluster(investigationId: string, similarityThreshold: number = 0.62, colorDiffThreshold: number = 0.30): Promise<any> {
    return this.request<any>('/search/auto-cluster', {
      method: 'POST',
      body: JSON.stringify({
        investigation_id: investigationId,
        similarity_threshold: similarityThreshold,
        color_diff_threshold: colorDiffThreshold,
      }),
    });
  }

  async getAutoClusterMatches(investigationId: string): Promise<any> {
    return this.request<any>(`/search/auto-cluster?investigation_id=${investigationId}`);
  }

  async updateAutoClusterStatus(matchId: string, status: string, notes?: string): Promise<any> {
    return this.request<any>(`/search/auto-cluster/${matchId}/status`, {
      method: 'POST',
      body: JSON.stringify({ status, notes }),
    });
  }

  async updateCandidateStatus(candidateId: string, status: string, notes?: string): Promise<any> {
    return this.request<any>(`/search/candidate/${candidateId}/status`, {
      method: 'POST',
      body: JSON.stringify({ status, notes }),
    });
  }

  async logThresholdAdjustment(investigationId: string, threshold: number, context: string = 'suspect_search'): Promise<any> {
    return this.request<any>('/search/threshold/log', {
      method: 'POST',
      body: JSON.stringify({ investigation_id: investigationId, threshold, context }),
    });
  }

  // --- Analytics, Zones & Heatmaps ---
  async getAnalyticsOverview(investigationId: string): Promise<any> {
    return this.request<any>(`/analytics/overview?investigation_id=${investigationId}`);
  }

  async createZone(payload: { investigation_id: string; name: string; x1_pct: number; y1_pct: number; x2_pct: number; y2_pct: number; color?: string }): Promise<any> {
    return this.request<any>('/analytics/zones', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async deleteZone(zoneId: string): Promise<any> {
    return this.request<any>(`/analytics/zones/${zoneId}`, { method: 'DELETE' });
  }

  // --- Activity Timeline & Evidence ---
  async getActivityEvents(investigationId: string, filters: { videoId?: string; trackId?: string; eventType?: string } = {}): Promise<ActivityEvent[]> {
    let url = `/events/?investigation_id=${investigationId}`;
    if (filters.videoId) url += `&video_id=${filters.videoId}`;
    if (filters.trackId) url += `&track_id=${filters.trackId}`;
    if (filters.eventType) url += `&event_type=${filters.eventType}`;
    return this.request<ActivityEvent[]>(url);
  }

  async saveEvidenceItem(investigationId: string, item: { video_id: string; title: string; image_path: string; timestamp_seconds: number; notes?: string; track_id?: string }): Promise<EvidenceItem> {
    return this.request<EvidenceItem>(`/events/evidence?investigation_id=${investigationId}`, {
      method: 'POST',
      body: JSON.stringify(item),
    });
  }

  async listEvidenceItems(investigationId: string): Promise<EvidenceItem[]> {
    return this.request<EvidenceItem[]>(`/events/evidence?investigation_id=${investigationId}`);
  }

  // --- AI Chatbot ---
  async sendChatMessage(investigationId: string, question: string, conversationId?: string): Promise<{ conversation_id: string; message_id: string; content: string; sources: any[] }> {
    return this.request<{ conversation_id: string; message_id: string; content: string; sources: any[] }>('/chat/query', {
      method: 'POST',
      body: JSON.stringify({
        investigation_id: investigationId,
        question: question,
        conversation_id: conversationId,
      }),
    });
  }

  async getChatHistory(investigationId: string, conversationId?: string): Promise<{ conversation_id?: string; title: string; messages: ChatMessage[] }> {
    let url = `/chat/history?investigation_id=${investigationId}`;
    if (conversationId) url += `&conversation_id=${conversationId}`;
    return this.request<{ conversation_id?: string; title: string; messages: ChatMessage[] }>(url);
  }

  // --- Reports ---
  async generateReport(investigationId: string, options: { title?: string; selected_track_ids?: string[]; include_gait_summary?: boolean; include_timeline?: boolean; include_evidence_crops?: boolean; investigator_notes?: string }): Promise<GeneratedReport> {
    return this.request<GeneratedReport>(`/reports/generate?investigation_id=${investigationId}`, {
      method: 'POST',
      body: JSON.stringify(options),
    });
  }

  async listReports(investigationId: string): Promise<GeneratedReport[]> {
    return this.request<GeneratedReport[]>(`/reports/?investigation_id=${investigationId}`);
  }

  // --- Automated Investigation Engine ---
  async getAutomatedConfig(): Promise<any> {
    return this.request<any>('/investigations/automated/config');
  }

  async getAutomatedSummary(): Promise<any> {
    return this.request<any>('/investigations/automated/summary');
  }

  async getAutomatedSuspects(): Promise<any[]> {
    return this.request<any[]>('/investigations/automated/suspects');
  }

  async runAutomatedInvestigation(): Promise<any> {
    return this.request<any>('/investigations/automated/run', {
      method: 'POST',
    });
  }

  // --- Custom & Preset Automated Investigations ---
  async getAvailableInputs(): Promise<{
    case?: {
      case_id?: string;
      case_number?: string;
      case_title?: string;
      category?: string;
      jurisdiction?: string;
      lead_investigator?: string;
      incident_date?: string;
      location?: string;
      description?: string;
    };
    sample_video?: {
      id: string;
      name: string;
      path: string;
      preview_url: string;
      resolution: string;
      fps?: number;
      duration?: string;
      crowd_density?: string;
      supports_co_travelers?: boolean;
      badge?: string;
      description?: string;
    };
    videos: Array<{
      id: string;
      name: string;
      path: string;
      preview_url: string;
      resolution: string;
      fps?: number;
      duration?: string;
      crowd_density?: string;
      supports_co_travelers?: boolean;
      badge?: string;
      description?: string;
    }>;
    preset_suspects: Array<{
      id: string;
      name: string;
      image_path: string;
      preview_url: string;
      category: string;
      notes: string;
    }>;
    default_config: {
      sampling_interval: number;
      detection_confidence: number;
      reid_threshold: number;
      supporter_proximity_threshold: number;
    };
  }> {
    return this.request('/investigations/available-inputs');
  }

  async uploadCCTVVideo(file: File): Promise<{
    status: string;
    video_path: string;
    filename: string;
    resolution: string;
    fps: number;
    total_frames: number;
    duration_seconds: number;
    preview_url: string;
  }> {
    const formData = new FormData();
    formData.append('file', file);
    return this.request('/investigations/upload-video', {
      method: 'POST',
      body: formData,
    });
  }

  async uploadSuspectPhoto(file: File): Promise<{
    status: string;
    photo_path: string;
    photo_url: string;
    filename: string;
  }> {
    const formData = new FormData();
    formData.append('file', file);
    return this.request('/investigations/upload-photo', {
      method: 'POST',
      body: formData,
    });
  }

  async runCustomInvestigation(payload: {
    investigation_id?: string;
    title?: string;
    video_path: string;
    suspects: Array<{
      suspect_id: string;
      name: string;
      image_paths: string[];
      notes?: string;
    }>;
    sampling_interval?: number;
    detection_confidence?: number;
    reid_threshold?: number;
    supporter_proximity_threshold?: number;
  }): Promise<any> {
    return this.request<any>('/investigations/run-custom', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }
}

export const api = new ApiService();
