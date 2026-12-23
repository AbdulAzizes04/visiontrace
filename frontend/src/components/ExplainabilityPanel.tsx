import React, { useState } from 'react';
import { ChevronDown, ChevronUp, Info } from 'lucide-react';
import { ExplainabilityBreakdown } from '../types';

interface Props {
  data?: ExplainabilityBreakdown | null;
  defaultOpen?: boolean;
}

export const ExplainabilityPanel: React.FC<Props> = ({ data, defaultOpen = false }) => {
  const [open, setOpen] = useState(defaultOpen);

  if (!data || !data.factors?.length) return null;

  return (
    <div className="pt-2 border-t border-zinc-800/80 space-y-2">
      <button
        type="button"
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between text-[11px] font-medium text-zinc-400 hover:text-zinc-200 transition-colors"
      >
        <span className="flex items-center gap-1.5">
          <Info className="w-3.5 h-3.5 text-blue-400" />
          <span>Why this score? ({data.method_label})</span>
        </span>
        {open ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
      </button>

      {open && (
        <div className="p-3 rounded-lg bg-zinc-950/70 border border-zinc-800/80 space-y-2.5 text-[11px]">
          <p className="text-zinc-300 leading-relaxed">{data.summary}</p>

          <div className="space-y-2">
            {data.factors.map((f) => (
              <div key={f.key} className="space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className={f.available ? 'text-zinc-200 font-medium' : 'text-zinc-500'}>
                    {f.name}
                  </span>
                  {f.available ? (
                    <span className="font-mono text-zinc-300 tabular-nums">
                      {Math.round(f.raw_score ?? 0)}% × {Math.round(f.effective_weight)}% ={' '}
                      <span className="text-blue-400">+{f.contribution_pts.toFixed(1)} pts</span>
                    </span>
                  ) : (
                    <span className="text-zinc-500 italic">Skipped</span>
                  )}
                </div>
                <div className="w-full h-1.5 rounded-full bg-zinc-800 overflow-hidden">
                  {f.available && (
                    <div
                      className="h-full rounded-full bg-blue-500"
                      style={{ width: `${Math.max(3, Math.min(100, f.raw_score ?? 0))}%` }}
                    />
                  )}
                </div>
                <p className="text-[10px] text-zinc-500 leading-snug">{f.reason}</p>
              </div>
            ))}
          </div>

          {data.limitations?.length > 0 && (
            <div className="pt-2 border-t border-zinc-800/80 space-y-1">
              <p className="text-[10px] font-medium text-amber-400/90">Limitations &amp; Decision Support Notice</p>
              {data.limitations.map((lim, i) => (
                <p key={i} className="text-[10px] text-zinc-500 leading-snug">• {lim}</p>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
