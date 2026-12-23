import React from 'react';
import { Link } from 'react-router-dom';
import { Shield, ArrowRight, Eye, Search, Shuffle, FileText, MessageSquare, Lock } from 'lucide-react';

export const LandingPage: React.FC = () => {
  const features = [
    { icon: Eye, title: 'Detection & Privacy View', desc: 'YOLO and ByteTrack person tracking paired with an optional anime/cel-cartoon anonymized review mode.' },
    { icon: Search, title: 'Multi-Modal Matching', desc: 'Combines face, body Re-ID, gait, and height into one confidence lead with human confirm/reject review.' },
    { icon: Shuffle, title: 'Automatic Mode', desc: 'No photo? Clusters movers by walking style and body shape to flag potential clothing changes side-by-side.' },
    { icon: FileText, title: 'Spatial Reports & PDF', desc: 'First entry/exit, movement paths, occupancy heatmaps, zone dwell times, interactions, and PDF export.' },
    { icon: MessageSquare, title: 'Grounded AI Chatbot', desc: 'Answers only from stored case data with exact timestamps, jump-to-video links, and honest abstention.' },
    { icon: Lock, title: 'Privacy & Governance', desc: 'Purpose limitation, consent tracking, retention limits, audit logging, and bias checks aligned with DPDP Act 2023.' },
  ];

  return (
    <div className="min-h-screen bg-[#09090B] text-zinc-100 flex flex-col">
      {/* Minimal Nav */}
      <header className="h-16 border-b border-zinc-800/80 bg-[#09090B]/90 backdrop-blur-md sticky top-0 z-50">
        <div className="max-w-6xl mx-auto px-6 h-full flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-blue-600/15 border border-blue-500/25 flex items-center justify-center text-blue-400">
              <Shield className="w-4 h-4" />
            </div>
            <span className="font-semibold text-sm tracking-tight text-white">VisionTrace AI</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login" className="text-xs font-medium text-zinc-400 hover:text-white px-3 py-1.5 transition-colors">
              Sign in
            </Link>
            <Link
              to="/dashboard"
              className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-xs font-medium transition-colors flex items-center gap-1.5"
            >
              <span>Open Workspace</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="max-w-4xl mx-auto px-6 pt-24 pb-20 text-center">
        <p className="text-xs font-medium text-blue-400 tracking-wide mb-4">
          AI-Assisted Surveillance Investigation
        </p>
        <h1 className="text-4xl sm:text-5xl font-semibold tracking-tight text-white leading-[1.12] mb-6">
          Review surveillance footage with clarity, privacy, and verifiable leads.
        </h1>
        <p className="text-sm sm:text-base text-zinc-400 max-w-2xl mx-auto leading-relaxed mb-9">
          Upload video footage, track every person, search with a photo or automatic cloth-change clustering, ask grounded questions, and export complete PDF reports—designed strictly as decision support, never automated verdicts.
        </p>
        <div className="flex items-center justify-center gap-3">
          <Link
            to="/dashboard"
            className="px-5 py-2.5 bg-blue-600 hover:bg-blue-500 text-white rounded-lg text-sm font-medium transition-colors flex items-center gap-2"
          >
            <span>Open Dashboard</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
          <Link
            to="/investigations/new"
            className="px-5 py-2.5 bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-200 rounded-lg text-sm font-medium transition-colors"
          >
            New Case
          </Link>
        </div>
      </section>

      {/* Feature Grid */}
      <section className="max-w-6xl mx-auto px-6 pb-24">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {features.map(({ icon: Icon, title, desc }) => (
            <div key={title} className="p-6 rounded-xl bg-[#131317] border border-zinc-800/80 hover:border-zinc-700 transition-colors">
              <div className="w-9 h-9 rounded-lg bg-zinc-900 border border-zinc-800 flex items-center justify-center text-blue-400 mb-4">
                <Icon className="w-4 h-4" />
              </div>
              <h3 className="text-sm font-semibold text-white mb-1.5">{title}</h3>
              <p className="text-xs text-zinc-400 leading-relaxed">{desc}</p>
            </div>
          ))}
        </div>
      </section>

      <footer className="mt-auto border-t border-zinc-800/80 py-6 text-center text-xs text-zinc-500">
        VisionTrace AI · Decision-support leads require human verification.
      </footer>
    </div>
  );
};
