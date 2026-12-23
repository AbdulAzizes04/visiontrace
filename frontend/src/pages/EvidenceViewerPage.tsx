import React, { useState, useEffect, useRef } from 'react';
import { useOutletContext, useSearchParams, useNavigate } from 'react-router-dom';
import {
  Play, Pause, SkipBack, SkipForward, Camera, Download,
  Users, Video, AlertCircle, ShieldCheck, ArrowLeft, FileText
} from 'lucide-react';
import { api } from '../services/api';
import { Video as VideoType, PersonTrack, ActivityEvent } from '../types';
import { resolveImageUrl } from '../utils/imageUrl';

export const EvidenceViewerPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [videos, setVideos] = useState<VideoType[]>([]);
  const [selectedVideo, setSelectedVideo] = useState<VideoType | null>(null);
  const [tracks, setTracks] = useState<PersonTrack[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<PersonTrack | null>(null);
  const [trackObservations, setTrackObservations] = useState<any[]>([]);
  const [allVideoObservations, setAllVideoObservations] = useState<any[]>([]);
  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [suspectTrackerIds, setSuspectTrackerIds] = useState<Set<number>>(new Set());
  const [eventFilter, setEventFilter] = useState<'suspects' | 'all'>('suspects');

  const videoRef = useRef<HTMLVideoElement>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [speed, setSpeed] = useState(1.0);
  const [activeDetections, setActiveDetections] = useState<any[]>([]);

  // Privacy View, Integrity & Report download
  const [viewMode, setViewMode] = useState<'original' | 'anime'>('original');
  const [animeReady, setAnimeReady] = useState(false);
  const [renderingAnime, setRenderingAnime] = useState(false);
  const [integrityMsg, setIntegrityMsg] = useState<string | null>(null);
  const [downloadingReport, setDownloadingReport] = useState(false);

  // Snapshot modal
  const [snapshotUrl, setSnapshotUrl] = useState<string | null>(null);
  const [snapshotTitle, setSnapshotTitle] = useState('');
  const [snapshotNotes, setSnapshotNotes] = useState('');
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeCaseId) return;
    setError(null);
    Promise.all([
      api.listVideos(activeCaseId),
      api.listTracks(activeCaseId),
      api.getActivityEvents(activeCaseId),
      api.getAnalyticsOverview(activeCaseId).catch(() => null),
    ])
      .then(([vids, trks, evs, ov]) => {
        setVideos(vids);
        setTracks(trks);
        setEvents(evs);

        // Identify suspect candidate tracker IDs (confirmed first, else top matched candidates)
        const sIds = new Set<number>();
        if (ov?.suspect_candidates?.length) {
          const confirmed = ov.suspect_candidates.filter((c: any) => c.review_status === 'confirmed_match');
          const pool = confirmed.length ? confirmed : ov.suspect_candidates.slice(0, 2);
          pool.forEach((c: any) => { if (c.tracker_id != null) sIds.add(Number(c.tracker_id)); });
        }
        setSuspectTrackerIds(sIds);

        const vParam = searchParams.get('v');
        const activeVid = (vParam && vids.find(v => v.id === vParam)) || vids[0] || null;
        setSelectedVideo(activeVid);
        setAnimeReady(Boolean(activeVid?.anime_available));
        if (activeVid) {
          api.getVideoObservations(activeVid.id).then(setAllVideoObservations).catch(() => {});
        }
        const tParam = searchParams.get('t');
        if (tParam) {
          const t = parseFloat(tParam);
          if (!isNaN(t)) setTimeout(() => {
            if (videoRef.current) {
              videoRef.current.currentTime = t;
              setCurrentTime(t);
            }
          }, 300);
        }
      })
      .catch((err) => setError(err.message || 'Failed to load evidence'));
  }, [activeCaseId, searchParams]);

  useEffect(() => {
    if (selectedTrack) {
      api.getTrackDetail(selectedTrack.id).then(d => setTrackObservations(d.observations || [])).catch(() => {});
    } else {
      setTrackObservations([]);
    }
  }, [selectedTrack]);

  const handleTimeUpdate = () => {
    if (!videoRef.current) return;
    const curr = videoRef.current.currentTime;
    setCurrentTime(curr);
    const pool = selectedTrack && trackObservations.length ? trackObservations.map(o => ({ ...o, tracker_id: selectedTrack.tracker_id })) : allVideoObservations;
    setActiveDetections(pool.filter(o => Math.abs(o.timestamp_seconds - curr) <= 0.45));
  };

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (videoRef.current.paused) videoRef.current.play().then(() => setIsPlaying(true)).catch(() => {});
    else { videoRef.current.pause(); setIsPlaying(false); }
  };

  const seek = (sec: number) => {
    if (!videoRef.current) return;
    videoRef.current.currentTime = Math.max(0, Math.min(duration || 9999, sec));
    setCurrentTime(videoRef.current.currentTime);
  };

  const fmt = (s: number) => {
    const m = Math.floor(s / 60);
    const sec = Math.floor(s % 60);
    return `${m.toString().padStart(2, '0')}:${sec.toString().padStart(2, '0')}`;
  };

  const switchToAnime = async () => {
    setViewMode('anime');
    if (!animeReady && selectedVideo && !renderingAnime) {
      setRenderingAnime(true);
      try {
        await api.generateAnimeView(selectedVideo.id);
        setAnimeReady(true);
      } catch {
        // live frame fallback still works
      } finally {
        setRenderingAnime(false);
      }
    }
  };

  const handleDownloadReport = async () => {
    if (!activeCaseId || downloadingReport) return;
    setDownloadingReport(true);
    setError(null);
    try {
      const existing = await api.listReports(activeCaseId);
      const rep = existing.length > 0
        ? existing[0]
        : await api.generateReport(activeCaseId, {
            include_timeline: true,
            include_gait_summary: true,
            include_evidence_crops: true,
          });
      const link = document.createElement('a');
      link.href = rep.download_url;
      link.download = `${rep.title || 'investigation_report'}.pdf`;
      link.target = '_blank';
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } catch (err: any) {
      setError(err.message || 'Failed to download report');
    } finally {
      setDownloadingReport(false);
    }
  };

  const captureSnapshot = () => {
    if (!videoRef.current) return;
    const v = videoRef.current;
    const canvas = document.createElement('canvas');
    canvas.width = v.videoWidth || 640;
    canvas.height = v.videoHeight || 360;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(v, 0, 0, canvas.width, canvas.height);
    setSnapshotUrl(canvas.toDataURL('image/jpeg', 0.92));
    setSnapshotTitle(`Snapshot at ${fmt(currentTime)}`);
    setSnapshotNotes('');
  };

  const saveSnapshot = async () => {
    if (!selectedVideo || !activeCaseId || !snapshotUrl) return;
    try {
      await api.saveEvidenceItem(activeCaseId, {
        video_id: selectedVideo.id,
        title: snapshotTitle,
        image_path: snapshotUrl,
        timestamp_seconds: currentTime,
        notes: snapshotNotes,
        track_id: selectedTrack?.id,
      });
      setSnapshotUrl(null);
    } catch (err: any) {
      setError(err.message || 'Failed to save snapshot');
    }
  };

  // Filter bottom timeline strip: Suspects only by default (never all bystanders!)
  const visibleEvents = events.filter((ev) => {
    if (eventFilter === 'all') return true;
    // If a track is explicitly clicked, show that track's events
    if (selectedTrack) return ev.track_id === selectedTrack.id || ev.details?.tracker_id === selectedTrack.tracker_id;
    // Explicit suspect-tagged events (from investigation engine or suspect-supporter links)
    if (ev.suspect_id || ev.event_type === 'suspect_supporter_interaction') return true;
    // Events belonging to matched/confirmed suspect candidate tracker IDs
    const evTid = ev.details?.tracker_id;
    if (evTid != null && suspectTrackerIds.has(Number(evTid))) return true;
    return false;
  });

  return (
    <div className="space-y-5">
      {/* Header with Back & Download Report */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/investigations')}
            className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300 hover:text-white transition-colors"
            title="Back to Cases"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div>
            <h1 className="text-xl font-semibold text-white tracking-tight">Video Evidence</h1>
            <p className="text-xs text-zinc-400 mt-0.5">Original and privacy-anonymized playback with suspect timeline.</p>
          </div>
        </div>

        {selectedVideo && (
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex bg-zinc-900 border border-zinc-800 rounded-lg p-0.5 text-xs">
              <button
                onClick={() => setViewMode('original')}
                className={`px-3 py-1 rounded-md font-medium transition-colors ${viewMode === 'original' ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:text-zinc-200'}`}
              >
                Original
              </button>
              <button
                onClick={switchToAnime}
                className={`px-3 py-1 rounded-md font-medium transition-colors ${viewMode === 'anime' ? 'bg-blue-600 text-white' : 'text-zinc-400 hover:text-zinc-200'}`}
              >
                {renderingAnime ? 'Rendering...' : 'Anime View'}
              </button>
            </div>
            <button
              onClick={async () => {
                try {
                  const res = await api.verifyVideoIntegrity(selectedVideo.id);
                  setIntegrityMsg(res.message);
                } catch (e: any) {
                  setIntegrityMsg(e.message || 'Verification failed');
                }
              }}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-300 flex items-center gap-1.5 transition-colors"
            >
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span>Verify Hash</span>
            </button>
            <button
              onClick={handleDownloadReport}
              disabled={downloadingReport}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 text-xs font-medium text-white flex items-center gap-1.5 transition-colors"
            >
              <FileText className="w-3.5 h-3.5" />
              <span>{downloadingReport ? 'Preparing...' : 'Download Report'}</span>
            </button>
            {videos.length > 1 && (
              <select
                value={selectedVideo.id}
                onChange={(e) => {
                  const found = videos.find(v => v.id === e.target.value);
                  if (found) { setSelectedVideo(found); setAnimeReady(Boolean(found.anime_available)); }
                }}
                className="vt-input text-xs px-2.5 py-1.5"
              >
                {videos.map(v => <option key={v.id} value={v.id}>{v.original_name}</option>)}
              </select>
            )}
          </div>
        )}
      </div>

      {integrityMsg && (
        <div className="px-3.5 py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center justify-between">
          <span>{integrityMsg}</span>
          <button onClick={() => setIntegrityMsg(null)} className="text-emerald-400 hover:text-white ml-2">Dismiss</button>
        </div>
      )}

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
        {/* Player */}
        <div className="lg:col-span-3 space-y-4">
          <div className="relative rounded-xl bg-black border border-zinc-800 overflow-hidden aspect-video flex items-center justify-center">
            {selectedVideo ? (
              <>
                <video
                  key={`${selectedVideo.id}-${viewMode}-${animeReady ? 'ready' : 'live'}`}
                  ref={videoRef}
                  src={viewMode === 'anime' && animeReady ? `/api/v1/videos/${selectedVideo.id}/stream-anime` : `/api/v1/videos/${selectedVideo.id}/stream`}
                  onTimeUpdate={handleTimeUpdate}
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onLoadedMetadata={() => {
                    if (videoRef.current) {
                      setDuration(videoRef.current.duration);
                      if (currentTime > 0) videoRef.current.currentTime = currentTime;
                    }
                  }}
                  onEnded={() => setIsPlaying(false)}
                  className="w-full h-full object-contain"
                  playsInline
                />
                {viewMode === 'anime' && !animeReady && (
                  <img
                    src={`/api/v1/videos/${selectedVideo.id}/frame-anime?t=${Math.floor(currentTime * 4) / 4}`}
                    alt="Anonymized preview"
                    className="absolute inset-0 w-full h-full object-contain pointer-events-none"
                  />
                )}
                {activeDetections.map((det, idx) => {
                  const el = videoRef.current;
                  if (!el || !el.videoWidth || !el.videoHeight) return null;
                  const [x1, y1, x2, y2] = det.bbox;
                  const hi = selectedTrack && (det.track_id === selectedTrack.id || det.tracker_id === selectedTrack.tracker_id);
                  return (
                    <div
                      key={idx}
                      className={`absolute border-2 pointer-events-none ${hi ? 'border-blue-400 bg-blue-500/15' : 'border-emerald-400/80'}`}
                      style={{
                        left: `${(x1 / el.videoWidth) * 100}%`,
                        top: `${(y1 / el.videoHeight) * 100}%`,
                        width: `${((x2 - x1) / el.videoWidth) * 100}%`,
                        height: `${((y2 - y1) / el.videoHeight) * 100}%`,
                      }}
                    >
                      <span className={`absolute -top-5 left-0 px-1.5 py-0.5 rounded text-[10px] font-mono font-medium text-white ${hi ? 'bg-blue-600' : 'bg-zinc-900/90'}`}>
                        #{det.tracker_id}
                      </span>
                    </div>
                  );
                })}
              </>
            ) : (
              <div className="text-center text-zinc-500 text-xs space-y-2">
                <Video className="w-8 h-8 mx-auto text-zinc-700" />
                <p>No video available for this case.</p>
              </div>
            )}
          </div>

          {/* Controls */}
          <div className="vt-card p-4 space-y-3">
            <input
              type="range"
              min={0}
              max={duration || 100}
              step={0.05}
              value={currentTime}
              onChange={(e) => seek(Number(e.target.value))}
              className="w-full accent-blue-500 cursor-pointer"
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <button onClick={() => seek(currentTime - 1 / (selectedVideo?.fps || 25))} className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300">
                  <SkipBack className="w-3.5 h-3.5" />
                </button>
                <button onClick={togglePlay} className="px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium flex items-center gap-1.5">
                  {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                  <span>{isPlaying ? 'Pause' : 'Play'}</span>
                </button>
                <button onClick={() => seek(currentTime + 1 / (selectedVideo?.fps || 25))} className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300">
                  <SkipForward className="w-3.5 h-3.5" />
                </button>
                <span className="text-xs font-mono text-zinc-400 ml-2 tabular-nums">
                  {fmt(currentTime)} / {fmt(duration)}
                </span>
              </div>

              <div className="flex items-center gap-2">
                <div className="flex bg-zinc-900 border border-zinc-800 rounded-lg p-0.5 text-[11px]">
                  {[0.5, 1, 2].map(s => (
                    <button
                      key={s}
                      onClick={() => { if (videoRef.current) videoRef.current.playbackRate = s; setSpeed(s); }}
                      className={`px-2 py-0.5 rounded font-medium ${speed === s ? 'bg-zinc-800 text-white' : 'text-zinc-400'}`}
                    >
                      {s}x
                    </button>
                  ))}
                </div>
                <button onClick={captureSnapshot} className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-200 flex items-center gap-1.5">
                  <Camera className="w-3.5 h-3.5" />
                  <span>Snapshot</span>
                </button>
              </div>
            </div>
          </div>

          {/* Suspect-Only Event Timeline Strip */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-zinc-300">
                {eventFilter === 'suspects'
                  ? `Suspect Timeline (${visibleEvents.length})`
                  : `All Events (${visibleEvents.length})`}
              </span>
              <div className="inline-flex bg-zinc-900 border border-zinc-800 rounded-lg p-0.5 text-[11px]">
                <button
                  onClick={() => setEventFilter('suspects')}
                  className={`px-2.5 py-0.5 rounded font-medium ${eventFilter === 'suspects' ? 'bg-zinc-800 text-white' : 'text-zinc-400'}`}
                >
                  Suspects only
                </button>
                <button
                  onClick={() => setEventFilter('all')}
                  className={`px-2.5 py-0.5 rounded font-medium ${eventFilter === 'all' ? 'bg-zinc-800 text-white' : 'text-zinc-400'}`}
                >
                  All
                </button>
              </div>
            </div>

            {visibleEvents.length > 0 ? (
              <div className="flex gap-2 overflow-x-auto pb-1">
                {visibleEvents.slice(0, 24).map(ev => (
                  <button
                    key={ev.id}
                    onClick={() => seek(ev.timestamp_seconds)}
                    className="flex-shrink-0 px-3 py-1.5 rounded-lg bg-[#131317] hover:bg-zinc-800 border border-zinc-800/80 text-left transition-colors"
                  >
                    <div className="flex items-center gap-2 text-[10px] font-mono">
                      <span className="text-blue-400 tabular-nums">{fmt(ev.timestamp_seconds)}</span>
                      {ev.details?.tracker_id != null && (
                        <span className="text-zinc-500">#{ev.details.tracker_id}</span>
                      )}
                    </div>
                    <span className="text-[11px] text-zinc-300 capitalize">{ev.event_type.replace(/_/g, ' ')}</span>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-xs text-zinc-500 py-2">
                No suspect-specific events flagged yet. Run a suspect search or select a track on the right.
              </p>
            )}
          </div>
        </div>

        {/* Tracks List */}
        <div className="vt-card p-4 flex flex-col max-h-[560px]">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
              <Users className="w-3.5 h-3.5 text-zinc-400" />
              <span>Tracks ({tracks.length})</span>
            </h3>
            {selectedTrack && (
              <button onClick={() => setSelectedTrack(null)} className="text-[11px] text-blue-400 hover:text-blue-300">
                Show all
              </button>
            )}
          </div>
          <div className="space-y-1.5 overflow-y-auto flex-1 pr-1">
            {tracks.map(t => {
              const active = selectedTrack?.id === t.id;
              const isSuspect = suspectTrackerIds.has(Number(t.tracker_id));
              return (
                <button
                  key={t.id}
                  onClick={() => { setSelectedTrack(active ? null : t); if (!active) seek(t.first_timestamp); }}
                  className={`w-full p-2 rounded-lg border text-left flex items-center gap-2.5 transition-colors ${
                    active ? 'bg-blue-500/10 border-blue-500/40' : 'bg-zinc-900/50 border-zinc-800/80 hover:border-zinc-700'
                  }`}
                >
                  <div className="w-9 h-12 rounded bg-zinc-950 overflow-hidden flex-shrink-0 flex items-center justify-center">
                    {t.best_crop_url ? (
                      <img src={resolveImageUrl(t.best_crop_url)} alt="" className="w-full h-full object-cover" onError={(e: any) => { e.currentTarget.style.display = 'none'; }} />
                    ) : <Users className="w-3.5 h-3.5 text-zinc-600" />}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-1">
                      <p className="text-xs font-medium text-white">Track #{t.tracker_id}</p>
                      {isSuspect && <span className="text-[9px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400">Suspect</span>}
                    </div>
                    <p className="text-[10px] font-mono text-zinc-400 tabular-nums">{fmt(t.first_timestamp)} – {fmt(t.last_timestamp)}</p>
                  </div>
                </button>
              );
            })}
            {tracks.length === 0 && <p className="text-xs text-zinc-500 text-center py-8">No tracks yet.</p>}
          </div>
        </div>
      </div>

      {/* Snapshot Modal */}
      {snapshotUrl && (
        <div className="fixed inset-0 z-50 bg-black/75 flex items-center justify-center p-4">
          <div className="vt-card max-w-md w-full p-5 space-y-4">
            <h3 className="text-sm font-medium text-white">Save Evidence Snapshot</h3>
            <img src={snapshotUrl} alt="Snapshot" className="w-full rounded-lg border border-zinc-800" />
            <input type="text" value={snapshotTitle} onChange={(e) => setSnapshotTitle(e.target.value)} className="vt-input w-full px-3 py-2 text-xs" />
            <textarea rows={2} value={snapshotNotes} onChange={(e) => setSnapshotNotes(e.target.value)} placeholder="Notes..." className="vt-input w-full px-3 py-2 text-xs resize-none" />
            <div className="flex items-center justify-between">
              <a href={snapshotUrl} download="snapshot.jpg" className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                <Download className="w-3.5 h-3.5" /> Download
              </a>
              <div className="flex gap-2">
                <button onClick={() => setSnapshotUrl(null)} className="px-3 py-1.5 rounded-lg bg-zinc-900 border border-zinc-800 text-xs text-zinc-300">Cancel</button>
                <button onClick={saveSnapshot} className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white">Save</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
