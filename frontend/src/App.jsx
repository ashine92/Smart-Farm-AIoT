import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout.jsx';
import Chat from './pages/Chat.jsx';
import Login from './pages/Login.jsx';
import Dashboard from './pages/Dashboard.jsx';
import DeviceManagement from './pages/DeviceManagement.jsx';
import FarmAnalytics from './pages/FarmAnalytics.jsx';
import Documentation from './pages/Documentation.jsx';
import KnowledgeBase from './pages/KnowledgeBase.jsx';
import ProjectDetail from './pages/ProjectDetail.jsx';
import Traceability from './pages/Traceability.jsx';
import { ThemeProvider } from './context/ThemeContext.jsx';

// Check Auth wrapper
const PrivateRoute = ({ children }) => {
  const token = localStorage.getItem('accessToken');
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return children;
};

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <Routes>
          <Route path="/login" element={<Login />} />
          
          <Route path="/" element={
            <PrivateRoute>
              <Layout />
            </PrivateRoute>
          }>
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="chat" element={<Chat />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="devices" element={<DeviceManagement />} />
            <Route path="analytics" element={<FarmAnalytics />} />
            <Route path="docs" element={<Documentation />} />
            <Route path="knowledge" element={<KnowledgeBase />} />
            <Route path="knowledge/:id" element={<ProjectDetail />} />
            <Route path="traceability" element={<Traceability />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
}
