import React, { useEffect } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { hasActiveSession, watchAuthSession } from './lib/authSession.js';
import Layout from './components/Layout.jsx';
import Chat from './pages/Chat.jsx';
import Login from './pages/Login.jsx';
import ResetPassword from './pages/ResetPassword.jsx';
import Landing from './pages/Landing.jsx';
import Dashboard from './pages/Dashboard.jsx';
import DeviceManagement from './pages/DeviceManagement.jsx';
import FarmAnalytics from './pages/FarmAnalytics.jsx';
import Documentation from './pages/Documentation.jsx';
import KnowledgeBase from './pages/KnowledgeBase.jsx';
import ReviewQueue from './pages/ReviewQueue.jsx';
import ProjectDetail from './pages/ProjectDetail.jsx';
import UserManagement from './pages/UserManagement.jsx';
import Staff from './pages/Staff.jsx';
import FarmManagement from './pages/FarmManagement.jsx';
import Administration from './pages/Administration.jsx';
import Notifications from './pages/Notifications.jsx';
import Reports from './pages/Reports.jsx';
import PublicTraceability from './pages/PublicTraceability.jsx';
import McpWorkspace from './pages/McpWorkspace.jsx';
import McpConnect from './pages/McpConnect.jsx';
import EmailAlerts from './pages/EmailAlerts.jsx';
import VietGAPRecords from './pages/VietGAPRecords.jsx';
import CultivationRecords from './pages/CultivationRecords.jsx';
import { ThemeProvider } from './context/ThemeContext.jsx';

// Check Auth wrapper
const PrivateRoute = ({ children }) => {
  if (!hasActiveSession()) {
    return <Navigate to="/login" replace />;
  }
  return children;
};

const LoginRoute = () => hasActiveSession() ? <Navigate to="/app/dashboard" replace /> : <Login />;

function SessionLifecycle() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => watchAuthSession((session, hadAuth) => {
    if (!session && (hadAuth || pathname.startsWith('/app'))) navigate('/login', { replace: true });
    else if (session && pathname === '/login') navigate('/app/dashboard', { replace: true });
  }), [navigate, pathname]);
  return null;
}

function LegacyReportsRoute() {
  const { search } = useLocation();
  const params = new URLSearchParams(search); params.set('tab', 'reports');
  return <Navigate to={`/app/cultivation-records?${params}`} replace />;
}

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <SessionLifecycle />
        <Routes>
          {/* Public: Landing page is home */}
          <Route path="/" element={<Landing />} />
          <Route path="/landing" element={<Navigate to="/" replace />} />
          <Route path="/login" element={<LoginRoute />} />
          <Route path="/reset-password" element={<ResetPassword />} />
          
          {/* Protected: App routes under /app */}
          <Route path="/app" element={
            <PrivateRoute>
              <Layout />
            </PrivateRoute>
          }>
            <Route index element={<Navigate to="/app/dashboard" replace />} />
            <Route path="chat" element={<Chat />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="devices" element={<Navigate to="/app/dashboard?tab=devices" replace />} />
            <Route path="analytics" element={<Navigate to="/app/dashboard?tab=analytics" replace />} />
            <Route path="docs" element={<Documentation />} />
            <Route path="evaluation" element={<Navigate to="/app/docs?tab=evaluation" replace />} />
            <Route path="observability" element={<Navigate to="/app/docs?tab=observability" replace />} />
            <Route path="knowledge" element={<KnowledgeBase />} />
            <Route path="review-queue" element={<ReviewQueue />} />
            <Route path="knowledge/:id" element={<ProjectDetail />} />
            <Route path="traceability" element={<Navigate to="/app/dashboard" replace />} />
            
            {/* Consolidated 1: Hồ sơ canh tác */}
            <Route path="cultivation-records" element={<CultivationRecords />} />
            <Route path="vietgap" element={<Navigate to="/app/cultivation-records?tab=vietgap" replace />} />
            <Route path="reports" element={<LegacyReportsRoute />} />

            {/* Consolidated 2: Thông báo (In-app + Email alerts) */}
            <Route path="notifications" element={<Notifications />} />
            <Route path="email-alerts" element={<Navigate to="/app/notifications?tab=email" replace />} />

            {/* Consolidated 3: Quản lý tài nguyên */}
            <Route path="resources" element={<Administration />} />
            <Route path="admin" element={<Navigate to="/app/resources" replace />} />
            <Route path="users" element={<Navigate to="/app/resources?tab=users" replace />} />
            <Route path="staff" element={<Navigate to="/app/resources?tab=staff" replace />} />
            <Route path="farms" element={<Navigate to="/app/resources?tab=farms" replace />} />
            <Route path="mcp" element={<Navigate to="/app/mcp-workspace" replace />} />
            <Route path="mcp-workspace" element={<McpWorkspace />} />
            <Route path="mcp-connect/:serverId" element={<McpConnect />} />
            <Route path="mcp-connect" element={<Navigate to="/app/mcp-workspace" replace />} />
            <Route path="mcp-servers" element={<Navigate to="/app/mcp-workspace" replace />} />
            <Route path="mcp-tools" element={<Navigate to="/app/mcp-workspace" replace />} />
            <Route path="mcp-executions" element={<Navigate to="/app/mcp-workspace" replace />} />
          </Route>

          {/* Legacy redirects for old paths */}
          <Route path="/dashboard" element={<Navigate to="/app/dashboard" replace />} />
          <Route path="/chat" element={<Navigate to="/app/chat" replace />} />
          <Route path="/devices" element={<Navigate to="/app/dashboard?tab=devices" replace />} />
          <Route path="/analytics" element={<Navigate to="/app/dashboard?tab=analytics" replace />} />
          <Route path="/docs" element={<Navigate to="/app/docs" replace />} />
          <Route path="/knowledge" element={<Navigate to="/app/knowledge" replace />} />
          
          <Route path="/traceability" element={<PublicTraceability />} />

          {/* Catch-all */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
}

