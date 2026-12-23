import React, { useState, useEffect, useRef } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import {
  Activity, CheckCircle2, AlertTriangle, Upload,
  ArrowRight, RefreshCw, AlertCircle, X, FileVideo
} from 'lucide-react';
import { api } from '../services/api';
import { PersonTrack } from '../types';

export const GaitAnalysisPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [tracks, setTracks] = useState<PersonTrack[]>([]);
  const [selectedTrackId, setSelectedTrackId] = useState<string>('');
  const [gaitData, setGaitData] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Real backend walking-clip comparison
  const [refVideoFile, setRefVideoFile] = useState<File | null>(null);
  const [comparing, setComparing] = useState(false);
  const [comparisonResult, setComparisonResult] = useState<any | null>(null);

  useEffect(() => {
    if (!activeCaseId) return;
    setLoading(true);
    setError(null);
    setComparisonResult(null);
    api.listTracks(activeCaseId)
      .then((list) => {
        setTracks(list);
        setSelectedTrackId(list.length > 0 ? list[0].id : '');
      })
      .catch((err) => setError(err.message || 'Failed to load tracks'))
      .finally(() => setLoading(false));
  }, [activeCaseId]);

  useEffect(() => {
    if (!selectedTrackId) {
      setGaitData(null);
      return;
    }
    setComparisonResult(null);
    api.getTrackGait(selectedTrackId)
      .then((data) => setGaitData(data))
      .catch(() => setGaitData(null));
  }, [selectedTrackId]);

  const handleRefUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !selectedTrackId) return;
    setRefVideoFile(file);
    setComparing(true);
    setError(null);
    setComparisonResult(null);
    try {
      const res = await api.compareTrackGait(selectedTrackId, file);
      setComparisonResult(res);
    } catch (err: any) {
      setError(err.message || 'Failed to analyze reference walking clip');
    } finally {
      setComparing(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const selectedTrack = tracks.find((t) => t.id === selectedTrackId);

  return (
    <div className="max-w-5xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Gait Analysis</h1>
          <p className="text-xs text-zinc-400 mt-1">
            Kinematic stride cadence extraction and real walking-clip comparison (decision support only).
          </p>
        </div>
        {selectedTrack && (
          <button
            onClick={() => navigate(`/evidence?t=${selectedTrack.first_timestamp}`)}
            className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs font-medium text-blue-400 flex items-center gap-1.5 transition-colors"
          >
            <span>Open in Evidence</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </button>
        )}
      </div>

      {/* Honest Methodology Notice */}
      <div className="p-3.5 rounded-lg bg-zinc-900/70 border border-zinc-800 flex items-start gap-2.5 text-xs text-zinc-300">
        <AlertTriangle className="w-4 h-4 text-amber-400 flex-shrink-0 mt-0.5" />
        <p className="leading-relaxed">
          Still photographs cannot measure gait. Gait comparison requires a multi-second walking video clip. This engine measures <span className="text-white font-medium">kinematic stride cadence (steps/min)</span> and cycle timing — no learned biometric gait-identity model (e.g., GaitSet/GaitGL) is installed.
        </p>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Track Selector */}
      <section className="vt-card p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="space-y-1.5">
          <label className="text-xs text-zinc-400 block">Select Track</label>
          <select
            value={selectedTrackId}
            onChange={(e) => setSelectedTrackId(e.target.value)}
            disabled={loading || tracks.length === 0}
            className="vt-input text-xs px-3 py-2 min-w-[260px]"
          >
            {tracks.length === 0 && <option value="">No tracks available</option>}
            {tracks.map((t) => (
              <option key={t.id} value={t.id} className="bg-[#0E0E11] text-zinc-100">
                Track #{t.tracker_id} ({t.observation_count} frames · {t.data_quality} quality)
              </option>
            ))}
          </select>
        </div>
        {gaitData && (
          <div className="text-right">
            <span className="text-[11px] text-zinc-500 block">Sequence Status</span>
            <span className={`text-xs font-medium uppercase ${
              gaitData.quality_status === 'valid_sequence' ? 'text-emerald-400' : 'text-amber-400'
            }`}>
              {(gaitData.quality_status || 'unknown').replace(/_/g, ' ')}
            </span>
          </div>
        )}
      </section>

      {/* Metrics Grid */}
      {gaitData && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className="vt-card p-5 space-y-2">
            <div className="flex items-center justify-between text-xs text-zinc-400">
              <span>Estimated Stride Cadence</span>
              <Activity className="w-4 h-4 text-blue-400" />
            </div>
            <div className="text-3xl font-semibold text-white font-mono tabular-nums">
              {gaitData.stride_cadence > 0 ? gaitData.stride_cadence.toFixed(1) : 'N/A'}
              {gaitData.stride_cadence > 0 && (
                <span className="text-xs font-sans font-normal text-zinc-500 ml-1.5">steps/min</span>
              )}
            </div>
            <p className="text-[11px] text-zinc-500 leading-relaxed">
              Derived from bounding-box leg oscillation across consecutive sampled frames.
            </p>
          </div>

          <div className="vt-card p-5 space-y-3">
            <h3 className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
              <span>Sequence Feasibility</span>
            </h3>
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-zinc-400">Duration (≥2.0s)</span>
                <span className={`font-mono ${gaitData.duration_seconds >= 2.0 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {Number(gaitData.duration_seconds || 0).toFixed(1)}s
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-zinc-400">Frames (≥15)</span>
                <span className={`font-mono ${gaitData.frame_count >= 15 ? 'text-emerald-400' : 'text-rose-400'}`}>
                  {gaitData.frame_count}
                </span>
              </div>
              <div className="flex justify-between">
                <span className="text-zinc-400">Motion</span>
                <span className={gaitData.is_walking ? 'text-emerald-400' : 'text-amber-400'}>
                  {gaitData.is_walking ? 'Walking' : 'Stationary / Short'}
                </span>
              </div>
            </div>
          </div>

          <div className="vt-card p-5 space-y-2">
            <h3 className="text-xs font-medium text-zinc-200">Diagnostic Note</h3>
            <p className="text-xs text-zinc-400 leading-relaxed">
              {gaitData.explanation || 'No additional kinematic details available.'}
            </p>
          </div>
        </div>
      )}

      {/* Real Reference Clip Comparison */}
      <section className="vt-card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-medium text-white">Compare Against Walking Reference Clip</h2>
            <p className="text-xs text-zinc-400 mt-0.5">
              Upload a 2–3s walking clip to extract real reference cadence and compare against Track #{selectedTrack?.tracker_id ?? '—'}.
            </p>
          </div>
          <button
            type="button"
            disabled={!selectedTrackId || comparing}
            onClick={() => fileInputRef.current?.click()}
            className="px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 disabled:text-zinc-500 text-white text-xs font-medium flex items-center gap-1.5 transition-colors"
          >
            {comparing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Upload className="w-3.5 h-3.5" />}
            <span>{comparing ? 'Analyzing clip...' : 'Upload Walking Clip'}</span>
          </button>
          <input ref={fileInputRef} type="file" accept="video/*" onChange={handleRefUpload} className="hidden" />
        </div>

        {!refVideoFile && !comparisonResult && (
          <div className="p-6 rounded-lg border border-dashed border-zinc-800 bg-zinc-950/50 text-center space-y-1.5">
            <FileVideo className="w-5 h-5 text-zinc-500 mx-auto" />
            <p className="text-xs text-zinc-300">No walking reference clip uploaded yet.</p>
            <p className="text-[11px] text-zinc-500">MP4, AVI, MOV, MKV, or WebM supported.</p>
          </div>
        )}

        {comparisonResult && (
          <div className="p-4 rounded-lg bg-zinc-950/70 border border-zinc-800 space-y-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-white truncate">
                Compared with: {comparisonResult.reference_filename}
              </span>
              <button
                onClick={() => { setRefVideoFile(null); setComparisonResult(null); }}
                className="p-1 rounded text-zinc-500 hover:text-white hover:bg-zinc-800"
                title="Clear comparison"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800/80">
                <span className="text-[10px] text-zinc-500 block">Track #{comparisonResult.tracker_id}</span>
                <span className="font-mono text-sm font-semibold text-white">
                  {comparisonResult.candidate_cadence != null ? `${comparisonResult.candidate_cadence} spm` : 'N/A'}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800/80">
                <span className="text-[10px] text-zinc-500 block">Reference Clip</span>
                <span className="font-mono text-sm font-semibold text-white">
                  {comparisonResult.reference_cadence != null ? `${comparisonResult.reference_cadence} spm` : 'N/A'}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800/80">
                <span className="text-[10px] text-zinc-500 block">Cadence Delta</span>
                <span className="font-mono text-sm font-semibold text-blue-400">
                  {comparisonResult.cadence_delta_spm != null ? `${comparisonResult.cadence_delta_spm} spm` : '—'}
                </span>
              </div>
              <div className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800/80">
                <span className="text-[10px] text-zinc-500 block">Kinematic Rhythm</span>
                <span className="font-mono text-sm font-semibold text-emerald-400">
                  {comparisonResult.kinematic_similarity != null
                    ? `${Math.round(comparisonResult.kinematic_similarity * 100)}%`
                    : '—'}
                </span>
              </div>
            </div>

            <p className="text-xs text-zinc-300 leading-relaxed">{comparisonResult.explanation}</p>
            <p className="text-[11px] text-amber-400/90 border-t border-zinc-800/80 pt-2">
              {comparisonResult.disclaimer}
            </p>
          </div>
        )}
      </section>
    </div>
  );
};
