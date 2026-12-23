import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useOutletContext } from 'react-router-dom';
import { Upload, Video, Image as ImageIcon, Play, AlertCircle, CheckCircle2, RefreshCw, X, FolderOpen, FileText, Sparkles } from 'lucide-react';
import { api } from '../services/api';
import { resolveImageUrl } from '../utils/imageUrl';

interface VideoOption {
  id: string;
  name: string;
  path: string;
  preview_url: string;
  badge?: string;
}

interface SuspectOption {
  id: string;
  name: string;
  image_path: string;
  preview_url: string;
}

export const NewInvestigationPage: React.FC = () => {
  const navigate = useNavigate();
  const outletCtx = useOutletContext<{ refreshCases?: () => Promise<any>; setActiveCaseId?: (id: string) => void }>() || {};
  const videoInputRef = useRef<HTMLInputElement>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);

  // Available sample assets
  const [videos, setVideos] = useState<VideoOption[]>([]);
  const [suspectPresets, setSuspectPresets] = useState<SuspectOption[]>([]);

  // Case Intake fields
  const [title, setTitle] = useState('');
  const [incidentType, setIncidentType] = useState('Bank Incident');
  const [location, setLocation] = useState('');
  const [incidentDate, setIncidentDate] = useState(new Date().toISOString().slice(0, 10));
  const [summaryText, setSummaryText] = useState('');
  const [consentRecorded, setConsentRecorded] = useState(true);
  const [retentionDays, setRetentionDays] = useState(90);
  const [anonymizeByDefault, setAnonymizeByDefault] = useState(false);

  // Media & suspect identification mode (never auto-selected — user must explicitly choose)
  const [selectedVideo, setSelectedVideo] = useState<VideoOption | null>(null);
  const [searchMode, setSearchMode] = useState<'photo' | 'text' | 'auto'>('photo');
  const [selectedPhoto, setSelectedPhoto] = useState<SuspectOption | null>(null);
  const [suspectDescription, setSuspectDescription] = useState('');
  const [showSampleVideos, setShowSampleVideos] = useState(false);
  const [showSamplePhotos, setShowSamplePhotos] = useState(false);
  const [samplingInterval, setSamplingInterval] = useState(3);
  const [detectionConfidence, setDetectionConfidence] = useState(0.30);

  // Status & live progress
  const [uploadingVideo, setUploadingVideo] = useState(false);
  const [uploadingPhoto, setUploadingPhoto] = useState(false);
  const [running, setRunning] = useState(false);
  const [progressPct, setProgressPct] = useState(0);
  const [stageText, setStageText] = useState('');
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);
  const progressTimerRef = useRef<number | null>(null);

  const stageLabel = (stage?: string) => {
    const map: Record<string, string> = {
      queued: 'Preparing footage...',
      initializing: 'Initializing models...',
      loading_video: 'Loading surveillance video...',
      detecting: 'Detecting people (YOLOv8)...',
      tracking: 'Tracking movements (ByteTrack)...',
      extracting_features: 'Extracting appearance & gait features...',
      matching_suspects: 'Matching suspect candidates...',
      generating_reports: 'Compiling PDF report & overlays...',
      completed: 'Finalizing workspace...',
    };
    return (stage && map[stage]) || 'Analyzing footage...';
  };

  useEffect(() => {
    return () => {
      if (progressTimerRef.current) window.clearInterval(progressTimerRef.current);
    };
  }, []);

  useEffect(() => {
    api.getAvailableInputs()
      .then((data) => {
        setVideos(data.videos || []);
        setSuspectPresets(data.preset_suspects || []);
      })
      .catch(() => {});
  }, []);

  const handleVideoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingVideo(true);
    setError(null);
    try {
      const res = await api.uploadCCTVVideo(file);
      const item: VideoOption = {
        id: res.filename,
        name: res.filename,
        path: res.video_path,
        preview_url: res.preview_url,
        badge: 'UPLOADED',
      };
      setVideos(prev => [item, ...prev]);
      setSelectedVideo(item);
      setShowSampleVideos(false);
      if (!title) setTitle(`Case: ${file.name.replace(/\.[^.]+$/, '')}`);
    } catch (err: any) {
      setError(err.message || 'Video upload failed');
    } finally {
      setUploadingVideo(false);
      if (videoInputRef.current) videoInputRef.current.value = '';
    }
  };

  const handlePhotoUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingPhoto(true);
    setError(null);
    try {
      const res = await api.uploadSuspectPhoto(file);
      const item: SuspectOption = {
        id: res.filename,
        name: file.name,
        image_path: res.photo_path,
        preview_url: res.photo_url,
      };
      setSuspectPresets(prev => [item, ...prev]);
      setSelectedPhoto(item);
      setShowSamplePhotos(false);
    } catch (err: any) {
      setError(err.message || 'Photo upload failed');
    } finally {
      setUploadingPhoto(false);
      if (photoInputRef.current) photoInputRef.current.value = '';
    }
  };

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return setError('Case Title is required (Section 1).');
    if (!incidentType.trim()) return setError('Incident Type is required (Section 1).');
    if (!location.trim()) return setError('Location is required (Section 1).');
    if (!incidentDate.trim()) return setError('Incident Date is required (Section 1).');
    if (!summaryText.trim()) return setError('Please describe what happened (Section 1).');
    if (!consentRecorded) return setError('Please confirm consent / lawful basis (DPDP 2023) in Section 1.');
    if (!retentionDays || retentionDays < 7 || retentionDays > 730) return setError('Retention days must be between 7 and 730 (Section 1).');
    if (!selectedVideo) return setError('Please upload or select a surveillance video (Section 2).');
    if (searchMode === 'photo' && !selectedPhoto) {
      return setError('No reference photo selected. Upload/choose a photo, or switch to "Describe by Text" or "Auto Detect (No Photo)".');
    }
    if (searchMode === 'text' && !suspectDescription.trim()) {
      return setError('Please describe the suspect in words (e.g. clothing, colors, accessories) in Section 3.');
    }

    setRunning(true);
    setError(null);
    setResult(null);
    setProgressPct(8);
    setStageText('Initializing detection & tracking pipeline...');

    // Live progress polling against backend recent_jobs with smooth estimate fallback
    const startedAt = Date.now();
    let activePct = 8;
    if (progressTimerRef.current) window.clearInterval(progressTimerRef.current);
    progressTimerRef.current = window.setInterval(async () => {
      try {
        const dash = await api.getDashboardStats();
        const latestJob = dash?.recent_jobs?.[0];
        const jobCreatedMs = latestJob?.created_at ? new Date(latestJob.created_at).getTime() : 0;
        if (latestJob && jobCreatedMs >= startedAt - 10000 && typeof latestJob.progress_pct === 'number') {
          const serverPct = Math.min(92, Math.max(activePct, Math.round(latestJob.progress_pct)));
          activePct = serverPct;
          setProgressPct(serverPct);
          setStageText(stageLabel(latestJob.stage));
          return;
        }
      } catch {
        // fallback below
      }
      // Smooth estimate capped at 88% until API returns
      if (activePct < 88) {
        activePct = Math.min(88, activePct + (activePct < 45 ? 5 : activePct < 75 ? 3 : 1));
        setProgressPct(activePct);
        if (activePct < 25) setStageText('Loading surveillance footage...');
        else if (activePct < 55) setStageText('Detecting & tracking people (YOLOv8 + ByteTrack)...');
        else if (activePct < 78) setStageText('Extracting body appearance, face & gait...');
        else setStageText('Matching suspect & generating report...');
      }
    }, 1200);

    const finalTitle = title.trim();

    try {
      const res = await api.runCustomInvestigation({
        title: finalTitle,
        video_path: selectedVideo.path,
        suspects:
          searchMode === 'photo' && selectedPhoto
            ? [{
                suspect_id: 'SUSPECT_001',
                name: selectedPhoto.name,
                image_paths: [selectedPhoto.image_path],
                notes: summaryText,
              }]
            : [],
        sampling_interval: samplingInterval,
        detection_confidence: detectionConfidence,
        reid_threshold: 0.35,
      });

      const invId = res.investigation_id;
      setProgressPct(90);
      setStageText('Saving case metadata...');
      try {
        await fetch(`/api/v1/investigations/${invId}`, {
          method: 'PUT',
          headers: {
            'Content-Type': 'application/json',
            ...(api.getToken() ? { Authorization: `Bearer ${api.getToken()}` } : {}),
          },
          body: JSON.stringify({
            title: finalTitle,
            incident_type: incidentType,
            incident_location: location || 'Not specified',
            incident_date: incidentDate,
            incident_summary:
              searchMode === 'text' && suspectDescription.trim()
                ? `${summaryText}\n\nSuspect description: ${suspectDescription.trim()}`
                : summaryText,
            consent_recorded: consentRecorded,
            retention_days: retentionDays,
            anonymize_by_default: anonymizeByDefault,
          }),
        });
      } catch {
        // non-fatal
      }

      let extraSummary: Record<string, any> = { mode: searchMode };
      if (searchMode === 'text' && suspectDescription.trim()) {
        try {
          setProgressPct(94);
          setStageText('Searching tracked people by text description...');
          const textRes = await api.searchByText(invId, suspectDescription.trim(), 0.25);
          extraSummary = {
            mode: 'text',
            query: suspectDescription.trim(),
            matches: textRes.candidates?.length ?? 0,
          };
        } catch (textErr: any) {
          extraSummary = { mode: 'text', query: suspectDescription.trim(), warning: textErr?.message || 'Text search failed' };
        }
      } else if (searchMode === 'auto') {
        try {
          setProgressPct(94);
          setStageText('Clustering tracks by walking style and body shape...');
          const clusterRes = await api.runAutoCluster(invId);
          extraSummary = {
            mode: 'auto',
            matches: clusterRes?.matches?.length ?? clusterRes?.total_matches ?? 0,
          };
        } catch (clusterErr: any) {
          extraSummary = { mode: 'auto', warning: clusterErr?.message || 'Auto clustering failed' };
        }
      }

      setProgressPct(100);
      setStageText('Analysis complete.');
      if (outletCtx.refreshCases) await outletCtx.refreshCases();
      if (outletCtx.setActiveCaseId) outletCtx.setActiveCaseId(invId);
      setResult({ ...res, ...extraSummary });
    } catch (err: any) {
      setError(err.message || 'Analysis failed');
    } finally {
      if (progressTimerRef.current) {
        window.clearInterval(progressTimerRef.current);
        progressTimerRef.current = null;
      }
      setRunning(false);
    }
  };

  return (
    <form onSubmit={handleRun} noValidate className="max-w-4xl space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white tracking-tight">New Case</h1>
        <p className="text-xs text-zinc-400 mt-1">Fill in case details, upload footage, and start analysis.</p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Step 1: Case Intake (All fields required) */}
      <section className="vt-card p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-medium text-white">1. Case Details</h2>
          <span className="text-[11px] text-zinc-500">All fields marked <span className="text-rose-400">*</span> are required</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-1.5">
            <label className="text-xs text-zinc-300 block">Case Title <span className="text-rose-400">*</span></label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g. City Bank Lobby Review"
              className="vt-input w-full px-3 py-2 text-xs"
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-zinc-300 block">Incident Type <span className="text-rose-400">*</span></label>
            <select
              required
              value={incidentType}
              onChange={(e) => setIncidentType(e.target.value)}
              className="vt-input w-full px-3 py-2 text-xs"
            >
              <option>Bank Incident</option>
              <option>Park Incident</option>
              <option>Theft / Shoplifting</option>
              <option>Trespassing</option>
              <option>Missing Person</option>
              <option>Suspicious Activity</option>
              <option>Other</option>
            </select>
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-zinc-300 block">Location <span className="text-rose-400">*</span></label>
            <input
              type="text"
              required
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              placeholder="e.g. Main Lobby, North Bench"
              className="vt-input w-full px-3 py-2 text-xs"
            />
          </div>
          <div className="space-y-1.5">
            <label className="text-xs text-zinc-300 block">Date <span className="text-rose-400">*</span></label>
            <input
              type="date"
              required
              value={incidentDate}
              onChange={(e) => setIncidentDate(e.target.value)}
              className="vt-input w-full px-3 py-2 text-xs"
            />
          </div>
          <div className="md:col-span-2 space-y-1.5">
            <label className="text-xs text-zinc-300 block">What Happened <span className="text-rose-400">*</span></label>
            <textarea
              rows={2}
              required
              value={summaryText}
              onChange={(e) => setSummaryText(e.target.value)}
              placeholder="Brief description of the incident..."
              className="vt-input w-full px-3 py-2 text-xs resize-none"
            />
          </div>
        </div>

        <div className="pt-3 border-t border-zinc-800/80 flex flex-wrap items-center gap-6 text-xs text-zinc-300">
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" required checked={consentRecorded} onChange={(e) => setConsentRecorded(e.target.checked)} className="accent-blue-500" />
            <span>Consent / lawful basis recorded (DPDP 2023) <span className="text-rose-400">*</span></span>
          </label>
          <label className="flex items-center gap-2 cursor-pointer">
            <input type="checkbox" checked={anonymizeByDefault} onChange={(e) => setAnonymizeByDefault(e.target.checked)} className="accent-blue-500" />
            <span>Default to anime anonymized view</span>
          </label>
          <div className="flex items-center gap-2">
            <span className="text-zinc-400">Retention <span className="text-rose-400">*</span>:</span>
            <input
              type="number"
              required
              min={7}
              max={730}
              value={retentionDays}
              onChange={(e) => setRetentionDays(Number(e.target.value) || 90)}
              className="vt-input w-16 px-2 py-1 text-xs tabular-nums"
            />
            <span className="text-zinc-500">days</span>
          </div>
        </div>
      </section>

      {/* Step 2: Upload / Select Video (no auto-select, samples hidden until requested) */}
      <section className="vt-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-medium text-white flex items-center gap-2">
            <Video className="w-4 h-4 text-zinc-400" />
            <span>2. Surveillance Footage <span className="text-rose-400">*</span></span>
          </h2>
          <div className="flex items-center gap-2">
            {videos.length > 0 && (
              <button
                type="button"
                onClick={() => setShowSampleVideos((prev) => !prev)}
                className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs font-medium text-zinc-300 flex items-center gap-1.5 transition-colors"
              >
                <FolderOpen className="w-3.5 h-3.5" />
                <span>{showSampleVideos ? 'Hide Samples' : 'Choose Sample'}</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => videoInputRef.current?.click()}
              disabled={uploadingVideo}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-xs font-medium text-zinc-200 flex items-center gap-1.5 transition-colors"
            >
              <Upload className="w-3.5 h-3.5" />
              <span>{uploadingVideo ? 'Uploading...' : 'Upload Video'}</span>
            </button>
          </div>
          <input ref={videoInputRef} type="file" accept="video/*" onChange={handleVideoUpload} className="hidden" />
        </div>

        {selectedVideo ? (
          <div className="flex items-center gap-4 p-3 rounded-lg border border-blue-500/40 bg-blue-500/5">
            <div className="w-32 aspect-video rounded-md bg-zinc-950 overflow-hidden flex-shrink-0 border border-zinc-800">
              <img
                src={resolveImageUrl(selectedVideo.preview_url)}
                alt={selectedVideo.name}
                className="w-full h-full object-cover"
                onError={(e: any) => { e.currentTarget.style.display = 'none'; }}
              />
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-medium text-white truncate">{selectedVideo.name}</p>
              <p className="text-[11px] text-zinc-400 mt-0.5">{selectedVideo.badge || 'Selected footage'}</p>
            </div>
            <button
              type="button"
              onClick={() => setSelectedVideo(null)}
              className="p-1.5 rounded-md text-zinc-400 hover:text-white hover:bg-zinc-800 transition-colors"
              title="Remove selected video"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        ) : (
          <div className="p-6 rounded-lg border border-dashed border-zinc-800 bg-zinc-950/50 text-center space-y-2">
            <Video className="w-5 h-5 text-zinc-500 mx-auto" />
            <p className="text-xs text-zinc-300">No video selected yet.</p>
            <p className="text-[11px] text-zinc-500">Click <span className="text-zinc-300">Upload Video</span> to add your footage, or <span className="text-zinc-300">Choose Sample</span> to pick one.</p>
          </div>
        )}

        {showSampleVideos && (
          <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-1">
            {videos.slice(0, 6).map((v) => {
              const active = selectedVideo?.path === v.path;
              return (
                <button
                  type="button"
                  key={v.path}
                  onClick={() => {
                    setSelectedVideo(active ? null : v);
                    if (!active) setShowSampleVideos(false);
                  }}
                  className={`text-left rounded-lg overflow-hidden border transition-colors ${
                    active ? 'border-blue-500 bg-blue-500/10' : 'border-zinc-800 bg-zinc-900/60 hover:border-zinc-700'
                  }`}
                >
                  <div className="aspect-video bg-zinc-950 overflow-hidden">
                    <img
                      src={resolveImageUrl(v.preview_url)}
                      alt={v.name}
                      className="w-full h-full object-cover"
                      onError={(e: any) => { e.currentTarget.style.display = 'none'; }}
                    />
                  </div>
                  <div className="p-2.5">
                    <p className="text-[11px] font-medium text-zinc-100 truncate">{v.name}</p>
                    {v.badge && <p className="text-[10px] text-zinc-500 mt-0.5">{v.badge}</p>}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Step 3: Suspect Identification (Photo, Text Description, or Auto Mode) */}
      <section className="vt-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-medium text-white flex items-center gap-2">
            {searchMode === 'photo' ? (
              <ImageIcon className="w-4 h-4 text-zinc-400" />
            ) : searchMode === 'text' ? (
              <FileText className="w-4 h-4 text-zinc-400" />
            ) : (
              <Sparkles className="w-4 h-4 text-zinc-400" />
            )}
            <span>3. Suspect Identification <span className="text-rose-400">*</span></span>
          </h2>
          {searchMode === 'photo' && (
            <div className="flex items-center gap-2">
              {suspectPresets.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowSamplePhotos((prev) => !prev)}
                  className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs font-medium text-zinc-300 flex items-center gap-1.5 transition-colors"
                >
                  <FolderOpen className="w-3.5 h-3.5" />
                  <span>{showSamplePhotos ? 'Hide Samples' : 'Choose Sample'}</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => photoInputRef.current?.click()}
                disabled={uploadingPhoto}
                className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-xs font-medium text-zinc-200 flex items-center gap-1.5 transition-colors"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{uploadingPhoto ? 'Uploading...' : 'Upload Photo'}</span>
              </button>
              <input ref={photoInputRef} type="file" accept="image/*" onChange={handlePhotoUpload} className="hidden" />
            </div>
          )}
        </div>

        {/* Identification Mode Selector */}
        <div className="inline-flex rounded-lg bg-zinc-950 border border-zinc-800 p-1 gap-1">
          <button
            type="button"
            onClick={() => { setSearchMode('photo'); setError(null); }}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 ${
              searchMode === 'photo' ? 'bg-blue-600 text-white' : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <ImageIcon className="w-3.5 h-3.5" />
            <span>Reference Photo</span>
          </button>
          <button
            type="button"
            onClick={() => { setSearchMode('text'); setError(null); }}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 ${
              searchMode === 'text' ? 'bg-blue-600 text-white' : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>Describe by Text</span>
          </button>
          <button
            type="button"
            onClick={() => { setSearchMode('auto'); setError(null); }}
            className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors flex items-center gap-1.5 ${
              searchMode === 'auto' ? 'bg-blue-600 text-white' : 'text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>Auto Detect (No Photo)</span>
          </button>
        </div>

        {searchMode === 'photo' && (
          <>
            {selectedPhoto ? (
              <div className="flex items-center gap-4 p-3 rounded-lg border border-blue-500/40 bg-blue-500/5">
                <div className="w-16 h-16 rounded-md bg-zinc-950 overflow-hidden flex-shrink-0 border border-zinc-800">
                  <img
                    src={resolveImageUrl(selectedPhoto.preview_url)}
                    alt={selectedPhoto.name}
                    className="w-full h-full object-cover"
                    onError={(e: any) => { e.currentTarget.style.display = 'none'; }}
                  />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-medium text-white truncate">{selectedPhoto.name}</p>
                  <p className="text-[11px] text-zinc-400 mt-0.5">Selected reference photo</p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedPhoto(null)}
                  className="p-1.5 rounded-md text-zinc-400 hover:text-white hover:bg-zinc-800 transition-colors"
                  title="Remove selected photo"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <div className="p-6 rounded-lg border border-dashed border-zinc-800 bg-zinc-950/50 text-center space-y-2">
                <ImageIcon className="w-5 h-5 text-zinc-500 mx-auto" />
                <p className="text-xs text-zinc-300">No reference photo selected yet.</p>
                <p className="text-[11px] text-zinc-500">
                  Click <span className="text-zinc-300">Upload Photo</span> or <span className="text-zinc-300">Choose Sample</span>. No photo? Switch to{' '}
                  <button
                    type="button"
                    onClick={() => { setSearchMode('text'); setError(null); }}
                    className="text-blue-400 hover:text-blue-300 underline"
                  >
                    Describe by Text
                  </button>{' '}
                  or{' '}
                  <button
                    type="button"
                    onClick={() => { setSearchMode('auto'); setError(null); }}
                    className="text-blue-400 hover:text-blue-300 underline"
                  >
                    Auto Detect
                  </button>.
                </p>
              </div>
            )}

            {showSamplePhotos && (
              <div className="flex flex-wrap gap-3 pt-1">
                {suspectPresets.map((p) => {
                  const active = selectedPhoto?.image_path === p.image_path;
                  return (
                    <button
                      type="button"
                      key={p.image_path}
                      onClick={() => {
                        setSelectedPhoto(active ? null : p);
                        if (!active) setShowSamplePhotos(false);
                      }}
                      className={`w-28 rounded-lg overflow-hidden border text-left transition-colors ${
                        active ? 'border-blue-500 bg-blue-500/10' : 'border-zinc-800 bg-zinc-900/60 hover:border-zinc-700'
                      }`}
                    >
                      <div className="h-28 bg-zinc-950 overflow-hidden">
                        <img
                          src={resolveImageUrl(p.preview_url)}
                          alt={p.name}
                          className="w-full h-full object-cover"
                          onError={(e: any) => { e.currentTarget.style.display = 'none'; }}
                        />
                      </div>
                      <p className="p-1.5 text-[10px] font-medium text-zinc-200 truncate">{p.name}</p>
                    </button>
                  );
                })}
              </div>
            )}
          </>
        )}

        {searchMode === 'text' && (
          <div className="space-y-2">
            <label className="text-xs text-zinc-300 block">
              Describe the suspect <span className="text-rose-400">*</span>
            </label>
            <textarea
              rows={3}
              value={suspectDescription}
              onChange={(e) => setSuspectDescription(e.target.value)}
              placeholder="e.g. Man in a red hoodie and blue jeans, or woman wearing a white dress walking near the doorway"
              className="vt-input w-full px-3 py-2 text-xs resize-none"
            />
            <p className="text-[11px] text-zinc-500">
              All people in the video will be tracked first, then matched against your description (CLIP semantic search / attribute fallback) as decision-support leads.
            </p>
          </div>
        )}

        {searchMode === 'auto' && (
          <div className="p-4 rounded-lg border border-zinc-800 bg-zinc-950/50 space-y-1.5">
            <p className="text-xs font-medium text-zinc-200">Automatic mode — no photo or description needed</p>
            <p className="text-[11px] text-zinc-400">
              Tracks every person in the footage, then clusters people by walking style and body shape to flag anyone who appears at different times wearing different-colored clothes.
            </p>
          </div>
        )}

        {/* Simple tuning row */}
        <div className="pt-3 border-t border-zinc-800/80 grid grid-cols-2 gap-4 text-xs">
          <div>
            <div className="flex justify-between mb-1 text-zinc-400">
              <span>Frame Sampling</span>
              <span className="font-mono text-zinc-200">Every {samplingInterval} frames</span>
            </div>
            <input type="range" min={1} max={10} value={samplingInterval} onChange={(e) => setSamplingInterval(Number(e.target.value))} className="w-full accent-blue-500" />
          </div>
          <div>
            <div className="flex justify-between mb-1 text-zinc-400">
              <span>Detection Confidence</span>
              <span className="font-mono text-zinc-200">{Math.round(detectionConfidence * 100)}%</span>
            </div>
            <input type="range" min={0.15} max={0.75} step={0.05} value={detectionConfidence} onChange={(e) => setDetectionConfidence(Number(e.target.value))} className="w-full accent-blue-500" />
          </div>
        </div>
      </section>

      {/* Run Action + Live Progress Bar + Inline Error Visibility */}
      <div className="space-y-3">
        {error && (
          <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 flex-shrink-0" />
            <span>{error}</span>
          </div>
        )}
        {running && (
          <div className="vt-card p-4 space-y-2.5 border-blue-500/30">
            <div className="flex items-center justify-between gap-3 text-xs">
              <span className="text-zinc-200 font-medium truncate">{stageText || 'Analyzing footage...'}</span>
              <span className="font-mono text-blue-400 font-semibold tabular-nums">{progressPct}%</span>
            </div>
            <div className="w-full h-2 rounded-full bg-zinc-800 overflow-hidden">
              <div
                className="h-full rounded-full bg-blue-500 transition-all duration-500 ease-out"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            <p className="text-[11px] text-zinc-500">Please keep this tab open while footage is processed.</p>
          </div>
        )}
        <div className="flex items-center justify-between gap-4">
          <span className="text-xs text-zinc-400">
            {running ? `Processing (${progressPct}%)...` : 'Results are saved automatically to your case workspace.'}
          </span>
          <button
            type="submit"
            disabled={running}
            className="px-5 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 disabled:text-zinc-500 text-white rounded-lg text-xs font-medium transition-colors flex items-center gap-2"
          >
            {running ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
            <span>{running ? `Analyzing ${progressPct}%` : 'Start Analysis'}</span>
          </button>
        </div>
      </div>

      {/* Fresh Result Banner */}
      {result && (
        <section className="vt-card p-5 border-emerald-500/30 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-emerald-400">
              <CheckCircle2 className="w-4 h-4" />
              <span className="text-sm font-medium">Analysis complete</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => navigate('/search', { replace: true })}
                className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-medium text-white transition-colors"
              >
                Open Suspect Search
              </button>
              <button
                type="button"
                onClick={() => navigate('/evidence', { replace: true })}
                className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs font-medium text-white transition-colors"
              >
                Open Evidence
              </button>
              <button
                type="button"
                onClick={() => navigate('/reports', { replace: true })}
                className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white transition-colors"
              >
                View Report
              </button>
            </div>
          </div>
          <p className="text-xs text-zinc-400">
            Case ID: <span className="font-mono text-zinc-200">{result.investigation_id}</span> ·
            Tracks: <span className="text-zinc-200">{result.tracks_detected ?? result.total_tracks ?? '—'}</span>
            {result.mode === 'text' && (
              <> · Text search: <span className="text-zinc-200">{result.matches ?? 0} candidate lead(s)</span></>
            )}
            {result.mode === 'auto' && (
              <> · Auto-cluster: <span className="text-zinc-200">{result.matches ?? 0} flagged pair(s)</span></>
            )}
          </p>
          {result.warning && (
            <p className="text-[11px] text-amber-300">{result.warning}</p>
          )}
        </section>
      )}
    </form>
  );
};
