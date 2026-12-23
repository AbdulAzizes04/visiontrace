import React, { useState, useEffect } from 'react';
import { useOutletContext, Link } from 'react-router-dom';
import { Search, Upload, Check, X, Shuffle, RefreshCw, AlertCircle, Users, Video } from 'lucide-react';
import { api } from '../services/api';
import { SearchResult } from '../types';
import { resolveImageUrl } from '../utils/imageUrl';
import { ExplainabilityPanel } from '../components/ExplainabilityPanel';

export const SuspectSearchPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();

  const [mode, setMode] = useState<'photo' | 'auto' | 'text'>('photo');

  // Photo Fusion
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoPreview, setPhotoPreview] = useState<string | null>(null);
  const [gaitFile, setGaitFile] = useState<File | null>(null);
  const [heightCm, setHeightCm] = useState('');
  const [threshold, setThreshold] = useState(0.40);
  const [searching, setSearching] = useState(false);
  const [photoResult, setPhotoResult] = useState<SearchResult | null>(null);

  // Auto Mode
  const [autoSim, setAutoSim] = useState(0.65);
  const [autoColor, setAutoColor] = useState(0.30);
  const [autoLoading, setAutoLoading] = useState(false);
  const [autoResult, setAutoResult] = useState<any | null>(null);

  // Text Search
  const [queryText, setQueryText] = useState('person wearing a red hoodie');
  const [textThreshold, setTextThreshold] = useState(0.20);
  const [textResult, setTextResult] = useState<SearchResult | null>(null);

  const [notes, setNotes] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!activeCaseId) return;
    api.getAutoClusterMatches(activeCaseId)
      .then((res) => {
        if (res.matches?.length) {
          setAutoResult({ cloth_change_flags: res.cloth_change_flags || [], all_pairs: res.matches || [], clusters: [] });
        }
      })
      .catch(() => {});
  }, [activeCaseId]);

  const fmt = (s: number) => `${Math.floor(s / 60).toString().padStart(2, '0')}:${Math.floor(s % 60).toString().padStart(2, '0')}`;

  const logThreshold = async (val: number, ctx: string) => {
    if (!activeCaseId) return;
    try {
      await api.logThresholdAdjustment(activeCaseId, val, ctx);
      setNotice(`Threshold set to ${Math.round(val * 100)}% (logged).`);
    } catch { /* non-fatal */ }
  };

  const runPhoto = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCaseId) return setError('Select a case first.');
    if (!photoFile) return setError('Upload a suspect photo first.');
    setSearching(true); setError(null); setNotice(null);
    try {
      const hVal = heightCm.trim() ? parseFloat(heightCm) : null;
      setPhotoResult(await api.searchByPhoto(activeCaseId, photoFile, threshold, gaitFile, hVal));
    } catch (err: any) {
      setError(err.message || 'Search failed');
    } finally {
      setSearching(false);
    }
  };

  const runAuto = async () => {
    if (!activeCaseId) return setError('Select a case first.');
    setAutoLoading(true); setError(null); setNotice(null);
    try {
      const res = await api.runAutoCluster(activeCaseId, autoSim, autoColor);
      setAutoResult(res);
      setNotice(`Found ${res.cluster_count || 0} cluster(s) and ${res.cloth_change_flags?.length || 0} cloth-change alert(s).`);
    } catch (err: any) {
      setError(err.message || 'Auto clustering failed');
    } finally {
      setAutoLoading(false);
    }
  };

  const runText = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCaseId || !queryText.trim()) return;
    setSearching(true); setError(null);
    try {
      setTextResult(await api.searchByText(activeCaseId, queryText, textThreshold));
    } catch (err: any) {
      setError(err.message || 'Text search failed');
    } finally {
      setSearching(false);
    }
  };

  const reviewCandidate = async (id: string, status: 'confirmed_match' | 'rejected') => {
    try {
      await api.updateCandidateStatus(id, status, notes[id] || '');
      setNotice(`Saved decision: ${status.replace('_', ' ')} (audit logged).`);
      if (photoResult) {
        setPhotoResult({ ...photoResult, candidates: photoResult.candidates.map(c => c.id === id ? { ...c, review_status: status } : c) });
      }
      if (textResult) {
        setTextResult({ ...textResult, candidates: textResult.candidates.map(c => c.id === id ? { ...c, review_status: status } : c) });
      }
    } catch (err: any) {
      setError(err.message || 'Failed to save decision');
    }
  };

  const reviewPair = async (id: string, status: 'confirmed_same_person' | 'rejected_different_person') => {
    try {
      await api.updateAutoClusterStatus(id, status, notes[id] || '');
      setNotice(`Saved decision: ${status.replace(/_/g, ' ')} (audit logged).`);
      if (autoResult) {
        const mapFn = (list: any[]) => (list || []).map(m => m.id === id ? { ...m, review_status: status } : m);
        setAutoResult({ ...autoResult, cloth_change_flags: mapFn(autoResult.cloth_change_flags), all_pairs: mapFn(autoResult.all_pairs) });
      }
    } catch (err: any) {
      setError(err.message || 'Failed to save decision');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Suspect Search</h1>
          <p className="text-xs text-zinc-400 mt-1">Matches are decision-support leads. Every review action is audit logged.</p>
        </div>

        {/* Segmented Control */}
        <div className="inline-flex bg-zinc-900 border border-zinc-800 rounded-lg p-0.5 text-xs">
          {([
            ['photo', 'Photo Search'],
            ['auto', 'Auto Mode'],
            ['text', 'Text Search'],
          ] as const).map(([k, label]) => (
            <button
              key={k}
              onClick={() => setMode(k)}
              className={`px-3.5 py-1.5 rounded-md font-medium transition-colors ${
                mode === k ? 'bg-zinc-800 text-white' : 'text-zinc-400 hover:text-zinc-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {notice && (
        <div className="px-3.5 py-2 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-300 flex items-center justify-between">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} className="text-emerald-400 hover:text-white">Dismiss</button>
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Photo Fusion Mode */}
      {mode === 'photo' && (
        <div className="space-y-5">
          <form onSubmit={runPhoto} className="vt-card p-5 grid grid-cols-1 md:grid-cols-3 gap-5">
            <label className="h-36 rounded-lg border border-dashed border-zinc-700 hover:border-blue-500 bg-zinc-950/60 flex flex-col items-center justify-center cursor-pointer overflow-hidden transition-colors">
              {photoPreview ? (
                <img src={photoPreview} alt="Probe" className="h-full object-contain" />
              ) : (
                <>
                  <Upload className="w-5 h-5 text-zinc-500 mb-1.5" />
                  <span className="text-xs text-zinc-300">Upload suspect photo</span>
                  <span className="text-[10px] text-zinc-500 mt-0.5">JPG, PNG, or WEBP</span>
                </>
              )}
              <input type="file" accept="image/*" onChange={(e) => { const f = e.target.files?.[0]; if (f) { setPhotoFile(f); setPhotoPreview(URL.createObjectURL(f)); } }} className="hidden" />
            </label>

            <div className="space-y-3">
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Walking gait clip (optional)</label>
                <input type="file" accept="video/*" onChange={(e) => setGaitFile(e.target.files?.[0] || null)} className="vt-input w-full text-[11px] px-2.5 py-1.5" />
              </div>
              <div>
                <label className="text-xs text-zinc-400 block mb-1">Height in cm (optional)</label>
                <input type="number" value={heightCm} onChange={(e) => setHeightCm(e.target.value)} placeholder="e.g. 176" className="vt-input w-full text-xs px-3 py-1.5" />
              </div>
            </div>

            <div className="flex flex-col justify-between gap-3">
              <div>
                <div className="flex justify-between text-xs mb-1.5">
                  <span className="text-zinc-400">Confidence threshold</span>
                  <span className="font-mono text-white tabular-nums">{Math.round(threshold * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0.10}
                  max={0.95}
                  step={0.05}
                  value={threshold}
                  onChange={(e) => setThreshold(Number(e.target.value))}
                  onMouseUp={(e) => logThreshold(Number((e.target as HTMLInputElement).value), 'photo_search')}
                  className="w-full accent-blue-500"
                />
              </div>
              <button type="submit" disabled={searching} className="w-full py-2.5 bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 text-white rounded-lg text-xs font-medium flex items-center justify-center gap-2 transition-colors">
                {searching ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                <span>{searching ? 'Searching...' : 'Search Footage'}</span>
              </button>
            </div>
          </form>

          {photoResult && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {photoResult.candidates.filter(c => c.total_score >= threshold).map((c) => (
                <div key={c.id} className="vt-card p-4 space-y-3">
                  <div className="flex gap-3.5">
                    <div className="w-16 h-24 rounded-lg bg-zinc-950 overflow-hidden flex-shrink-0 flex items-center justify-center">
                      {c.best_crop_url ? <img src={resolveImageUrl(c.best_crop_url)} alt="" className="w-full h-full object-cover" /> : <Users className="w-5 h-5 text-zinc-600" />}
                    </div>
                    <div className="flex-1 min-w-0 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-white">Track #{c.tracker_id}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300 capitalize">{c.review_status.replace(/_/g, ' ')}</span>
                      </div>
                      <p className="text-xs font-medium text-blue-400">{c.confidence_label || `${Math.round(c.total_score * 100)}% match`}</p>
                      <p className="text-[11px] font-mono text-zinc-500 tabular-nums">
                        Body {Math.round(c.body_score * 100)}% · Face {c.face_score != null ? `${Math.round(c.face_score * 100)}%` : '—'} · Gait {c.gait_score != null ? `${Math.round(c.gait_score * 100)}%` : '—'} · Height {c.height_score != null ? `${Math.round(c.height_score * 100)}%` : '—'}
                      </p>
                      <p className="text-[10px] font-mono text-zinc-500">{fmt(c.first_timestamp)} – {fmt(c.last_timestamp)}</p>
                    </div>
                  </div>
                  <input
                    type="text"
                    placeholder="Reviewer note (optional)..."
                    value={notes[c.id] || ''}
                    onChange={(e) => setNotes(prev => ({ ...prev, [c.id]: e.target.value }))}
                    className="vt-input w-full px-2.5 py-1.5 text-[11px]"
                  />
                  <div className="flex items-center justify-between pt-2 border-t border-zinc-800/80">
                    <Link to={`/evidence?t=${c.first_timestamp}&v=${c.video_id}`} className="text-xs text-zinc-400 hover:text-white flex items-center gap-1">
                      <Video className="w-3.5 h-3.5" /> View clip
                    </Link>
                    <div className="flex gap-2">
                      <button onClick={() => reviewCandidate(c.id, 'confirmed_match')} className="px-2.5 py-1 rounded-md bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/25 text-[11px] font-medium flex items-center gap-1">
                        <Check className="w-3 h-3" /> Confirm
                      </button>
                      <button onClick={() => reviewCandidate(c.id, 'rejected')} className="px-2.5 py-1 rounded-md bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/25 text-[11px] font-medium flex items-center gap-1">
                        <X className="w-3 h-3" /> Reject
                      </button>
                    </div>
                  </div>
                  <ExplainabilityPanel data={c.explainability} />
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Automatic Mode (No Photo — Cloth Change) */}
      {mode === 'auto' && (
        <div className="space-y-5">
          <div className="vt-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-medium text-white">Automatic No-Photo Clustering</h2>
                <p className="text-xs text-zinc-400 mt-0.5">Groups movers by walking style and body shape to flag possible clothing changes.</p>
              </div>
              <button onClick={runAuto} disabled={autoLoading} className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 text-white rounded-lg text-xs font-medium flex items-center gap-1.5">
                {autoLoading ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Shuffle className="w-3.5 h-3.5" />}
                <span>{autoLoading ? 'Scanning...' : 'Run Scan'}</span>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-3 border-t border-zinc-800/80 text-xs">
              <div>
                <div className="flex justify-between mb-1"><span className="text-zinc-400">Gait + body similarity</span><span className="font-mono text-white">{Math.round(autoSim * 100)}%</span></div>
                <input type="range" min={0.40} max={0.95} step={0.05} value={autoSim} onChange={(e) => setAutoSim(Number(e.target.value))} onMouseUp={(e) => logThreshold(Number((e.target as HTMLInputElement).value), 'auto_cluster')} className="w-full accent-blue-500" />
              </div>
              <div>
                <div className="flex justify-between mb-1"><span className="text-zinc-400">Clothing color difference</span><span className="font-mono text-white">{Math.round(autoColor * 100)}%</span></div>
                <input type="range" min={0.15} max={0.80} step={0.05} value={autoColor} onChange={(e) => setAutoColor(Number(e.target.value))} className="w-full accent-blue-500" />
              </div>
            </div>
          </div>

          {autoResult && (
            <div className="space-y-3">
              {(autoResult.cloth_change_flags || []).map((m: any) => (
                <div key={m.id} className="vt-card p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-medium text-amber-400">{m.confidence_label}</span>
                    <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300 capitalize">{m.review_status.replace(/_/g, ' ')}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-4 p-3 rounded-lg bg-zinc-950/70 border border-zinc-800/80">
                    {[m.track_a, m.track_b].map((trk: any, i: number) => (
                      <div key={i} className={`flex items-center gap-3 ${i === 1 ? 'border-l border-zinc-800 pl-4' : ''}`}>
                        <div className="w-16 h-24 rounded bg-zinc-900 overflow-hidden flex-shrink-0 flex items-center justify-center">
                          {trk.crop_url ? <img src={resolveImageUrl(trk.crop_url)} alt="" className="w-full h-full object-cover" /> : <Users className="w-5 h-5 text-zinc-700" />}
                        </div>
                        <div className="text-xs space-y-0.5">
                          <p className="font-semibold text-white">Track #{trk.tracker_id}</p>
                          <p className="text-[11px] font-mono text-zinc-400">{fmt(trk.first_timestamp)} – {fmt(trk.last_timestamp)}</p>
                          <p className="text-[11px] text-zinc-300">{trk.upper_color} / {trk.lower_color}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <span className="text-[11px] font-mono text-zinc-500">
                      Gait {Math.round(m.gait_similarity * 100)}% · Body {Math.round(m.body_shape_similarity * 100)}% · Color diff {Math.round(m.clothing_color_distance * 100)}% · Gap {m.time_gap_seconds}s
                    </span>
                    <div className="flex gap-2">
                      <button onClick={() => reviewPair(m.id, 'confirmed_same_person')} className="px-2.5 py-1 rounded-md bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/25 text-[11px] font-medium">Same person</button>
                      <button onClick={() => reviewPair(m.id, 'rejected_different_person')} className="px-2.5 py-1 rounded-md bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/25 text-[11px] font-medium">Different</button>
                    </div>
                  </div>
                </div>
              ))}
              {!(autoResult.cloth_change_flags?.length) && (
                <div className="vt-card py-10 text-center text-xs text-zinc-500">No cloth-change alerts at the current thresholds.</div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Text Search */}
      {mode === 'text' && (
        <div className="space-y-5">
          <form onSubmit={runText} className="vt-card p-5 space-y-4">
            <div className="flex gap-2">
              <input type="text" value={queryText} onChange={(e) => setQueryText(e.target.value)} placeholder="Describe clothing or appearance..." className="vt-input flex-1 px-3.5 py-2 text-xs" />
              <button type="submit" disabled={searching} className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium">
                {searching ? 'Searching...' : 'Search'}
              </button>
            </div>
            <div className="max-w-xs">
              <div className="flex justify-between text-xs mb-1"><span className="text-zinc-400">Threshold</span><span className="font-mono text-white">{Math.round(textThreshold * 100)}%</span></div>
              <input type="range" min={0.10} max={0.50} step={0.05} value={textThreshold} onChange={(e) => setTextThreshold(Number(e.target.value))} onMouseUp={(e) => logThreshold(Number((e.target as HTMLInputElement).value), 'text_search')} className="w-full accent-blue-500" />
            </div>
          </form>

          {textResult && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {textResult.candidates.map((c) => (
                <div key={c.id} className="vt-card p-4 space-y-2">
                  <div className="flex justify-between text-xs">
                    <span className="font-semibold text-white">Track #{c.tracker_id}</span>
                    <span className="font-mono text-blue-400">{Math.round((c.text_score || 0) * 100)}%</span>
                  </div>
                  <p className="text-[11px] text-zinc-400 line-clamp-2">{c.confidence_label || c.explanation}</p>
                  <div className="flex justify-between pt-2 border-t border-zinc-800">
                    <Link to={`/evidence?t=${c.first_timestamp}&v=${c.video_id}`} className="text-[11px] text-zinc-400 hover:text-white">View clip</Link>
                    <div className="flex gap-1.5">
                      <button onClick={() => reviewCandidate(c.id, 'confirmed_match')} className="p-1 rounded bg-emerald-500/10 text-emerald-400"><Check className="w-3 h-3" /></button>
                      <button onClick={() => reviewCandidate(c.id, 'rejected')} className="p-1 rounded bg-rose-500/10 text-rose-400"><X className="w-3 h-3" /></button>
                    </div>
                  </div>
                  <ExplainabilityPanel data={c.explainability} />
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
