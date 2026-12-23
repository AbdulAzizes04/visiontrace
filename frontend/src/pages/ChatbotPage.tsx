import React, { useState, useEffect, useRef } from 'react';
import { useOutletContext, useNavigate } from 'react-router-dom';
import {
  Send, ArrowRight, RefreshCw, MessageSquare, X,
  Play, Pause, SkipBack, SkipForward, ExternalLink, Video
} from 'lucide-react';
import { api } from '../services/api';
import { ChatMessage, Video as VideoType } from '../types';

interface SideClip {
  title: string;
  timestamp: number;
  videoId?: string;
  trackerId?: number;
  jumpUrl?: string;
}

export const ChatbotPage: React.FC = () => {
  const { activeCaseId } = useOutletContext<{ activeCaseId: string }>();
  const navigate = useNavigate();

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [videos, setVideos] = useState<VideoType[]>([]);
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState<string | undefined>(undefined);
  const [loading, setLoading] = useState(false);

  // Right-side video reference panel (keeps chat open on the left!)
  const [sideClip, setSideClip] = useState<SideClip | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const endRef = useRef<HTMLDivElement>(null);

  const loadHistory = async () => {
    if (!activeCaseId) return;
    try {
      const [data, vids] = await Promise.all([
        api.getChatHistory(activeCaseId),
        api.listVideos(activeCaseId).catch(() => []),
      ]);
      setConversationId(data.conversation_id || undefined);
      setMessages(data.messages || []);
      setVideos(vids || []);
    } catch { /* ignore */ }
  };

  useEffect(() => {
    setSideClip(null);
    loadHistory();
  }, [activeCaseId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const seekSideVideo = (ts: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.currentTime = Math.max(0, ts);
    setCurrentTime(Math.max(0, ts));
  };

  const openClip = (s: any) => {
    const clip: SideClip = {
      title: s.title || `Timestamp ${fmt(s.timestamp_seconds || 0)}`,
      timestamp: Number(s.timestamp_seconds || 0),
      videoId: s.video_id || videos[0]?.id,
      trackerId: s.tracker_id,
      jumpUrl: s.jump_url || `/evidence?t=${s.timestamp_seconds}`,
    };
    setSideClip(clip);
    setTimeout(() => {
      if (videoRef.current) {
        videoRef.current.currentTime = clip.timestamp;
        setCurrentTime(clip.timestamp);
      }
    }, 180);
  };

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (videoRef.current.paused) {
      videoRef.current.play().catch(() => {});
      setIsPlaying(true);
    } else {
      videoRef.current.pause();
      setIsPlaying(false);
    }
  };

  const send = async (text?: string) => {
    const q = (text ?? input).trim();
    if (!q || !activeCaseId || loading) return;
    setMessages(prev => [...prev, { id: `tmp-${Date.now()}`, sender: 'user', content: q, sources: [], created_at: new Date().toISOString() }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.sendChatMessage(activeCaseId, q, conversationId);
      if (res.conversation_id) setConversationId(res.conversation_id);
      setMessages(prev => [...prev, { id: res.message_id, sender: 'assistant', content: res.content, sources: res.sources || [], created_at: new Date().toISOString() }]);
    } catch (err: any) {
      setMessages(prev => [...prev, { id: `err-${Date.now()}`, sender: 'assistant', content: err.message || 'Unable to query case data.', sources: [], created_at: new Date().toISOString() }]);
    } finally {
      setLoading(false);
    }
  };

  const fmt = (s: number) => `${Math.floor(s / 60).toString().padStart(2, '0')}:${Math.floor(s % 60).toString().padStart(2, '0')}`;

  const activeSideVideoId = sideClip?.videoId || videos[0]?.id;
  const sideStreamUrl = activeSideVideoId ? `/api/v1/videos/${activeSideVideoId}/stream` : null;

  const prompts = [
    'Which person appears most times?',
    'Are any track IDs the same person?',
    'Why was the suspect matched?',
    'Did the suspect meet anyone?',
  ];

  return (
    <div className={`h-[calc(100vh-120px)] flex flex-col gap-4 ${sideClip ? 'max-w-full' : 'max-w-3xl mx-auto'}`}>
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-white tracking-tight">AI Chatbot</h1>
          <p className="text-xs text-zinc-400 mt-1">
            Answers strictly from stored tracks, zones, and timestamps. Click any video reference to preview it on the right.
          </p>
        </div>
        <button onClick={loadHistory} title="Reload" className="p-2 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-400 hover:text-white">
          <RefreshCw className="w-4 h-4" />
        </button>
      </div>

      {/* Split Workspace: Chat left + Optional Video Evidence preview right */}
      <div className={`flex-1 min-h-0 grid gap-4 ${sideClip ? 'grid-cols-1 lg:grid-cols-12' : 'grid-cols-1'}`}>
        {/* Left: Chat */}
        <div className={`flex flex-col min-h-0 gap-3 ${sideClip ? 'lg:col-span-6' : ''}`}>
          <div className="vt-card flex-1 overflow-y-auto p-5 space-y-4">
            {messages.length === 0 && (
              <div className="h-full flex flex-col items-center justify-center text-center gap-4">
                <div className="w-10 h-10 rounded-xl bg-zinc-900 border border-zinc-800 flex items-center justify-center text-zinc-400">
                  <MessageSquare className="w-4 h-4" />
                </div>
                <p className="text-xs text-zinc-400 max-w-sm">Ask anything about tracks, clothing colors, dwell times, entries, or interactions in this case.</p>
                <div className="flex flex-wrap gap-2 justify-center max-w-md">
                  {prompts.map(p => (
                    <button key={p} onClick={() => send(p)} className="px-3 py-1.5 rounded-full bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs text-zinc-300 transition-colors">
                      {p}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map(m => (
              <div key={m.id} className={`flex ${m.sender === 'user' ? 'justify-end' : 'justify-start'}`}>
                <div className={`max-w-[88%] rounded-xl px-4 py-3 text-xs leading-relaxed whitespace-pre-line space-y-2.5 ${
                  m.sender === 'user'
                    ? 'bg-blue-600 text-white'
                    : 'bg-zinc-900 border border-zinc-800 text-zinc-200'
                }`}>
                  <p>{m.content}</p>
                  {m.sources?.length > 0 && (
                    <div className="pt-2 border-t border-zinc-800 flex flex-wrap gap-1.5">
                      {m.sources.map((s, idx) => {
                        const isActive = sideClip && sideClip.title === s.title && sideClip.timestamp === s.timestamp_seconds;
                        return (
                          <button
                            key={idx}
                            onClick={() => openClip(s)}
                            className={`px-2.5 py-1 rounded-md border text-[11px] flex items-center gap-1 transition-colors ${
                              isActive
                                ? 'bg-blue-600 border-blue-500 text-white'
                                : 'bg-zinc-950 hover:bg-zinc-800 border-zinc-800 text-blue-400'
                            }`}
                          >
                            <span>{s.title}</span>
                            <ArrowRight className="w-3 h-3" />
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && <p className="text-xs text-zinc-500">Searching stored records...</p>}
            <div ref={endRef} />
          </div>

          <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex gap-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about this case (e.g. person in black shirt)..."
              className="vt-input flex-1 px-4 py-2.5 text-xs"
            />
            <button type="submit" disabled={loading || !input.trim()} className="px-4 py-2.5 bg-blue-600 hover:bg-blue-500 disabled:bg-zinc-800 text-white rounded-lg text-xs font-medium flex items-center gap-1.5">
              <span>Send</span>
              <Send className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>

        {/* Right: Docked Video Reference Player */}
        {sideClip && (
          <div className="lg:col-span-6 vt-card p-4 flex flex-col min-h-0 gap-3">
            <div className="flex items-center justify-between gap-2 pb-2 border-b border-zinc-800/80">
              <div className="flex items-center gap-2 min-w-0">
                <Video className="w-4 h-4 text-blue-400 flex-shrink-0" />
                <div className="min-w-0">
                  <p className="text-xs font-medium text-white truncate">{sideClip.title}</p>
                  <p className="text-[10px] font-mono text-zinc-500">Jumped to {fmt(sideClip.timestamp)}</p>
                </div>
              </div>
              <div className="flex items-center gap-1.5 flex-shrink-0">
                <button
                  onClick={() => navigate(sideClip.jumpUrl || `/evidence?t=${sideClip.timestamp}`)}
                  className="px-2.5 py-1 rounded-md bg-zinc-800 hover:bg-zinc-700 text-[11px] text-zinc-200 flex items-center gap-1"
                  title="Open full Video Evidence player"
                >
                  <ExternalLink className="w-3 h-3" />
                  <span>Full View</span>
                </button>
                <button
                  onClick={() => { setSideClip(null); setIsPlaying(false); }}
                  className="p-1.5 rounded-md text-zinc-400 hover:text-white hover:bg-zinc-800"
                  title="Close video preview"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>

            {sideStreamUrl ? (
              <>
                <div className="relative flex-1 min-h-[240px] bg-black rounded-lg overflow-hidden border border-zinc-800 flex items-center justify-center">
                  <video
                    key={activeSideVideoId}
                    ref={videoRef}
                    src={sideStreamUrl}
                    className="w-full h-full object-contain"
                    onLoadedMetadata={() => {
                      if (videoRef.current) {
                        setDuration(videoRef.current.duration || 0);
                        videoRef.current.currentTime = sideClip.timestamp;
                        setCurrentTime(sideClip.timestamp);
                      }
                    }}
                    onTimeUpdate={() => {
                      if (videoRef.current) setCurrentTime(videoRef.current.currentTime);
                    }}
                    onPlay={() => setIsPlaying(true)}
                    onPause={() => setIsPlaying(false)}
                  />
                </div>

                <div className="space-y-2">
                  <input
                    type="range"
                    min={0}
                    max={duration || 1}
                    step={0.1}
                    value={currentTime}
                    onChange={(e) => seekSideVideo(Number(e.target.value))}
                    className="w-full accent-blue-500"
                  />
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => seekSideVideo(currentTime - 5)}
                        className="p-1.5 rounded-md bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300"
                        title="Back 5s"
                      >
                        <SkipBack className="w-3.5 h-3.5" />
                      </button>
                      <button
                        onClick={togglePlay}
                        className="px-3 py-1.5 rounded-md bg-blue-600 hover:bg-blue-500 text-white text-xs font-medium flex items-center gap-1"
                      >
                        {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                        <span>{isPlaying ? 'Pause' : 'Play'}</span>
                      </button>
                      <button
                        onClick={() => seekSideVideo(currentTime + 5)}
                        className="p-1.5 rounded-md bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-zinc-300"
                        title="Forward 5s"
                      >
                        <SkipForward className="w-3.5 h-3.5" />
                      </button>
                    </div>
                    <span className="text-[11px] font-mono text-zinc-400 tabular-nums">
                      {fmt(currentTime)} / {fmt(duration)}
                    </span>
                  </div>
                </div>
              </>
            ) : (
              <div className="flex-1 flex items-center justify-center text-xs text-zinc-500">
                No video source available for this case.
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
