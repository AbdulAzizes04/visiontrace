import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { FolderOpen, Video, Users, FileText, Plus, RefreshCw, AlertCircle, ArrowUpRight } from 'lucide-react';
import { api } from '../services/api';
import { DashboardStats } from '../types';

export const DashboardPage: React.FC = () => {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchStats = async () => {
    setLoading(true);
    setError(null);
    try {
      setStats(await api.getDashboardStats());
    } catch (err: any) {
      setError(err.message || 'Failed to load dashboard');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchStats();
  }, []);

  const kpis = [
    { label: 'Cases', value: stats?.total_investigations ?? 0, icon: FolderOpen },
    { label: 'Processed Videos', value: stats?.processed_videos ?? 0, icon: Video },
    { label: 'Person Tracks', value: stats?.person_tracks_detected ?? 0, icon: Users },
    { label: 'Reports', value: stats?.completed_reports ?? 0, icon: FileText },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Dashboard</h1>
          <p className="text-xs text-zinc-400 mt-1">Recent cases and processing totals.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={fetchStats}
            title="Refresh"
            className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-400 hover:text-white transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <Link
            to="/investigations/new"
            className="px-3.5 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium transition-colors flex items-center gap-1.5"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Case</span>
          </Link>
        </div>
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-rose-500/10 border border-rose-500/25 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 flex-shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* KPI Strip */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map(({ label, value, icon: Icon }) => (
          <div key={label} className="vt-card p-5 flex items-start justify-between">
            <div>
              <p className="text-xs text-zinc-400">{label}</p>
              <p className="text-2xl font-semibold text-white mt-2 tabular-nums">
                {loading ? '—' : value}
              </p>
            </div>
            <Icon className="w-4 h-4 text-zinc-500 mt-0.5" />
          </div>
        ))}
      </div>

      {/* Recent Cases Table */}
      <div className="vt-card overflow-hidden">
        <div className="px-5 py-4 border-b border-zinc-800/80 flex items-center justify-between">
          <h2 className="text-sm font-medium text-white">Recent Cases</h2>
          <Link to="/investigations" className="text-xs text-zinc-400 hover:text-white flex items-center gap-1 transition-colors">
            <span>All cases</span>
            <ArrowUpRight className="w-3.5 h-3.5" />
          </Link>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-zinc-500 border-b border-zinc-800/80">
              <tr>
                <th className="px-5 py-3 font-medium">Title</th>
                <th className="px-5 py-3 font-medium">Status</th>
                <th className="px-5 py-3 font-medium">Videos</th>
                <th className="px-5 py-3 font-medium">Tracks</th>
                <th className="px-5 py-3 font-medium">Created</th>
                <th className="px-5 py-3 font-medium text-right"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {stats?.recent_investigations?.length ? (
                stats.recent_investigations.map((inv) => (
                  <tr key={inv.id} className="hover:bg-zinc-900/60 transition-colors">
                    <td className="px-5 py-3.5 font-medium text-zinc-100">{inv.title}</td>
                    <td className="px-5 py-3.5">
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium capitalize ${
                        inv.status === 'active'
                          ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                          : 'bg-zinc-800 text-zinc-400'
                      }`}>
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-5 py-3.5 text-zinc-400 tabular-nums">{inv.video_count}</td>
                    <td className="px-5 py-3.5 text-zinc-400 tabular-nums">{inv.track_count}</td>
                    <td className="px-5 py-3.5 text-zinc-500 font-mono text-[11px]">{inv.created_at}</td>
                    <td className="px-5 py-3.5 text-right">
                      <Link
                        to="/evidence"
                        onClick={() => {
                          localStorage.setItem('visiontrace_active_case', inv.id);
                          window.dispatchEvent(new CustomEvent('active-case-changed', { detail: inv.id }));
                        }}
                        className="text-xs font-medium text-blue-400 hover:text-blue-300 transition-colors"
                      >
                        Open
                      </Link>
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={6} className="px-5 py-12 text-center text-zinc-500">
                    No cases yet. Start by creating a <Link to="/investigations/new" className="text-blue-400 hover:underline">new case</Link>.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
