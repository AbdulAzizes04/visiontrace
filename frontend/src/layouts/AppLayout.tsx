import React, { useState, useEffect } from 'react';
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom';
import {
  Shield, LayoutDashboard, FolderOpen, Plus, Video,
  Search, Activity, FileText, MessageSquare, Settings, LogOut, ArrowLeft
} from 'lucide-react';
import { api } from '../services/api';
import { Investigation } from '../types';

export const AppLayout: React.FC = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const [investigations, setInvestigations] = useState<Investigation[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>('');
  const [user, setUser] = useState<any>(null);
  const [navStack, setNavStack] = useState<string[]>([]);

  useEffect(() => {
    const path = location.pathname;
    if (!path || path === '/investigations/new') return;
    setNavStack(prev => {
      if (prev[prev.length - 1] === path) return prev;
      return [...prev.slice(-12), path];
    });
  }, [location.pathname]);

  const handleGlobalBack = () => {
    const curr = location.pathname;
    const prevPages = navStack.filter(p => p !== curr && p !== '/investigations/new');
    if (prevPages.length > 0) {
      navigate(prevPages[prevPages.length - 1]);
      setNavStack(prevPages.slice(0, -1));
      return;
    }
    if (curr === '/investigations') navigate('/dashboard');
    else navigate('/investigations');
  };

  const fetchCases = async () => {
    try {
      const list = await api.listInvestigations();
      setInvestigations(list);
      if (list.length > 0) {
        const stored = localStorage.getItem('visiontrace_active_case');
        if (stored && list.some(i => i.id === stored)) {
          setSelectedCaseId(stored);
        } else {
          const withData = list.find(i => (i.video_count && i.video_count > 0) || (i.track_count && i.track_count > 0));
          const chosenId = withData ? withData.id : list[0].id;
          setSelectedCaseId(chosenId);
          localStorage.setItem('visiontrace_active_case', chosenId);
        }
      } else {
        setSelectedCaseId('');
      }
      return list;
    } catch {
      return [];
    }
  };

  useEffect(() => {
    const initApp = async () => {
      try {
        let u = null;
        try {
          u = await api.getMe();
        } catch {
          const auth = await api.login('investigator', 'investigator123');
          u = auth.user;
        }
        setUser(u);
      } catch {
        // ignore
      }
      await fetchCases();
    };
    initApp();

    const onCaseChanged = (e: any) => {
      if (e.detail) {
        setSelectedCaseId(e.detail);
        localStorage.setItem('visiontrace_active_case', e.detail);
      }
    };
    window.addEventListener('active-case-changed', onCaseChanged);
    return () => window.removeEventListener('active-case-changed', onCaseChanged);
  }, []);

  const handleCaseChange = (caseId: string) => {
    setSelectedCaseId(caseId);
    localStorage.setItem('visiontrace_active_case', caseId);
    window.dispatchEvent(new CustomEvent('active-case-changed', { detail: caseId }));
  };

  const navItems = [
    { name: 'Dashboard', path: '/dashboard', icon: LayoutDashboard },
    { name: 'Cases', path: '/investigations', icon: FolderOpen },
    { name: 'New Case', path: '/investigations/new', icon: Plus },
    { name: 'Video Evidence', path: '/evidence', icon: Video },
    { name: 'Suspect Search', path: '/search', icon: Search },
    { name: 'Gait Analysis', path: '/gait', icon: Activity },
    { name: 'Reports', path: '/reports', icon: FileText },
    { name: 'AI Chatbot', path: '/chat', icon: MessageSquare },
    { name: 'Settings', path: '/settings', icon: Settings },
  ];

  const activeCase = investigations.find(i => i.id === selectedCaseId);

  return (
    <div className="flex h-screen bg-[#09090B] text-zinc-100 overflow-hidden">
      {/* Sidebar */}
      <aside className="w-[236px] bg-[#0E0E11] border-r border-zinc-800/80 flex flex-col flex-shrink-0">
        <div className="h-14 px-5 flex items-center gap-2.5 border-b border-zinc-800/80">
          <div className="w-7 h-7 rounded-lg bg-blue-600/15 border border-blue-500/25 flex items-center justify-center text-blue-400">
            <Shield className="w-4 h-4" />
          </div>
          <span className="font-semibold text-sm tracking-tight text-white">VisionTrace</span>
        </div>

        {/* Case Switcher */}
        <div className="px-3.5 py-3 border-b border-zinc-800/80">
          <label className="text-[10px] font-medium text-zinc-500 uppercase tracking-wider px-1 mb-1.5 block">
            Active Case
          </label>
          <select
            value={selectedCaseId}
            onChange={(e) => handleCaseChange(e.target.value)}
            className="vt-input w-full text-xs px-2.5 py-1.5 truncate"
          >
            {investigations.map(inv => (
              <option key={inv.id} value={inv.id} className="bg-[#0E0E11] text-zinc-100">
                {inv.title}
              </option>
            ))}
            {investigations.length === 0 && <option value="" disabled>No cases</option>}
          </select>
        </div>

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto px-2.5 py-3 space-y-0.5">
          {navItems.map(({ name, path, icon: Icon }) => (
            <NavLink
              key={path}
              to={path}
              end={path === '/investigations'}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-3 py-2 rounded-lg text-[13px] font-medium transition-colors ${
                  isActive
                    ? 'bg-zinc-800/90 text-white'
                    : 'text-zinc-400 hover:text-zinc-100 hover:bg-zinc-900'
                }`
              }
            >
              <Icon className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{name}</span>
            </NavLink>
          ))}
        </nav>

        {/* User Profile */}
        <div className="px-3 py-3 border-t border-zinc-800/80 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 truncate">
            <div className="w-7 h-7 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center text-[11px] font-semibold text-zinc-200 flex-shrink-0">
              {user?.username ? user.username[0].toUpperCase() : 'I'}
            </div>
            <div className="truncate leading-tight">
              <p className="text-xs font-medium text-zinc-200 truncate">{user?.full_name || user?.username || 'Investigator'}</p>
              <p className="text-[10px] text-zinc-500 capitalize">{user?.role || 'Investigator'}</p>
            </div>
          </div>
          <button
            onClick={() => { api.logout(); navigate('/login'); }}
            title="Sign out"
            className="p-1.5 text-zinc-500 hover:text-zinc-200 hover:bg-zinc-800 rounded-md transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-14 bg-[#0E0E11] border-b border-zinc-800/80 px-6 flex items-center justify-between flex-shrink-0 gap-3">
          <div className="flex items-center gap-3 min-w-0">
            {location.pathname !== '/dashboard' && (
              <button
                onClick={handleGlobalBack}
                className="px-2.5 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-800 text-xs font-medium text-zinc-300 hover:text-white flex items-center gap-1.5 transition-colors flex-shrink-0"
                title="Go back"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Back</span>
              </button>
            )}
            <span className="text-xs font-medium text-zinc-300 truncate max-w-xl">
              {activeCase ? activeCase.title : 'Workspace'}
            </span>
          </div>
          <span className="text-[11px] text-zinc-500 hidden sm:inline flex-shrink-0">
            Decision support only · Human verification required
          </span>
        </header>

        <main className="flex-1 overflow-y-auto px-6 py-7">
          <div className="max-w-6xl mx-auto">
            <Outlet context={{
              activeCaseId: selectedCaseId,
              setActiveCaseId: handleCaseChange,
              refreshCases: fetchCases,
              investigations,
            }} />
          </div>
        </main>
      </div>
    </div>
  );
};
