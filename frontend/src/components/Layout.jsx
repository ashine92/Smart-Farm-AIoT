import React, { useState, useEffect, useRef } from 'react';
import { Outlet, NavLink, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MessageSquare, LayoutDashboard, Settings, Menu, X, Bell, Globe, User, LogOut, ChevronDown, Sun, Moon, Monitor
} from 'lucide-react';
import { useTheme } from '../context/ThemeContext';

const translations = {
  vi: {
    aiAssistant: 'Trợ lý AI',
    tbDashboard: 'Bảng điều khiển TB',
    aiotSystem: 'Hệ thống AIoT',
    settings: 'Cài đặt',
    logout: 'Đăng xuất',
    notifications: 'Thông báo',
    profile: 'Hồ sơ',
    language: 'Ngôn ngữ',
    vietnamese: 'Tiếng Việt',
    english: 'English',
    darkMode: 'Chế độ tối',
    appTitle: 'SmartFarm',
    noNotifications: 'Không có thông báo mới',
    settingsTitle: 'Cài đặt hệ thống',
    profileTitle: 'Hồ sơ người dùng',
    role: 'Vai trò',
    admin: 'Quản trị viên',
    email: 'Email',
    close: 'Đóng',
    notifTitle: 'Thông báo hệ thống',
    notif1: '🌡️ Nhiệt độ vượt ngưỡng 28°C tại khu vực A',
    notif1time: '5 phút trước',
    notif2: '💧 Độ ẩm đất khu B đang thấp (45%)',
    notif2time: '15 phút trước',
    notif3: '✅ Hệ thống tưới tự động đã kích hoạt',
    notif3time: '1 giờ trước',
    theme: 'Giao diện',
    light: 'Sáng',
    dark: 'Tối',
    system: 'Hệ thống',
  },
  en: {
    aiAssistant: 'AI Assistant',
    tbDashboard: 'TB Dashboard',
    aiotSystem: 'AIoT System',
    settings: 'Settings',
    logout: 'Logout',
    notifications: 'Notifications',
    profile: 'Profile',
    language: 'Language',
    vietnamese: 'Tiếng Việt',
    english: 'English',
    darkMode: 'Dark Mode',
    appTitle: 'SmartFarm',
    noNotifications: 'No new notifications',
    settingsTitle: 'System Settings',
    profileTitle: 'User Profile',
    role: 'Role',
    admin: 'Administrator',
    email: 'Email',
    close: 'Close',
    notifTitle: 'System Notifications',
    notif1: '🌡️ Temperature exceeded 28°C in Zone A',
    notif1time: '5 mins ago',
    notif2: '💧 Soil moisture in Zone B is low (45%)',
    notif2time: '15 mins ago',
    notif3: '✅ Auto irrigation system activated',
    theme: 'Theme',
    light: 'Light',
    dark: 'Dark',
    system: 'System',
  },
};

function LLMSwitcher() {
  const [status, setStatus] = React.useState(null);
  const [switching, setSwitching] = React.useState(false);
  const [message, setMessage] = React.useState('');

  const token = localStorage.getItem('accessToken');
  const headers = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  React.useEffect(() => {
    fetch('/api/v1/llm/status', { headers })
      .then(r => r.json())
      .then(data => setStatus(data))
      .catch(() => {});
  }, []);

  const handleSwitch = async (provider) => {
    if (!status || provider === status.provider) return;
    setSwitching(true);
    setMessage('');
    try {
      const res = await fetch('/api/v1/llm/switch', {
        method: 'POST',
        headers,
        body: JSON.stringify({ provider }),
      });
      const data = await res.json();
      if (res.ok) {
        setStatus(prev => ({ ...prev, provider: data.provider, model: data.model }));
        setMessage(`✅ ${data.message}`);
        // Notify other components (like Chat.jsx)
        window.dispatchEvent(new CustomEvent('llm_switched', { detail: data }));
      } else {
        setMessage(`❌ ${data.detail || 'Lỗi chuyển đổi'}`);
      }
    } catch {
      setMessage('❌ Không thể kết nối server');
    } finally {
      setSwitching(false);
    }
  };

  if (!status) return null;

  return (
    <div className="settings-item" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 12 }}>
      <div>
        <div className="settings-label">🤖 Mô hình AI</div>
        <div className="settings-desc">
          Đang dùng: <strong>{status.provider === 'azure' ? `☁️ Azure (${status.model})` : `🖥️ Ollama (${status.model})`}</strong>
        </div>
      </div>
      <div className="settings-toggle-group">
        <button
          className={`settings-toggle-btn ${status.provider === 'azure' ? 'active' : ''}`}
          onClick={() => handleSwitch('azure')}
          disabled={switching || !status.available_providers?.includes('azure')}
          style={{ opacity: status.available_providers?.includes('azure') ? 1 : 0.4 }}
        >
          ☁️ Azure OpenAI
        </button>
        <button
          className={`settings-toggle-btn ${status.provider === 'ollama' ? 'active' : ''}`}
          onClick={() => handleSwitch('ollama')}
          disabled={switching || !status.available_providers?.includes('ollama')}
          style={{ opacity: status.available_providers?.includes('ollama') ? 1 : 0.4 }}
        >
          🖥️ Ollama (Local)
        </button>
      </div>
      {message && <div style={{ fontSize: 12, padding: '4px 0' }}>{message}</div>}
      {switching && <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>Đang chuyển đổi...</div>}
    </div>
  );
}

