import React, { useState, useEffect } from 'react';
import { Link, useNavigate, useOutletContext } from 'react-router-dom';
import { FolderOpen, Plus, Search, Trash2, RefreshCw, AlertCircle } from 'lucide-react';
import { api } from '../services/api';
import { Investigation } from '../types';

export const InvestigationsPage: React.FC = () => {
  const navigate = useNavigate();
  const outletCtx = useOutletContext<{ refreshCases?: () => Promise<any>; setActiveCaseId?: (id: string) => void }>() || {};
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [searchTerm, setSearchTerm] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchCases = async () => {
    setLoading(true);
    setError(null);
    try {
      setInvestigations(await api.listInvestigations());
    } catch (err: any) {
      setError(err.message || 'Failed to load cases');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchCases();
  }, []);

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Delete this case and its records?')) return;
    try {
      await api.deleteInvestigation(id);
      setInvestigations(prev => prev.filter(i => i.id !== id));
      if (outletCtx.refreshCases) await outletCtx.refreshCases();
    } catch (err: any) {
      setError(err.message || 'Failed to delete case');
    }
  };

  const openCase = (id: string) => {
    if (outletCtx.setActiveCaseId) outletCtx.setActiveCaseId(id);
    else {
      localStorage.setItem('visiontrace_active_case', id);
      window.dispatchEvent(new CustomEvent('active-case-changed', { detail: id }));
    }
    navigate('/evidence');
  };

  const filtered = investigations.filter(i =>
    i.title.toLowerCase().includes(searchTerm.toLowerCase()) ||
    (i.incident_location && i.incident_location.toLowerCase().includes(searchTerm.toLowerCase())) ||
    (i.incident_type && i.incident_type.toLowerCase().includes(searchTerm.toLowerCase()))
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Cases</h1>
          <p className="text-xs text-zinc-400 mt-1">Manage uploaded footage and review records.</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={fetchCases}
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

      <div className="relative max-w-sm">
        <Search className="w-4 h-4 text-zinc-500 absolute left-3 top-1/2 -translate-y-1/2" />
        <input
          type="text"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          placeholder="Search cases..."
          className="vt-input w-full pl-9 pr-3 py-2 text-xs"
        />
      </div>

      {loading ? (
        <p className="py-12 text-center text-xs text-zinc-500">Loading cases...</p>
      ) : filtered.length === 0 ? (
        <div className="vt-card py-16 text-center space-y-3">
          <FolderOpen className="w-8 h-8 text-zinc-600 mx-auto" />
          <p className="text-sm font-medium text-zinc-300">No cases found</p>
          <Link
            to="/investigations/new"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium"
          >
            <Plus className="w-3.5 h-3.5" /> New Case
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((inv) => (
            <div
              key={inv.id}
              onClick={() => openCase(inv.id)}
              className="vt-card p-5 hover:border-zinc-700 transition-colors cursor-pointer flex flex-col justify-between gap-4 group"
            >
              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-medium capitalize ${
                    inv.status === 'active'
                      ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'
                      : 'bg-zinc-800 text-zinc-400'
                  }`}>
                    {inv.status}
                  </span>
                  <button
                    onClick={(e) => handleDelete(inv.id, e)}
                    title="Delete case"
                    className="p-1 text-zinc-500 hover:text-rose-400 transition-colors"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
                <h3 className="text-sm font-semibold text-white group-hover:text-blue-400 transition-colors line-clamp-1">
                  {inv.title}
                </h3>
                <p className="text-xs text-zinc-400 line-clamp-2 min-h-[32px]">
                  {inv.incident_summary || inv.description || 'No summary provided.'}
                </p>
              </div>

              <div className="pt-3 border-t border-zinc-800/80 flex items-center justify-between text-[11px] text-zinc-500">
                <span className="tabular-nums">{inv.video_count} video · {inv.track_count} tracks · {inv.event_count} events</span>
                <span className="text-blue-400 font-medium">Open →</span>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
