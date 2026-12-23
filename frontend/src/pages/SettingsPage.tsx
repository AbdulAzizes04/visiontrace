import React, { useState, useEffect } from 'react';
import { RefreshCw } from 'lucide-react';
import { api } from '../services/api';

export const SettingsPage: React.FC = () => {
  const [models, setModels] = useState<any | null>(null);
  const [dpdp, setDpdp] = useState<any | null>(null);
  const [bias, setBias] = useState<any | null>(null);
  const [benchmarks, setBenchmarks] = useState<any | null>(null);
  const [logs, setLogs] = useState<any[]>([]);
  const [purgeMsg, setPurgeMsg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [m, l, d, b, bm] = await Promise.all([
        api.getModelStatus(),
        api.getAuditLogs(),
        api.getDpdpCompliance().catch(() => null),
        api.getBiasReport().catch(() => null),
        api.getBenchmarks().catch(() => null),
      ]);
      setModels(m); setLogs(l); setDpdp(d); setBias(b); setBenchmarks(bm);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">Settings</h1>
          <p className="text-xs text-zinc-400 mt-1">Models, privacy governance (DPDP Act 2023), bias checks, benchmarks, and audit log.</p>
        </div>
        <button onClick={load} className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-400 hover:text-white">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
        </button>
      </div>

      {/* DPDP Compliance */}
      {dpdp && (
        <section className="vt-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-medium text-white">{dpdp.framework}</h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Consent recorded: {dpdp.cases_with_consent_or_basis}/{dpdp.total_cases} · Hashed videos: {dpdp.evidence_integrity?.sha256_hashed_videos}/{dpdp.evidence_integrity?.total_videos} · Expired: {dpdp.expired_cases?.length || 0}
              </p>
            </div>
            <button
              onClick={async () => {
                const r = await api.purgeExpiredCases(true);
                setPurgeMsg(`${r.message} (${r.expired_count} expired)`);
              }}
              className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-200"
            >
              Check Retention
            </button>
          </div>
          {purgeMsg && <p className="text-xs text-amber-400">{purgeMsg}</p>}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {dpdp.principles?.map((p: any) => (
              <div key={p.name} className="p-3.5 rounded-lg bg-zinc-900/60 border border-zinc-800/80">
                <p className="text-xs font-medium text-zinc-100">{p.name}</p>
                <p className="text-[11px] text-zinc-400 mt-1 leading-snug">{p.detail}</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Bias & Benchmarks */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {bias && (
          <section className="vt-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-medium text-white">Bias & Variance Check</h2>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300">
                {bias.bias_alert ? 'Variance alert' : 'Within tolerance'}
              </span>
            </div>
            <p className="text-[11px] text-zinc-400 leading-relaxed">{bias.methodology_note}</p>
            <div className="text-xs space-y-1 pt-2 border-t border-zinc-800/80">
              <p className="text-zinc-300">Quality score disparity: <span className="font-mono text-white">{bias.quality_score_disparity}</span></p>
              <p className="text-zinc-300">Clothing color disparity: <span className="font-mono text-white">{bias.clothing_color_disparity}</span></p>
            </div>
          </section>
        )}

        {benchmarks && (
          <section className="vt-card p-5 space-y-3">
            <h2 className="text-sm font-medium text-white">Benchmark Plan</h2>
            <div className="space-y-2">
              {benchmarks.benchmarks?.map((b: any) => (
                <div key={b.key} className="flex items-center justify-between gap-3 text-xs py-1.5 border-b border-zinc-800/60 last:border-0">
                  <div>
                    <p className="font-medium text-zinc-100">{b.name}</p>
                    <p className="text-[11px] text-zinc-500">{b.metrics.join(', ')}</p>
                  </div>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full capitalize ${b.status === 'ready' ? 'bg-emerald-500/10 text-emerald-400' : 'bg-zinc-800 text-zinc-400'}`}>
                    {b.status.replace('_', ' ')}
                  </span>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>

      {/* Model Registry */}
      {models && (
        <section className="vt-card overflow-hidden">
          <div className="px-5 py-3.5 border-b border-zinc-800/80 flex items-center justify-between">
            <h2 className="text-sm font-medium text-white">Models</h2>
            <span className="text-[11px] font-mono text-zinc-500">{models.device_name}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="text-zinc-500 border-b border-zinc-800/80">
                <tr><th className="px-5 py-2.5 font-medium">Model</th><th className="px-5 py-2.5 font-medium">Category</th><th className="px-5 py-2.5 font-medium">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/60">
                {models.models?.map((m: any) => (
                  <tr key={m.key}>
                    <td className="px-5 py-2.5 font-medium text-zinc-200">{m.name}</td>
                    <td className="px-5 py-2.5 text-zinc-400">{m.category}</td>
                    <td className="px-5 py-2.5"><span className="text-[11px] text-emerald-400 capitalize">{m.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Audit Log */}
      <section className="vt-card overflow-hidden">
        <div className="px-5 py-3.5 border-b border-zinc-800/80 text-sm font-medium text-white">Audit Log</div>
        <div className="overflow-x-auto max-h-64 overflow-y-auto">
          <table className="w-full text-left text-xs font-mono">
            <thead className="text-zinc-500 border-b border-zinc-800/80 sticky top-0 bg-[#131317]">
              <tr><th className="px-5 py-2.5 font-medium">Time</th><th className="px-5 py-2.5 font-medium">User</th><th className="px-5 py-2.5 font-medium">Action</th><th className="px-5 py-2.5 font-medium">Target</th></tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/60">
              {logs.map(l => (
                <tr key={l.id}>
                  <td className="px-5 py-2 text-zinc-500">{l.created_at}</td>
                  <td className="px-5 py-2 font-sans text-zinc-300">{l.username}</td>
                  <td className="px-5 py-2 text-blue-400">{l.action}</td>
                  <td className="px-5 py-2 font-sans text-zinc-500 capitalize">{l.target_type}</td>
                </tr>
              ))}
              {logs.length === 0 && <tr><td colSpan={4} className="px-5 py-8 text-center text-zinc-500 font-sans">No audit entries yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