export default function Layout() {
  const { theme, setTheme, isDark } = useTheme();
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 1024);
  const [sidebarOpen, setSidebarOpen] = useState(!isMobile);
  const [lang, setLang] = useState(() => localStorage.getItem('lang') || 'vi');
  const [showNotif, setShowNotif] = useState(false);
  const [showProfile, setShowProfile] = useState(false);
  const [showSettings, setShowSettings] = useState(false);
  const [showLangMenu, setShowLangMenu] = useState(false);
  const location = useLocation();
  
  const notifRef = useRef(null);
  const profileRef = useRef(null);
  const settingsRef = useRef(null);
  const langRef = useRef(null);

  const t = translations[lang];

  const navItems = [
    { path: '/chat', label: t.aiAssistant, icon: MessageSquare },
    { path: '/dashboard', label: t.tbDashboard, icon: LayoutDashboard },
  ];

  const pageTitle = navItems.find(i => i.path === location.pathname)?.label || 'Smart Farm AIoT';

  // Save lang to localStorage
  useEffect(() => {
    localStorage.setItem('lang', lang);
  }, [lang]);

  // Click outside to close dropdowns
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) setShowNotif(false);
      if (profileRef.current && !profileRef.current.contains(e.target)) setShowProfile(false);
      if (settingsRef.current && !settingsRef.current.contains(e.target)) setShowSettings(false);
      if (langRef.current && !langRef.current.contains(e.target)) setShowLangMenu(false);
    };
    document.addEventListener('mousedown', handleClickOutside);

    const handleResize = () => {
      const mobile = window.innerWidth <= 1024;
      setIsMobile(mobile);
      if (!mobile) setSidebarOpen(true);
      else setSidebarOpen(false);
    };
    window.addEventListener('resize', handleResize);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      window.removeEventListener('resize', handleResize);
    };
  }, []);

  const username = localStorage.getItem('username') || 'Admin';
  const initials = username.slice(0, 2).toUpperCase();

  return (
    <div className="app-layout">
      {/* Sidebar */}
      <motion.aside 
        initial={false}
        animate={{ x: sidebarOpen ? 0 : -320 }}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}
        className={`sidebar glass-panel`}
        style={{
          margin: '16px',
          height: 'calc(100vh - 32px)',
          borderRadius: 'var(--radius-xl)',
          position: 'fixed',
        }}
      >
        <div className="sidebar-header" style={{ borderBottom: '1px solid rgba(255,255,255,0.05)' }}>
          <div className="sidebar-logo">
            <motion.div 
              whileHover={{ rotate: 180 }}
              transition={{ duration: 0.3 }}
              className="sidebar-logo-icon"
            >
              🌱
            </motion.div>
            <span className="sidebar-logo-text">{t.appTitle}</span>
          </div>
        </div>

        <nav className="sidebar-nav">
          <div className="nav-section-title">{t.aiotSystem}</div>
          {navItems.map((item, i) => (
            <motion.div
              key={item.path}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
            >
              <NavLink
                to={item.path}
                className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
                onClick={() => {
                  if (isMobile) setSidebarOpen(false);
                }}
              >
                <item.icon size={18} />
                {item.label}
              </NavLink>
            </motion.div>
          ))}
        </nav>

        <div style={{ padding: '16px 12px', borderTop: '1px solid rgba(255,255,255,0.05)' }}>
          <motion.div 
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            className="nav-item" 
            style={{ cursor: 'pointer' }}
            onClick={() => { 
              setShowSettings(true); 
              if (isMobile) setSidebarOpen(false); 
            }}
          >
            <Settings size={18} />
            {t.settings}
          </motion.div>
          <motion.div 
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            className="nav-item" 
            style={{ color: 'var(--color-accent-rose)', cursor: 'pointer', marginTop: 8 }}
            onClick={() => {
              localStorage.removeItem('accessToken');
              window.location.href = '/login';
            }}
          >
            <LogOut size={18} />
            {t.logout}
          </motion.div>
        </div>
      </motion.aside>

      {/* Main Content */}
      <div 
        className="main-content" 
        style={{ 
          marginLeft: isMobile ? 0 : (sidebarOpen ? 312 : 0), 
          transition: 'margin-left 0.3s cubic-bezier(0.2, 0.8, 0.2, 1)',
          width: isMobile ? '100%' : (sidebarOpen ? 'calc(100% - 312px)' : '100%')
        }}
      >
        <header className="topbar">
          <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
            <button
              className="topbar-btn"
              onClick={() => setSidebarOpen(!sidebarOpen)}
              id="menu-toggle"
            >
              {sidebarOpen ? <X size={18} /> : <Menu size={18} />}
            </button>
            <h1 className="topbar-title">{pageTitle}</h1>
          </div>
          <div className="topbar-actions">
            {/* Quick Theme Toggle */}
            <button
              className="topbar-btn"
              onClick={() => setTheme(isDark ? 'light' : 'dark')}
              title={t.theme}
            >
              {isDark ? <Sun size={18} /> : <Moon size={18} />}
            </button>

            {/* Language Toggle */}
            <div ref={langRef} style={{ position: 'relative' }}>
              <button 
                className="topbar-btn" 
                id="lang-toggle"
                onClick={() => { setShowLangMenu(!showLangMenu); setShowNotif(false); setShowProfile(false); }}
                title={t.language}
              >
                <Globe size={18} />
              </button>
              {showLangMenu && (
                <div className="dropdown-menu" style={{ right: 0, minWidth: 160 }}>
                  <div className="dropdown-header">{t.language}</div>
                  <div 
                    className={`dropdown-item ${lang === 'vi' ? 'active' : ''}`}
                    onClick={() => { setLang('vi'); setShowLangMenu(false); }}
                  >
                    🇻🇳 {t.vietnamese}
                  </div>
                  <div 
                    className={`dropdown-item ${lang === 'en' ? 'active' : ''}`}
                    onClick={() => { setLang('en'); setShowLangMenu(false); }}
                  >
                    🇬🇧 {t.english}
                  </div>
                </div>
              )}
            </div>

            {/* Notifications */}
            <div ref={notifRef} style={{ position: 'relative' }}>
              <button 
                className="topbar-btn" 
                id="notifications-btn"
                onClick={() => { setShowNotif(!showNotif); setShowProfile(false); setShowLangMenu(false); }}
                title={t.notifications}
              >
                <Bell size={18} />
                <span className="badge">3</span>
              </button>
              {showNotif && (
                <div className="dropdown-menu" style={{ right: 0, minWidth: 320 }}>
                  <div className="dropdown-header">{t.notifTitle}</div>
                  <div className="dropdown-item notif-item">
                    <div className="notif-text">{t.notif1}</div>
                    <div className="notif-time">{t.notif1time}</div>
                  </div>
                  <div className="dropdown-item notif-item">
                    <div className="notif-text">{t.notif2}</div>
                    <div className="notif-time">{t.notif2time}</div>
                  </div>
                  <div className="dropdown-item notif-item">
                    <div className="notif-text">{t.notif3}</div>
                    <div className="notif-time">{t.notif3time}</div>
                  </div>
                </div>
              )}
            </div>

            {/* Profile */}
            <div ref={profileRef} style={{ position: 'relative' }}>
              <div 
                style={{
                  display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer',
                  padding: '4px 8px 4px 4px', borderRadius: 'var(--radius-md)',
                  border: '1px solid transparent',
                  transition: 'all var(--transition-fast)',
                }}
                className="profile-trigger"
                onClick={() => { setShowProfile(!showProfile); setShowNotif(false); setShowLangMenu(false); }}
                id="profile-btn"
              >
                <div style={{
                  width: 36, height: 36, borderRadius: 'var(--radius-md)',
                  background: 'linear-gradient(135deg, var(--color-primary), var(--color-accent-cyan))',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontWeight: 700, fontSize: 14,
                }}>
                  {initials}
                </div>
                <ChevronDown size={14} style={{ color: 'var(--text-muted)', transition: 'transform 0.2s', transform: showProfile ? 'rotate(180deg)' : 'rotate(0)' }} />
              </div>
              {showProfile && (
                <div className="dropdown-menu" style={{ right: 0, minWidth: 240 }}>
                  <div className="dropdown-header">{t.profileTitle}</div>
                  <div style={{ padding: '12px 16px', display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div style={{
                      width: 48, height: 48, borderRadius: 'var(--radius-lg)',
                      background: 'linear-gradient(135deg, var(--color-primary), var(--color-accent-cyan))',
                      display: 'flex', alignItems: 'center', justifyContent: 'center',
                      fontWeight: 700, fontSize: 18, flexShrink: 0,
                    }}>
                      {initials}
                    </div>
                    <div>
                      <div style={{ fontWeight: 600, fontSize: 15 }}>{username}</div>
                      <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>{t.role}: {t.admin}</div>
                    </div>
                  </div>
                  <div className="dropdown-divider" />
                  <div className="dropdown-item" onClick={() => { setShowProfile(false); setShowSettings(true); }}>
                    <Settings size={15} /> {t.settings}
                  </div>
                  <div className="dropdown-divider" />
                  <div 
                    className="dropdown-item" 
                    style={{ color: 'var(--color-accent-rose)' }}
                    onClick={() => {
                      localStorage.removeItem('accessToken');
                      window.location.href = '/login';
                    }}
                  >
                    <LogOut size={15} /> {t.logout}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className={location.pathname === '/dashboard' || location.pathname === '/chat' ? '' : 'page-content'} style={{ height: 'calc(100vh - 64px)', overflowX: 'hidden' }}>
          <AnimatePresence mode="wait">
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 10, filter: 'blur(4px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -10, filter: 'blur(4px)' }}
              transition={{ duration: 0.2 }}
              style={{ height: '100%' }}
            >
              <Outlet context={{ lang, t }} />
            </motion.div>
          </AnimatePresence>
        </main>
      </div>

      {/* Settings Modal */}
      {showSettings && (
        <div className="modal-overlay" onClick={() => setShowSettings(false)}>
          <div className="modal-content" ref={settingsRef} onClick={e => e.stopPropagation()}>
            <div className="modal-header">
              <h2>{t.settingsTitle}</h2>
              <button className="topbar-btn" onClick={() => setShowSettings(false)}><X size={18} /></button>
            </div>
            <div className="modal-body">
              {/* Language Setting */}
              <div className="settings-item">
                <div>
                  <div className="settings-label">{t.language}</div>
                  <div className="settings-desc">{lang === 'vi' ? 'Chọn ngôn ngữ hiển thị giao diện' : 'Choose display language'}</div>
                </div>
                <div className="settings-toggle-group">
                  <button 
                    className={`settings-toggle-btn ${lang === 'vi' ? 'active' : ''}`}
                    onClick={() => setLang('vi')}
                  >
                    🇻🇳 VI
                  </button>
                  <button 
                    className={`settings-toggle-btn ${lang === 'en' ? 'active' : ''}`}
                    onClick={() => setLang('en')}
                  >
                    🇬🇧 EN
                  </button>
                </div>
              </div>

              {/* Theme Setting */}
              <div className="settings-item">
                <div>
                  <div className="settings-label">{t.theme}</div>
                  <div className="settings-desc">{lang === 'vi' ? 'Chọn chế độ hiển thị Sáng/Tối' : 'Choose Light/Dark display mode'}</div>
                </div>
                <div className="settings-toggle-group">
                  <button 
                    className={`settings-toggle-btn ${theme === 'light' ? 'active' : ''}`}
                    onClick={() => setTheme('light')}
                  >
                    <Sun size={14} style={{ display: 'inline', marginRight: 4, verticalAlign: 'text-bottom' }} /> {t.light}
                  </button>
                  <button 
                    className={`settings-toggle-btn ${theme === 'dark' ? 'active' : ''}`}
                    onClick={() => setTheme('dark')}
                  >
                    <Moon size={14} style={{ display: 'inline', marginRight: 4, verticalAlign: 'text-bottom' }} /> {t.dark}
                  </button>
                  <button 
                    className={`settings-toggle-btn ${theme === 'system' ? 'active' : ''}`}
                    onClick={() => setTheme('system')}
                  >
                    <Monitor size={14} style={{ display: 'inline', marginRight: 4, verticalAlign: 'text-bottom' }} /> {t.system}
                  </button>
                </div>
              </div>

              {/* AI Model Setting */}
              <LLMSwitcher />
            </div>
          </div>
        </div>
      )}

      <style>{`
        /* Removed display: none for #menu-toggle so it works on desktop */
      `}</style>
    </div>
  );
}
