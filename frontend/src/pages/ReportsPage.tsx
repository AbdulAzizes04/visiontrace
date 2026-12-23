import React, { useState, useEffect, useMemo } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import { FileText, Download, RefreshCw, Plus, Trash2, AlertCircle, UserCheck, ArrowRight, Clock, Users } from 'lucide-react';
import { api } from '../services/api';
import { GeneratedReport } from '../types';
import { resolveImageUrl } from '../utils/imageUrl';
import { ExplainabilityPanel } from '../components/ExplainabilityPanel';

export const ReportsPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const navigate = useNavigate();

  const [reports, setReports] = useState<GeneratedReport[]>([]);
  const [analytics, setAnalytics] = useState<any | null>(null);
  const [cacheBust, setCacheBust] = useState(0);
  const [reportTitle, setReportTitle] = useState('');
  const [notes, setNotes] = useState('');
  const [zoneName, setZoneName] = useState('');
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tableFilter, setTableFilter] = useState<'suspects' | 'all'>('suspects');

  const fetchAll = async () => {
    if (!activeCaseId) return;
    setLoading(true);
    setError(null);
    try {
      const [repList, ov] = await Promise.all([
        api.listReports(activeCaseId),
        api.getAnalyticsOverview(activeCaseId).catch(() => null),
      ]);
      setReports(repList);
      setAnalytics(ov);
      setCacheBust(c => c + 1);
    } catch (err: any) {
      setError(err.message || 'Failed to load reports');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAll();
  }, [activeCaseId]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCaseId) return;
    setGenerating(true);
    setError(null);
    try {
      const rep = await api.generateReport(activeCaseId, {
        title: reportTitle.trim() || undefined,
        include_timeline: true,
        include_gait_summary: true,
        include_evidence_crops: true,
        investigator_notes: notes.trim() || undefined,
      });
      setReports(prev => [rep, ...prev]);
      setReportTitle('');
      setNotes('');
    } catch (err: any) {
      setError(err.message || 'Failed to export PDF');
    } finally {
      setGenerating(false);
    }
  };

  const addZone = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCaseId || !zoneName.trim()) return;
    try {
      await api.createZone({ investigation_id: activeCaseId, name: zoneName.trim(), x1_pct: 0.28, y1_pct: 0.45, x2_pct: 0.72, y2_pct: 0.95 });
      setZoneName('');
      await fetchAll();
    } catch (err: any) {
      setError(err.message || 'Failed to add zone');
    }
  };

  const fmt = (s: number) => `${Math.floor(s / 60).toString().padStart(2, '0')}:${Math.floor(s % 60).toString().padStart(2, '0')}`;

  // Identify matched suspect candidates (confirmed first, else top ranked leads)
  const suspectCandidates = useMemo(() => {
    const raw: any[] = analytics?.suspect_candidates || [];
    const confirmed = raw.filter(c => c.review_status === 'confirmed_match');
    const nonRejected = raw.filter(c => c.review_status !== 'rejected' && c.review_status !== 'dismissed');
    return confirmed.length ? confirmed : nonRejected.slice(0, 4);
  }, [analytics]);

  const suspectTrackerIds = useMemo(() => {
    const set = new Set<number>();
    suspectCandidates.forEach(c => {
      if (c.tracker_id != null) set.add(Number(c.tracker_id));
    });
    return set;
  }, [suspectCandidates]);

  const hasSuspects = suspectTrackerIds.size > 0;
  const visibleEntryExit = (analytics?.entry_exit || []).filter((r: any) =>
    tableFilter === 'all' || !hasSuspects ? true : suspectTrackerIds.has(Number(r.tracker_id))
  );
  const visibleTimeline = (analytics?.timeline || []).filter((ev: any) =>
    tableFilter === 'all' || !hasSuspects ? true : suspectTrackerIds.has(Number(ev.tracker_id))
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Reports</h1>
          <p className="text-xs text-zinc-400 mt-1">Matched suspect activity, movement paths, heatmaps, dwell times, and PDF export.</p>
        </div>
        <div className="flex items-center gap-2">
          {hasSuspects && (
            <div className="inline-flex rounded-lg bg-zinc-900 border border-zinc-800 p-0.5 text-[11px]">
              <button
                onClick={() => setTableFilter('suspects')}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  tableFilter === 'suspects' ? 'bg-blue-600 text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                Suspect only
              </button>
              <button
                onClick={() => setTableFilter('all')}
                className={`px-2.5 py-1 rounded-md font-medium transition-colors ${
                  tableFilter === 'all' ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-zinc-200'
                }`}
              >
                All tracks
              </button>
            </div>
          )}
          <button onClick={fetchAll} className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-400 hover:text-white">
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {analytics && (
        <>
          {/* Case metadata row */}
          <div className="vt-card p-4 grid grid-cols-2 md:grid-cols-4 gap-4 text-xs">
            <div><span className="text-zinc-500 block mb-0.5">Type</span><span className="text-zinc-100 font-medium">{analytics.investigation?.incident_type}</span></div>
            <div><span className="text-zinc-500 block mb-0.5">Location</span><span className="text-zinc-100 font-medium">{analytics.investigation?.incident_location}</span></div>
            <div><span className="text-zinc-500 block mb-0.5">Date</span><span className="text-zinc-100 font-mono">{analytics.investigation?.incident_date}</span></div>
            <div><span className="text-zinc-500 block mb-0.5">Retention</span><span className="text-emerald-400 font-medium">{analytics.investigation?.retention_days} days</span></div>
          </div>

          {/* Matched Suspects (from Photo or Text Description) */}
          <div className="vt-card p-5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-blue-400" />
                <h3 className="text-xs font-medium text-white">
                  Matched Suspect(s) ({suspectCandidates.length})
                </h3>
              </div>
              {analytics.latest_search && (
                <span className="text-[11px] text-zinc-400 truncate max-w-md">
                  {analytics.latest_search.search_type === 'text'
                    ? `Text query: "${analytics.latest_search.query_text}"`
                    : `Photo search: ${analytics.latest_search.query_text || 'Reference image'}`}
                </span>
              )}
            </div>

            {suspectCandidates.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {suspectCandidates.map((c: any) => (
                  <div
                    key={c.id}
                    className="p-3 rounded-lg bg-zinc-900/70 border border-zinc-800 space-y-2"
                  >
                    <div className="flex items-center gap-3">
                      <div className="w-14 h-16 rounded-md bg-zinc-950 overflow-hidden border border-zinc-800 flex-shrink-0">
                        {c.crop_url ? (
                          <img src={resolveImageUrl(c.crop_url)} alt={`Track #${c.tracker_id}`} className="w-full h-full object-cover" />
                        ) : null}
                      </div>
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-medium text-white">Track #{c.tracker_id}</span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/25 capitalize">
                            {c.review_status === 'confirmed_match' ? 'Confirmed' : c.search_type === 'text' ? 'Text Lead' : 'Photo Lead'}
                          </span>
                        </div>
                        <p className="text-[11px] text-zinc-300 truncate">{c.confidence_label}</p>
                        <p className="text-[11px] font-mono text-zinc-500">
                          In <span className="text-emerald-400">{fmt(c.first_timestamp)}</span> → Out <span className="text-zinc-300">{fmt(c.last_timestamp)}</span>
                        </p>
                      </div>
                      <button
                        onClick={() => navigate(`/evidence?t=${c.first_timestamp}`)}
                        className="px-2.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-[11px] text-blue-400 flex items-center gap-1 flex-shrink-0"
                      >
                        <span>View</span>
                        <ArrowRight className="w-3 h-3" />
                      </button>
                    </div>
                    <ExplainabilityPanel data={c.explainability} />
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-4 rounded-lg bg-zinc-950/60 border border-dashed border-zinc-800 flex flex-wrap items-center justify-between gap-3">
                <p className="text-xs text-zinc-400">No suspect matches recorded for this case yet. Search by photo or text description to isolate the suspect.</p>
                <button
                  onClick={() => navigate('/search')}
                  className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-xs font-medium text-white"
                >
                  Open Suspect Search
                </button>
              </div>
            )}
          </div>

          {/* Unique Persons (Non-destructive cross-track grouping) */}
          {analytics.person_grouping?.person_groups?.length > 0 && (
            <div className="vt-card p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Users className="w-4 h-4 text-zinc-400" />
                  <h3 className="text-xs font-medium text-white">
                    Unique Persons ({analytics.person_grouping.total_unique_persons} estimated from {analytics.person_grouping.total_raw_tracks} raw tracks)
                  </h3>
                </div>
                <button
                  onClick={() => navigate('/gait')}
                  className="text-[11px] text-blue-400 hover:text-blue-300 font-medium flex items-center gap-1"
                >
                  <span>Gait Analysis</span>
                  <ArrowRight className="w-3 h-3" />
                </button>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                {analytics.person_grouping.person_groups.map((g: any) => (
                  <div
                    key={g.person_label}
                    className={`p-3 rounded-lg border space-y-2 ${
                      g.has_multiple_ids ? 'bg-blue-500/5 border-blue-500/30' : 'bg-zinc-900/60 border-zinc-800'
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <div className="w-10 h-12 rounded bg-zinc-950 overflow-hidden border border-zinc-800 flex-shrink-0">
                        {g.primary_crop_url && (
                          <img src={resolveImageUrl(g.primary_crop_url)} alt={g.person_label} className="w-full h-full object-cover" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2">
                          <span className="text-xs font-semibold text-white">{g.person_label}</span>
                          {g.has_multiple_ids && (
                            <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/25">
                              {g.appearance_count}× re-entry ({g.avg_similarity_pct}%)
                            </span>
                          )}
                        </div>
                        <p className="text-[10px] font-mono text-zinc-400">
                          {g.total_duration_seconds.toFixed(1)}s total · {g.tracker_ids.map((id: number) => `T#${id}`).join(', ')}
                        </p>
                      </div>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {g.appearances.map((ap: any) => (
                        <button
                          key={ap.track_id}
                          onClick={() => navigate(`/evidence?t=${ap.first_timestamp}&v=${ap.video_id}`)}
                          className="px-2 py-0.5 rounded bg-zinc-950 hover:bg-zinc-800 border border-zinc-800 text-[10px] font-mono text-blue-400"
                        >
                          T#{ap.tracker_id} ({fmt(ap.first_timestamp)}–{fmt(ap.last_timestamp)})
                          {ap.stride_cadence != null ? ` · ${ap.stride_cadence} spm` : ''}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Movement Paths + Heatmap */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div className="vt-card p-4 space-y-2">
              <h3 className="text-xs font-medium text-zinc-200">Movement Paths</h3>
              {analytics.paths_url ? (
                <img src={`${resolveImageUrl(analytics.paths_url)}?v=${cacheBust}`} alt="Paths" className="w-full rounded-lg border border-zinc-800" />
              ) : <p className="py-10 text-center text-xs text-zinc-500">No path map yet.</p>}
            </div>
            <div className="vt-card p-4 space-y-2">
              <h3 className="text-xs font-medium text-zinc-200">Occupancy Heatmap</h3>
              {analytics.heatmap_url ? (
                <img src={`${resolveImageUrl(analytics.heatmap_url)}?v=${cacheBust}`} alt="Heatmap" className="w-full rounded-lg border border-zinc-800" />
              ) : <p className="py-10 text-center text-xs text-zinc-500">No heatmap yet.</p>}
            </div>
          </div>

          {/* Zones + Entry/Exit (Suspect filtered!) + Interactions */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="vt-card p-4 space-y-3">
              <h3 className="text-xs font-medium text-zinc-200">Zones & Dwell Time</h3>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {analytics.zones?.map((z: any) => (
                  <div key={z.id} className="px-3 py-2 rounded-lg bg-zinc-900/70 border border-zinc-800/80 flex items-center justify-between text-xs">
                    <div>
                      <p className="text-zinc-100 font-medium">{z.name}</p>
                      <p className="text-[11px] font-mono text-zinc-500">
                        {z.longest_stay ? `Longest: T#${z.longest_stay.tracker_id} (${z.longest_stay.dwell_seconds}s)` : 'No dwell'}
                      </p>
                    </div>
                    <button onClick={async () => { await api.deleteZone(z.id); await fetchAll(); }} className="text-zinc-500 hover:text-rose-400">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
              <form onSubmit={addZone} className="flex gap-2 pt-2 border-t border-zinc-800/80">
                <input type="text" placeholder="Add zone (e.g. Bench)" value={zoneName} onChange={(e) => setZoneName(e.target.value)} className="vt-input flex-1 px-2.5 py-1.5 text-xs" />
                <button type="submit" className="px-2.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200">
                  <Plus className="w-3.5 h-3.5" />
                </button>
              </form>
            </div>

            <div className="vt-card p-4 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-medium text-zinc-200">
                  Entry & Exit Times {hasSuspects && tableFilter === 'suspects' ? '(Suspect only)' : ''}
                </h3>
                <span className="text-[10px] font-mono text-zinc-500">{visibleEntryExit.length}</span>
              </div>
              <div className="max-h-60 overflow-y-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="text-zinc-500 border-b border-zinc-800/80">
                    <tr><th className="pb-1.5 font-sans font-medium">Track</th><th className="pb-1.5">In</th><th className="pb-1.5">Out</th><th className="pb-1.5">Gait</th></tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/50">
                    {visibleEntryExit.slice(0, 18).map((r: any) => (
                      <tr
                        key={r.track_id}
                        onClick={() => navigate(`/evidence?t=${r.first_entry}`)}
                        className="cursor-pointer hover:bg-zinc-900/60"
                      >
                        <td className="py-1.5 font-sans text-zinc-200">Track #{r.tracker_id}</td>
                        <td className="text-emerald-400 tabular-nums">{fmt(r.first_entry)}</td>
                        <td className="text-zinc-400 tabular-nums">{fmt(r.last_exit)}</td>
                        <td className="text-blue-400 tabular-nums">{r.stride_cadence != null ? `${r.stride_cadence} spm` : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="vt-card p-4 space-y-2">
              <h3 className="text-xs font-medium text-zinc-200">Interactions ({analytics.interactions?.length || 0})</h3>
              <div className="space-y-1.5 max-h-60 overflow-y-auto">
                {analytics.interactions?.length ? analytics.interactions.map((ix: any, i: number) => (
                  <button
                    key={i}
                    onClick={() => navigate(`/evidence?t=${ix.first_timestamp}`)}
                    className="w-full text-left px-3 py-2 rounded-lg bg-zinc-900/70 hover:bg-zinc-800/70 border border-zinc-800/80 text-xs transition-colors"
                  >
                    <div className="flex justify-between font-mono">
                      <span className="text-zinc-100">T#{ix.tracker_a} ↔ T#{ix.tracker_b}</span>
                      <span className="text-blue-400">{fmt(ix.first_timestamp)}</span>
                    </div>
                    <p className="text-[11px] text-zinc-500">{ix.event_count} frames · min {ix.min_distance_px}px</p>
                  </button>
                )) : <p className="text-xs text-zinc-500 text-center py-8">No interactions recorded.</p>}
              </div>
            </div>
          </div>

          {/* Activity Timeline (Suspect filtered by default!) */}
          <div className="vt-card p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-medium text-zinc-200 flex items-center gap-2">
                <Clock className="w-3.5 h-3.5 text-zinc-400" />
                <span>Suspect Activity Timeline {hasSuspects && tableFilter === 'suspects' ? '(Suspect only)' : '(All tracks)'}</span>
              </h3>
              <span className="text-[11px] font-mono text-zinc-500">{visibleTimeline.length} events</span>
            </div>
            {visibleTimeline.length > 0 ? (
              <div className="flex gap-2.5 overflow-x-auto pb-1">
                {visibleTimeline.map((ev: any) => (
                  <button
                    key={ev.id}
                    onClick={() => navigate(`/evidence?t=${ev.timestamp_seconds}`)}
                    className="flex-shrink-0 w-44 p-2.5 rounded-lg bg-zinc-900/70 hover:bg-zinc-800 border border-zinc-800 text-left space-y-1 transition-colors"
                  >
                    <div className="flex items-center justify-between font-mono text-[11px]">
                      <span className="text-blue-400">{fmt(ev.timestamp_seconds)}</span>
                      <span className="text-zinc-500">T#{ev.tracker_id ?? '?'}</span>
                    </div>
                    <p className="text-[11px] font-medium text-zinc-200 capitalize truncate">
                      {(ev.event_type || '').replace(/_/g, ' ')}
                    </p>
                  </button>
                ))}
              </div>
            ) : (
              <p className="text-xs text-zinc-500 py-4 text-center">No activity events match the current filter.</p>
            )}
          </div>
        </>
      )}

      {/* Export PDF */}
      <form onSubmit={handleGenerate} className="vt-card p-5 flex flex-col sm:flex-row gap-3 items-stretch sm:items-center">
        <input type="text" value={reportTitle} onChange={(e) => setReportTitle(e.target.value)} placeholder="PDF report title (optional)" className="vt-input flex-1 px-3 py-2 text-xs" />
        <input type="text" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Reviewer notes (optional)" className="vt-input flex-1 px-3 py-2 text-xs" />
        <button type="submit" disabled={generating} className="px-4 py-2 bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 text-white rounded-lg text-xs font-medium flex items-center justify-center gap-1.5 flex-shrink-0">
          <FileText className="w-3.5 h-3.5" />
          <span>{generating ? 'Exporting...' : 'Export PDF'}</span>
        </button>
      </form>

      {/* Archive */}
      {reports.length > 0 && (
        <div className="vt-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-zinc-800/80 text-xs font-medium text-zinc-200">
            Saved Reports ({reports.length})
          </div>
          <div className="divide-y divide-zinc-800/60">
            {reports.map((rep) => (
              <div key={rep.id} className="px-5 py-3 flex items-center justify-between gap-3 hover:bg-zinc-900/50 transition-colors">
                <div>
                  <p className="text-xs font-medium text-zinc-100">{rep.title}</p>
                  <p className="text-[11px] font-mono text-zinc-500">{new Date(rep.created_at).toLocaleString()}</p>
                </div>
                <a href={rep.download_url} target="_blank" rel="noreferrer" download className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-100 flex items-center gap-1.5">
                  <Download className="w-3.5 h-3.5" /> Download
                </a>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
