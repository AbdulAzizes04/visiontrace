import React, { useState, useEffect } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import {
  Activity, Clock, Users, Camera, Filter, ArrowRight,
  ShieldAlert, RefreshCw, AlertCircle, Eye, Tag
} from 'lucide-react';
import { api } from '../services/api';
import { ActivityEvent } from '../types';

export const ActivityTimelinePage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const navigate = useNavigate();

  const [events, setEvents] = useState<ActivityEvent[]>([]);
  const [filterType, setFilterType] = useState<string>('all');
  const [filterTrack, setFilterTrack] = useState<string>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchEvents = async () => {
    if (!activeCaseId) return;
    setLoading(true);
    setError(null);
    try {
      const data = await api.getActivityEvents(activeCaseId);
      setEvents(data);
    } catch (err: any) {
      setError(err.message || 'Failed to load activity events');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchEvents();
  }, [activeCaseId]);

  const formatTime = (seconds: number) => {
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
  };

  const eventTypeColors: Record<string, string> = {
    first_appearance: 'bg-emerald-950 text-emerald-400 border-emerald-800',
    last_appearance: 'bg-rose-950 text-rose-400 border-rose-800',
    walking: 'bg-blue-950 text-blue-400 border-blue-800',
    running: 'bg-amber-950 text-amber-400 border-amber-800',
    standing: 'bg-slate-800 text-slate-300 border-slate-700',
    proximity: 'bg-purple-950 text-purple-400 border-purple-800',
    interaction: 'bg-cyan-950 text-cyan-400 border-cyan-800',
    suspect_supporter_interaction: 'bg-amber-950 text-amber-300 border-amber-700',
  };

  const filteredEvents = events.filter(ev => {
    if (filterType !== 'all' && ev.event_type !== filterType) return false;
    if (filterTrack !== 'all' && ev.details?.tracker_id?.toString() !== filterTrack) return false;
    return true;
  });

  // Unique track IDs from events
  const trackIds = Array.from(new Set(events.map(e => e.details?.tracker_id).filter(Boolean)));

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white tracking-wide flex items-center gap-2">
            <span>Chronological Activity Timeline</span>
            <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-purple-950/80 border border-purple-800 text-purple-400">
              Forensic Event Log
            </span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Timestamped appearances, movement classifications, spatial trajectories, and proximity encounters.
          </p>
        </div>
        <button
          onClick={fetchEvents}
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

      {/* Filter Bar */}
      <div className="p-4 rounded-xl bg-[#11182B] border border-[#263550] flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2">
          <Filter className="w-4 h-4 text-slate-400" />
          <span className="text-xs font-semibold text-slate-300">Filter Event Type:</span>
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="bg-[#151F33] text-xs text-slate-200 border border-[#263550] rounded-lg px-2.5 py-1.5 focus:outline-none"
          >
            <option value="all">All Events ({events.length})</option>
            <option value="first_appearance">First Appearance</option>
            <option value="walking">Walking</option>
            <option value="running">Running</option>
            <option value="standing">Standing</option>
            <option value="proximity">Proximity & Interaction</option>
            <option value="last_appearance">Last Appearance</option>
          </select>
        </div>

        {trackIds.length > 0 && (
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-300">Filter Track ID:</span>
            <select
              value={filterTrack}
              onChange={(e) => setFilterTrack(e.target.value)}
              className="bg-[#151F33] text-xs text-slate-200 border border-[#263550] rounded-lg px-2.5 py-1.5 focus:outline-none"
            >
              <option value="all">All Tracks</option>
              {trackIds.map(tid => (
                <option key={tid} value={tid.toString()}>Track #{tid}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      {/* Events List */}
      <div className="space-y-3">
        {loading ? (
          <div className="py-12 text-center text-xs text-slate-400">Loading activity timeline...</div>
        ) : filteredEvents.length === 0 ? (
          <div className="p-10 rounded-xl bg-[#11182B] border border-[#263550] text-center text-xs text-slate-500">
            No events match the selected criteria.
          </div>
        ) : (
          filteredEvents.map((ev) => {
            const badgeClass = eventTypeColors[ev.event_type] || 'bg-slate-800 text-slate-300 border-slate-700';
            const desc = ev.details?.description || ev.event_type.replace('_', ' ');
            return (
              <div
                key={ev.id}
                className="p-4 rounded-xl bg-[#11182B] border border-[#263550] hover:border-[#2A3B5C] transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="flex items-start gap-3.5">
                  <div className="flex flex-col items-center">
                    <span className="text-xs font-mono font-bold text-cyan-400 bg-cyan-950/60 border border-cyan-800 px-2 py-0.5 rounded">
                      {formatTime(ev.timestamp_seconds)}
                    </span>
                    {ev.duration_seconds > 0 && (
                      <span className="text-[10px] text-slate-500 mt-1 font-mono">
                        {ev.duration_seconds.toFixed(1)}s
                      </span>
                    )}
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${badgeClass}`}>
                        {ev.event_type.replace('_', ' ')}
                      </span>
                      {ev.details?.tracker_id && (
                        <span className="text-xs font-bold text-white">
                          Track #{ev.details.tracker_id}
                        </span>
                      )}
                      <span className="text-[10px] text-slate-400">
                        Method: <b className="text-slate-300 font-normal">{ev.method.replace('_', ' ')}</b>
                      </span>
                    </div>

                    <p className="text-xs text-slate-200">
                      {desc}
                    </p>

                    <div className="text-[10px] text-slate-500 flex items-center gap-3 font-mono">
                      <span>Camera: {ev.camera_name || 'CAM-01 [NORTH_GATE]'}</span>
                      <span>Confidence: {Math.round(ev.confidence * 100)}%</span>
                    </div>
                  </div>
                </div>

                <button
                  onClick={() => navigate(`/evidence?t=${ev.timestamp_seconds}`)}
                  className="px-3 py-1.5 bg-[#151F33] hover:bg-[#1E2942] border border-[#263550] text-cyan-300 hover:text-cyan-200 rounded-lg text-xs font-medium transition-colors flex items-center gap-1.5 self-start sm:self-center flex-shrink-0"
                >
                  <Eye className="w-3.5 h-3.5" />
                  <span>Seek Evidence</span>
                  <ArrowRight className="w-3 h-3" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
