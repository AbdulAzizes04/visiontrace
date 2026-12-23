import React, { useState, useEffect } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import {
  Users, Clock, Video, Camera, ArrowRight, Activity, Eye,
  AlertCircle, RefreshCw, CheckCircle2, Shield
} from 'lucide-react';
import { api } from '../services/api';
import { PersonTrack } from '../types';
import { resolveImageUrl } from '../utils/imageUrl';

export const PersonTracksPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const navigate = useNavigate();

  const [tracks, setTracks] = useState<PersonTrack[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<any | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchTracks = async () => {
    if (!activeCaseId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.listTracks(activeCaseId);
      setTracks(data);
      if (data.length > 0) {
        // Load first track detail
        const detail = await api.getTrackDetail(data[0].id);
        setSelectedTrack(detail);
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load person tracks');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTracks();
  }, [activeCaseId]);

  const selectTrack = async (trk: PersonTrack) => {
    try {
      const detail = await api.getTrackDetail(trk.id);
      setSelectedTrack(detail);
    } catch (err: any) {
      alert(err.message || 'Failed to load track details');
    }
  };

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white tracking-wide">Person Track Intelligence</h1>
          <p className="text-xs text-slate-400 mt-1">
            ByteTrack persistent tracklets, multi-scale visual crops, spatial trajectories, and observation intervals.
          </p>
        </div>
        <button
          onClick={fetchTracks}
          className="p-2 bg-[#151F33] hover:bg-[#1E2942] border border-[#2A3B5C] rounded-lg text-slate-300 transition-colors self-start"
        >
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin text-indigo-400' : ''}`} />
        </button>
      </div>

      {error && (
        <div className="p-3.5 rounded-lg bg-rose-950/40 border border-rose-800/60 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-400" />
          <span>{error}</span>
        </div>
      )}

      {/* Main Grid: Track List on Left, Selected Detail on Right */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Track List (1 col) */}
        <div className="p-4 rounded-xl bg-[#11182B] border border-[#263550] flex flex-col max-h-[700px]">
          <h3 className="text-xs font-bold text-white uppercase tracking-wider mb-3 flex items-center gap-2">
            <Users className="w-4 h-4 text-indigo-400" />
            <span>Extracted Tracks ({tracks.length})</span>
          </h3>

          <div className="space-y-2 overflow-y-auto flex-1 pr-1">
            {tracks.map((trk) => {
              const isSelected = selectedTrack?.id === trk.id;
              return (
                <div
                  key={trk.id}
                  onClick={() => selectTrack(trk)}
                  className={`p-3 rounded-lg border transition-all cursor-pointer flex items-center gap-3 ${
                    isSelected
                      ? 'bg-indigo-950/40 border-indigo-500 shadow-[0_0_12px_rgba(99,102,241,0.25)]'
                      : 'bg-[#151F33] border-[#263550] hover:border-[#2A3B5C]'
                  }`}
                >
                  <div className="w-12 h-16 bg-black rounded border border-[#263550] overflow-hidden flex-shrink-0 flex items-center justify-center">
                    {trk.best_crop_url ? (
                      <img src={resolveImageUrl(trk.best_crop_url)} alt="" className="w-full h-full object-cover" />
                    ) : (
                      <Users className="w-4 h-4 text-slate-600" />
                    )}
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-white">Track #{trk.tracker_id}</span>
                      <span className={`text-[9px] px-1.5 py-0.2 rounded font-semibold uppercase ${
                        trk.data_quality === 'high'
                          ? 'bg-emerald-950 text-emerald-400 border border-emerald-800'
                          : 'bg-slate-800 text-slate-400 border border-slate-700'
                      }`}>
                        {trk.data_quality}
                      </span>
                    </div>

                    <div className="text-[10px] text-slate-400 mt-1 font-mono">
                      {formatTime(trk.first_timestamp)} &rarr; {formatTime(trk.last_timestamp)}
                    </div>
                    <span className="text-[10px] text-indigo-400 block mt-0.5">
                      {trk.observation_count} frames observed
                    </span>
                  </div>
                </div>
              );
            })}

            {tracks.length === 0 && !loading && (
              <p className="text-xs text-slate-500 text-center py-8">No person tracks recorded.</p>
            )}
          </div>
        </div>

        {/* Selected Track Inspection Detail (2 cols) */}
        <div className="lg:col-span-2 space-y-5">
          {selectedTrack ? (
            <>
              {/* Profile Card */}
              <div className="p-5 rounded-xl bg-[#11182B] border border-[#263550] space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#1E2942] pb-3">
                  <div>
                    <h2 className="text-base font-bold text-white flex items-center gap-2">
                      <span>Person Track #{selectedTrack.tracker_id}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded bg-indigo-950 border border-indigo-800 text-indigo-300 font-mono">
                        ID: {selectedTrack.id.substring(0, 8)}...
                      </span>
                    </h2>
                    <span className="text-xs text-slate-400 mt-0.5 block">
                      Camera: {selectedTrack.camera_name || 'CAM-01 [NORTH_GATE]'}
                    </span>
                  </div>

                  <button
                    onClick={() => navigate(`/evidence?t=${selectedTrack.first_timestamp}`)}
                    className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors self-start shadow-sm"
                  >
                    <Eye className="w-3.5 h-3.5" />
                    <span>Seek Video to Appearance</span>
                  </button>
                </div>

                {/* Metrics Breakdown */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="p-3 rounded-lg bg-[#151F33] border border-[#263550]">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">Observation Span</span>
                    <span className="text-xs font-bold text-white font-mono mt-0.5 block">
                      {formatTime(selectedTrack.first_timestamp)} - {formatTime(selectedTrack.last_timestamp)}
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-[#151F33] border border-[#263550]">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">Frame Detections</span>
                    <span className="text-xs font-bold text-cyan-400 mt-0.5 block">
                      {selectedTrack.observation_count} frames
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-[#151F33] border border-[#263550]">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">Gait Analysis</span>
                    <span className="text-xs font-bold text-purple-400 mt-0.5 block capitalize">
                      {selectedTrack.gait_status?.replace('_', ' ') || 'Valid sequence'}
                    </span>
                  </div>

                  <div className="p-3 rounded-lg bg-[#151F33] border border-[#263550]">
                    <span className="text-[10px] text-slate-400 uppercase font-semibold block">Data Quality</span>
                    <span className="text-xs font-bold text-emerald-400 mt-0.5 block capitalize">
                      {selectedTrack.data_quality}
                    </span>
                  </div>
                </div>
              </div>

              {/* Multi-Scale Crop Gallery */}
              <div className="p-5 rounded-xl bg-[#11182B] border border-[#263550] space-y-3">
                <h3 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Camera className="w-4 h-4 text-cyan-400" />
                  <span>Representative Visual Crops & Keyframes</span>
                </h3>

                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                  {selectedTrack.crops && selectedTrack.crops.length > 0 ? (
                    selectedTrack.crops.map((c: any, i: number) => (
                      <div key={c.id || i} className="p-2 rounded-lg bg-[#151F33] border border-[#263550] text-center space-y-1.5">
                        <div className="aspect-[3/4] rounded overflow-hidden bg-black flex items-center justify-center">
                          <img src={resolveImageUrl(c.url)} alt="" className="w-full h-full object-contain" />
                        </div>
                        <span className="text-[10px] text-slate-400 block font-mono">
                          Crop #{i + 1} (Quality: {Math.round(c.quality_score * 100)}%)
                        </span>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-slate-500 col-span-4 py-4 text-center">No crop gallery available.</p>
                  )}
                </div>
              </div>

              {/* Spatial Trajectory Observations Table */}
              <div className="p-5 rounded-xl bg-[#11182B] border border-[#263550] space-y-3">
                <h3 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-2">
                  <Activity className="w-4 h-4 text-indigo-400" />
                  <span>Recorded Trajectory Detections ({selectedTrack.observations?.length || 0})</span>
                </h3>

                <div className="overflow-x-auto max-h-56 overflow-y-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-[#263550] text-slate-400 sticky top-0 bg-[#11182B]">
                      <tr>
                        <th className="pb-2 font-medium">Timestamp</th>
                        <th className="pb-2 font-medium">Frame #</th>
                        <th className="pb-2 font-medium">Bounding Box [x1, y1, x2, y2]</th>
                        <th className="pb-2 font-medium">Confidence</th>
                        <th className="pb-2 font-medium text-right">Seek</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1E2942]">
                      {selectedTrack.observations?.map((obs: any) => (
                        <tr key={obs.id} className="hover:bg-[#151F33]/60 transition-colors">
                          <td className="py-1.5 text-cyan-400">{formatTime(obs.timestamp_seconds)}</td>
                          <td className="py-1.5 text-slate-300">{obs.frame_number}</td>
                          <td className="py-1.5 text-slate-400">
                            [{obs.bbox.map((n: number) => Math.round(n)).join(', ')}]
                          </td>
                          <td className="py-1.5 text-emerald-400">{Math.round(obs.confidence * 100)}%</td>
                          <td className="py-1.5 text-right">
                            <button
                              onClick={() => navigate(`/evidence?t=${obs.timestamp_seconds}`)}
                              className="text-indigo-400 hover:text-indigo-300 font-sans text-[11px]"
                            >
                              View &rarr;
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="p-10 rounded-xl bg-[#11182B] border border-[#263550] text-center text-xs text-slate-500">
              Select a track from the left panel to inspect detailed observations.
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
