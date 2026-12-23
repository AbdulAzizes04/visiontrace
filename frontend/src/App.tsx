import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { AppLayout } from './layouts/AppLayout';
import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { InvestigationsPage } from './pages/InvestigationsPage';
import { NewInvestigationPage } from './pages/NewInvestigationPage';
import { EvidenceViewerPage } from './pages/EvidenceViewerPage';
import { SuspectSearchPage } from './pages/SuspectSearchPage';
import { PersonTracksPage } from './pages/PersonTracksPage';
import { GaitAnalysisPage } from './pages/GaitAnalysisPage';
import { ActivityTimelinePage } from './pages/ActivityTimelinePage';
import { ChatbotPage } from './pages/ChatbotPage';
import { ReportsPage } from './pages/ReportsPage';
import { SettingsPage } from './pages/SettingsPage';

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public Landing & Login */}
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />

        {/* Protected Investigation Workspace */}
        <Route element={<AppLayout />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/investigations" element={<InvestigationsPage />} />
          <Route path="/investigations/new" element={<NewInvestigationPage />} />
          <Route path="/evidence" element={<EvidenceViewerPage />} />
          <Route path="/search" element={<SuspectSearchPage />} />
          <Route path="/tracks" element={<PersonTracksPage />} />
          <Route path="/gait" element={<GaitAnalysisPage />} />
          <Route path="/timeline" element={<ActivityTimelinePage />} />
          <Route path="/chat" element={<ChatbotPage />} />
          <Route path="/reports" element={<ReportsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>

        {/* Fallback */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
};

export default App;
