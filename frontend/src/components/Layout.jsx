import React, { useState, useEffect, useRef, useCallback } from 'react';
import { Outlet, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MessageSquare, LayoutDashboard, Settings, Menu, X, Bell, Globe, LogOut, ChevronDown, Sun, Moon, Monitor, Cpu, Activity, Sparkles, Check, BookOpen, Database, Users, Map, FileCheck, FileText, Wrench, ListChecks, Server, Sprout, Cloud, Mail, ShieldCheck, CheckCheck, ExternalLink
} from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { cn } from '../lib/utils';
import { Toaster } from 'react-hot-toast';
import api from '../lib/api';
import { clearAuthSession, getAuthValue } from '../lib/authSession.js';
import { ErrorBoundary } from './ErrorBoundary';

const translations = {
  vi: {
    aiAssistant: 'Trợ lý AI',
    tbDashboard: 'Bảng điều khiển',
    vietgapRecords: 'Nhật ký VietGAP',
    deviceManagement: 'Quản lý thiết bị',
    farmAnalytics: 'Phân tích trang trại',
    emailAlerts: 'Cảnh báo Email',
    docs: 'Tài liệu',
    knowledgeBase: 'Quản lý Kiến thức',
    systemAdministration: 'Quản lý hệ thống',
    userManagement: 'Quản lý Người dùng',
    staffManagement: 'Quản lý Nhân công',
    farmManagement: 'Quản lý Nông trại',
    aiotSystem: 'Hệ thống AIoT',
    settings: 'Cài đặt',
    logout: 'Đăng xuất',
    notifications: 'Thông báo',
    profile: 'Hồ sơ',
    language: 'Ngôn ngữ',
    vietnamese: 'Tiếng Việt',
    english: 'English',
    darkMode: 'Chế độ tối',
    appTitle: 'SATY Smart Farm',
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
    tbDashboard: 'Dashboard',
    vietgapRecords: 'VietGAP Records',
    deviceManagement: 'Device Management',
    farmAnalytics: 'Farm Analytics',
    emailAlerts: 'Email Alerts',
    docs: 'Documentation',
    knowledgeBase: 'Knowledge Base',
    systemAdministration: 'System Administration',
    userManagement: 'User Management',
    staffManagement: 'Staff Management',
    farmManagement: 'Farm Management',
    aiotSystem: 'AIoT System',
    settings: 'Settings',
    logout: 'Logout',
    notifications: 'Notifications',
    profile: 'Profile',
    language: 'Language',
    vietnamese: 'Tiếng Việt',
    english: 'English',
    darkMode: 'Dark Mode',
    appTitle: 'SATY Smart Farm',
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
    notif3time: '1 hour ago',
    theme: 'Theme',
    light: 'Light',
    dark: 'Dark',
    system: 'System',
  },
};

export default function Layout() {
  const { theme, setTheme, isDark } = useTheme();
  const [isMobile, setIsMobile] = useState(window.innerWidth < 1024);
  const [sidebarOpen, setSidebarOpen] = useState(!isMobile);
  const [sidebarExpanded, setSidebarExpanded] = useState(() => localStorage.getItem('agri_sidebar_expanded') === 'true');
  const [lang, setLang] = useState(() => localStorage.getItem('lang') || 'vi');

  // Dropdown States
  const [showNotif, setShowNotif] = useState(false);
  const [showLangMenu, setShowLangMenu] = useState(false);
  const [showThemeMenu, setShowThemeMenu] = useState(false);
  const [showModelMenu, setShowModelMenu] = useState(false);

  // Modal State
  const [showSettings, setShowSettings] = useState(false);

  // LLM State
  const [llmStatus, setLlmStatus] = useState(null);
  const [llmSwitching, setLlmSwitching] = useState(false);
  const [llmMessage, setLlmMessage] = useState('');

  const location = useLocation();
  const isChatPage = location.pathname === '/app/chat';
  const navigate = useNavigate();

  // Real Notification State
  const [unreadCount, setUnreadCount] = useState(0);
  const [headerNotifications, setHeaderNotifications] = useState([]);
  const [loadingHeaderNotifs, setLoadingHeaderNotifs] = useState(false);

  // Refs for click outside
  const notifRef = useRef(null);
  const langRef = useRef(null);
  const themeRef = useRef(null);
  const modelRef = useRef(null);
  const settingsRef = useRef(null);

  const t = translations[lang];

  const userRole = getAuthValue('userRole') || 'FARMER';
  const isAdmin = userRole === 'ADMIN';
  const isManager = userRole === 'FARM_MANAGER';
  const isFarmer = userRole === 'FARMER';
  const isExpert = userRole === 'AGRICULTURAL_EXPERT';

  const navItems = [
    { path: '/app/chat', label: t.aiAssistant, icon: MessageSquare, show: true },
    { path: '/app/dashboard', label: t.tbDashboard, icon: LayoutDashboard, show: !isExpert },
    {
      path: '/app/cultivation-records',
      label: "Hồ sơ canh tác",
      icon: ListChecks,
      show: true,
      matchPaths: ['/app/cultivation-records', '/app/vietgap', '/app/reports']
    },
    { path: '/app/knowledge', label: t.knowledgeBase, icon: Database, show: isAdmin || isExpert },
    { path: '/app/review-queue', label: "Duyệt Tri thức", icon: FileCheck, show: isExpert },
    {
      path: '/app/resources',
      label: "Quản lý tài nguyên",
      icon: ShieldCheck,
      show: isAdmin || isManager || isFarmer,
      matchPaths: ['/app/resources', '/app/admin', '/app/users', '/app/staff', '/app/farms']
    },
    {
      path: '/app/mcp-workspace',
      label: "Quản lý MCP",
      icon: Server,
      show: true,
      matchPaths: ['/app/mcp-workspace', '/app/mcp-connect']
    },
    {
      path: '/app/notifications',
      label: t.notifications || "Thông báo",
      icon: Bell,
      show: true,
      matchPaths: ['/app/notifications', '/app/email-alerts']
    },
    { path: '/app/docs', label: t.docs, icon: BookOpen, show: true, matchPaths: ['/app/docs', '/app/evaluation', '/app/observability'] },
  ].filter(item => item.show);

  const pageTitle = navItems.find(i => i.path === location.pathname)?.label || t.appTitle;

  const fetchHeaderNotifications = useCallback(async () => {
    const token = localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
    if (!token) return;
    try {
      setLoadingHeaderNotifs(true);
      const [countData, listData] = await Promise.all([
        api.get('/notifications/unread-count'),
        api.get('/notifications?limit=5')
      ]);
      const count = countData?.unread_count ?? countData?.data?.unread_count ?? 0;
      setUnreadCount(count);
      const items = Array.isArray(listData) ? listData : (listData?.data || []);
      setHeaderNotifications(items);
    } catch (e) {
      // ignore
    } finally {
      setLoadingHeaderNotifs(false);
    }
  }, []);

  const handleHeaderMarkRead = async (notif) => {
    try {
      if (!notif.read_at) {
        await api.post(`/notifications/${notif.id}/read`);
        setHeaderNotifications(prev => prev.map(n => n.id === notif.id ? { ...n, read_at: new Date().toISOString() } : n));
        setUnreadCount(prev => Math.max(0, prev - 1));
      }
      setShowNotif(false);
      if (notif.metadata_json?.action_url) {
        navigate(notif.metadata_json.action_url);
      } else {
        navigate('/app/notifications');
      }
    } catch (e) { }
  };

  const handleHeaderMarkAllRead = async () => {
    try {
      await api.post('/notifications/mark-all-read');
      setHeaderNotifications(prev => prev.map(n => ({ ...n, read_at: n.read_at || new Date().toISOString() })));
      setUnreadCount(0);
    } catch (e) { }
  };

  useEffect(() => {
    localStorage.setItem('lang', lang);
  }, [lang]);

  useEffect(() => {
    localStorage.setItem('agri_sidebar_expanded', String(sidebarExpanded));
  }, [sidebarExpanded]);

  useEffect(() => {
    if (!isMobile || !sidebarOpen) return;
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') {
        setSidebarOpen(false);
        document.getElementById('agri-menu-toggle')?.focus();
      }
    };
    document.addEventListener('keydown', closeOnEscape);
    return () => document.removeEventListener('keydown', closeOnEscape);
  }, [isMobile, sidebarOpen]);

  useEffect(() => {
    fetchHeaderNotifications();
    const interval = setInterval(fetchHeaderNotifications, 30000);
    return () => clearInterval(interval);
  }, [fetchHeaderNotifications]);

  useEffect(() => {
    const token = localStorage.getItem('accessToken') || sessionStorage.getItem('accessToken');
    if (!token) return;
    api.get('/llm/status')
      .then(data => setLlmStatus(data))
      .catch(() => { });
  }, []);

  const handleLlmSwitch = async (provider) => {
    if (!llmStatus || provider === llmStatus.provider) return;
    setLlmSwitching(true);
    setLlmMessage('');
    try {
      const data = await api.post('/llm/switch', { provider });
      setLlmStatus(prev => ({ ...prev, provider: data?.provider || provider, model: data?.model || '' }));
      setLlmMessage(`✅ ${data?.message || 'Chuyển đổi thành công'}`);
      window.dispatchEvent(new CustomEvent('llm_switched', { detail: data }));
      // Close menu on success
      setTimeout(() => setShowModelMenu(false), 1000);
    } catch (err) {
      setLlmMessage(`❌ ${err.message || 'Lỗi chuyển đổi'}`);
    } finally {
      setLlmSwitching(false);
    }
  };

  useEffect(() => {
    const handleClickOutside = (e) => {
      if (notifRef.current && !notifRef.current.contains(e.target)) setShowNotif(false);
      if (langRef.current && !langRef.current.contains(e.target)) setShowLangMenu(false);
      if (themeRef.current && !themeRef.current.contains(e.target)) setShowThemeMenu(false);
      if (modelRef.current && !modelRef.current.contains(e.target)) setShowModelMenu(false);
      if (settingsRef.current && !settingsRef.current.contains(e.target)) setShowSettings(false);
    };
    document.addEventListener('mousedown', handleClickOutside);

    const handleResize = () => {
      const mobile = window.innerWidth < 1024;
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

  // Close all other menus when one opens
  const toggleMenu = (menu) => {
    if (menu !== 'notif') setShowNotif(false);
    if (menu !== 'lang') setShowLangMenu(false);
    if (menu !== 'theme') setShowThemeMenu(false);
    if (menu !== 'model') setShowModelMenu(false);
  };

  const username = getAuthValue('username') || 'Tài khoản';
  const initials = username.slice(0, 2).toUpperCase();
  const farmName = "Smart Farm AIoT";

  return (
    <div className="agri-workspace flex bg-background overflow-hidden relative">
      {/* Premium subtle noise overlay */}
      <div className="noise-overlay" />

      {/* Sidebar Overlay for Mobile */}
      <AnimatePresence>
        {isMobile && sidebarOpen && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/50 z-40 backdrop-blur-sm"
            onClick={() => setSidebarOpen(false)}
          />
        )}
      </AnimatePresence>

      {/* Sidebar */}
      <motion.aside
        initial={false}
        animate={{ x: sidebarOpen ? 0 : -280 }}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}
        className="agri-sidebar fixed lg:static top-0 left-0 h-full z-50 flex flex-col shrink-0"
        data-expanded={isMobile || sidebarExpanded}
        data-open={sidebarOpen}
        aria-label="Điều hướng chính"
        aria-hidden={!sidebarOpen}
        inert={sidebarOpen ? undefined : ''}
      >
        <div className="agri-sidebar-brand flex items-center gap-3">
          <div className="agri-brand-mark w-10 h-10 shrink-0 flex items-center justify-center">
            <Sprout size={20} className="text-white" />
          </div>
          <div className="agri-sidebar-label flex flex-col min-w-0 flex-1">
            <span className="font-semibold text-sm tracking-tight text-foreground leading-none truncate">{t.appTitle}</span>
            <span className="text-xs text-muted-foreground mt-1 font-medium">{farmName}</span>
          </div>
          {isMobile && <button type="button" className="p-1 shrink-0 rounded-md" aria-label="Đóng menu" onClick={() => { setSidebarOpen(false); document.getElementById('agri-menu-toggle')?.focus(); }}><X size={18} /></button>}
        </div>

        <nav className="flex-1 overflow-y-auto p-4 space-y-1">
          <div className="agri-sidebar-label text-[11px] font-semibold text-muted-foreground px-3 mb-2">{t.aiotSystem}</div>
          {navItems.map((item, i) => (
            <motion.div
              key={item.path}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
            >
              <NavLink
                to={item.path}
                title={item.label}
                aria-label={item.label}
                className={({ isActive }) => cn(
                  "agri-nav-item flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors duration-200 active:opacity-90",
                  (isActive || (item.matchPaths && item.matchPaths.some(p => location.pathname.startsWith(p))))
                    ? "bg-primary text-primary-foreground shadow-primary"
                    : "text-muted-foreground hover:bg-slate-100 dark:hover:bg-white/5 hover:text-foreground"
                )}
                onClick={() => {
                  if (isMobile) setSidebarOpen(false);
                }}
              >
                <item.icon size={18} />
                <span className="agri-sidebar-label">{item.label}</span>
              </NavLink>
            </motion.div>
          ))}
        </nav>

        <div className="agri-sidebar-footer space-y-1">
          <button
            className="agri-nav-item w-full flex items-center gap-3 text-sm font-medium"
            title={t.settings}
            aria-label={t.settings}
            onClick={() => {
              setShowSettings(true);
              if (isMobile) setSidebarOpen(false);
            }}
          >
            <Settings size={18} />
            <span className="agri-sidebar-label">{t.settings}</span>
          </button>

          <div className="agri-sidebar-user mt-4 pt-4 flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-primary/10 text-primary flex items-center justify-center font-bold">
              {initials}
            </div>
            <div className="agri-sidebar-label flex flex-col flex-1 min-w-0">
              <span className="text-sm font-semibold">{username}</span>
              <span className="text-xs text-muted-foreground">{isAdmin ? t.admin : (userRole || 'User')}</span>
            </div>
            <button
              className="p-2 text-muted-foreground hover:text-danger hover:bg-danger/10 rounded-md transition-colors"
              aria-label={t.logout}
              title={t.logout}
              onClick={() => {
                clearAuthSession();
                window.location.href = '/login';
              }}
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </motion.aside>

      {/* Main Content */}
      <div className="agri-stage flex-1 flex flex-col min-w-0 min-h-0">
        <header className="agri-topbar shrink-0 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-4">
            <button
              className="agri-topbar-icon p-2 rounded-lg text-muted-foreground transition-colors"
              id="agri-menu-toggle"
              aria-label={isMobile ? 'Mở hoặc đóng menu' : 'Mở rộng hoặc thu gọn menu'}
              aria-expanded={isMobile ? sidebarOpen : sidebarExpanded}
              onClick={() => isMobile ? setSidebarOpen(!sidebarOpen) : setSidebarExpanded(!sidebarExpanded)}
            >
              <Menu size={20} />
            </button>
            <h1 className="text-lg font-bold sm:text-xl truncate max-w-[150px] sm:max-w-none">{pageTitle}</h1>
          </div>

          <div className="flex items-center gap-3">

            {/* AI Model Switcher */}
            {llmStatus && (
              <div ref={modelRef} className="relative hidden sm:block">
                <button
                  onClick={() => { toggleMenu('model'); setShowModelMenu(!showModelMenu); }}
                  className={cn(
                    "flex items-center gap-2 px-3 py-1.5 rounded-full border transition-colors text-sm font-medium",
                    llmStatus.provider === 'azure'
                      ? "bg-primary/10 border-primary/20 text-primary hover:bg-primary/20"
                      : "bg-amber-500/10 border-amber-500/20 text-amber-500 hover:bg-amber-500/20"
                  )}
                >
                  <Sparkles size={14} />
                  <span>{llmStatus.provider === 'azure' ? 'Azure' : 'Ollama'}</span>
                  <span className="text-[10px] opacity-70 ml-1">({llmStatus.model})</span>
                  <ChevronDown size={14} className="ml-1 opacity-70" />
                </button>
                <AnimatePresence>
                  {showModelMenu && (
                    <motion.div
                      initial={{ opacity: 0, y: 10, scale: 0.95 }}
                      animate={{ opacity: 1, y: 0, scale: 1 }}
                      exit={{ opacity: 0, y: 10, scale: 0.95 }}
                      className="absolute right-0 mt-2 w-64 glass-card rounded-xl shadow-lg border border-border/50 py-2 z-50 origin-top-right"
                    >
                      <div className="px-4 py-2 text-xs font-semibold text-muted-foreground mb-1">Mô hình AI</div>

                      <button
                        onClick={() => handleLlmSwitch('azure')}
                        disabled={llmSwitching || !llmStatus.available_providers?.includes('azure')}
                        className={cn(
                          "w-full flex items-center justify-between px-4 py-2.5 text-sm transition-colors",
                          llmStatus.provider === 'azure' ? "bg-primary/5 text-primary" : "hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground",
                          !llmStatus.available_providers?.includes('azure') && "opacity-50 cursor-not-allowed"
                        )}
                      >
                        <div className="flex items-center gap-3">
                          <Cloud size={18} className="text-primary" />
                          <div className="flex flex-col items-start">
                            <span className="font-semibold">Azure OpenAI</span>
                            <span className="text-[10px] text-muted-foreground">GPT-5</span>
                          </div>
                        </div>
                        {llmStatus.provider === 'azure' && <Check size={16} />}
                      </button>

                      <button
                        onClick={() => handleLlmSwitch('ollama')}
                        disabled={llmSwitching || !llmStatus.available_providers?.includes('ollama')}
                        className={cn(
                          "w-full flex items-center justify-between px-4 py-2.5 text-sm transition-colors",
                          llmStatus.provider === 'ollama' ? "bg-amber-500/5 text-amber-500" : "hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground",
                          !llmStatus.available_providers?.includes('ollama') && "opacity-50 cursor-not-allowed"
                        )}
                      >
                        <div className="flex items-center gap-3">
                          <Cpu size={18} className="text-amber-500" />
                          <div className="flex flex-col items-start">
                            <span className="font-semibold">Ollama (Local)</span>
                            <span className="text-[10px] text-muted-foreground">Qwen 2.5</span>
                          </div>
                        </div>
                        {llmStatus.provider === 'ollama' && <Check size={16} />}
                      </button>

                      {llmMessage && (
                        <div className="px-4 py-2 mt-1 mx-2 rounded bg-slate-100 dark:bg-slate-800 text-xs font-medium text-center">
                          {llmMessage}
                        </div>
                      )}
                      {llmSwitching && (
                        <div className="px-4 py-2 mt-1 mx-2 rounded bg-slate-100 dark:bg-slate-800 text-xs font-medium text-center text-muted-foreground motion-safe:animate-pulse">
                          Đang chuyển đổi…
                        </div>
                      )}
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            )}

            {/* Theme Toggle Dropdown */}
            <div ref={themeRef} className="relative">
              <button
                className="w-10 h-10 rounded-full flex items-center justify-center text-muted-foreground hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
                onClick={() => { toggleMenu('theme'); setShowThemeMenu(!showThemeMenu); }}
                title={t.theme}
              >
                {theme === 'light' ? <Sun size={18} /> : theme === 'dark' ? <Moon size={18} /> : <Monitor size={18} />}
              </button>
              <AnimatePresence>
                {showThemeMenu && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: 0.95 }}
                    className="absolute right-0 mt-2 w-40 glass-card rounded-xl shadow-lg border border-border/50 py-2 z-50 origin-top-right"
                  >
                    <div className="px-4 py-2 text-xs font-semibold text-muted-foreground mb-1">{t.theme}</div>
                    {[
                      { id: 'light', icon: Sun, label: t.light },
                      { id: 'dark', icon: Moon, label: t.dark },
                      { id: 'system', icon: Monitor, label: t.system }
                    ].map((item) => (
                      <button
                        key={item.id}
                        className={cn("w-full flex items-center justify-between px-4 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors", theme === item.id && "text-primary font-medium")}
                        onClick={() => { setTheme(item.id); setShowThemeMenu(false); }}
                      >
                        <div className="flex items-center gap-3">
                          <item.icon size={16} className="text-muted-foreground" />
                          <span>{item.label}</span>
                        </div>
                        {theme === item.id && <Check size={14} />}
                      </button>
                    ))}
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Language Toggle Dropdown */}
            <div ref={langRef} className="relative">
              <button
                className="w-10 h-10 rounded-full flex items-center justify-center text-muted-foreground hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
                onClick={() => { toggleMenu('lang'); setShowLangMenu(!showLangMenu); }}
                title={t.language}
              >
                <Globe size={18} />
              </button>
              <AnimatePresence>
                {showLangMenu && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: 0.95 }}
                    className="absolute right-0 mt-2 w-40 glass-card rounded-xl shadow-lg border border-border/50 py-2 z-50 origin-top-right"
                  >
                    <div className="px-4 py-2 text-xs font-semibold text-muted-foreground mb-1">{t.language}</div>
                    <button
                      className={cn("w-full flex items-center justify-between px-4 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors", lang === 'vi' && "text-primary font-medium")}
                      onClick={() => { setLang('vi'); setShowLangMenu(false); }}
                    >
                      <div className="flex items-center gap-3"><span className="text-xs font-semibold text-primary">VN</span> <span>{t.vietnamese}</span></div>
                      {lang === 'vi' && <Check size={14} />}
                    </button>
                    <button
                      className={cn("w-full flex items-center justify-between px-4 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors", lang === 'en' && "text-primary font-medium")}
                      onClick={() => { setLang('en'); setShowLangMenu(false); }}
                    >
                      <div className="flex items-center gap-3"><span className="text-xs font-semibold text-primary">EN</span> <span>{t.english}</span></div>
                      {lang === 'en' && <Check size={14} />}
                    </button>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>

            {/* Notifications Dropdown */}
            <div ref={notifRef} className="relative">
              <button
                className="relative w-10 h-10 rounded-full flex items-center justify-center text-muted-foreground hover:bg-slate-200 dark:hover:bg-slate-800 transition-colors"
                onClick={() => {
                  toggleMenu('notif');
                  const nextState = !showNotif;
                  setShowNotif(nextState);
                  if (nextState) fetchHeaderNotifications();
                }}
                title={t.notifications}
              >
                <Bell size={18} />
                {unreadCount > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 rounded-full bg-danger text-white text-[10px] font-bold flex items-center justify-center ring-2 ring-background animate-pulse">
                    {unreadCount > 99 ? '99+' : unreadCount}
                  </span>
                )}
              </button>
              <AnimatePresence>
                {showNotif && (
                  <motion.div
                    initial={{ opacity: 0, y: 10, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: 0.95 }}
                    className="absolute right-0 mt-2 w-84 sm:w-96 glass-card rounded-2xl shadow-xl border border-border/60 py-2 z-50 origin-top-right overflow-hidden"
                  >
                    <div className="px-4 py-3 border-b border-border/50 flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-foreground">{t.notifTitle || 'Thông báo hệ thống'}</span>
                        {unreadCount > 0 && (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-danger/10 text-danger border border-danger/20">
                            {unreadCount} mới
                          </span>
                        )}
                      </div>
                      {unreadCount > 0 && (
                        <button
                          onClick={handleHeaderMarkAllRead}
                          className="text-[11px] font-medium text-primary hover:underline flex items-center gap-1 cursor-pointer"
                        >
                          <CheckCheck size={13} />
                          <span>Đọc tất cả</span>
                        </button>
                      )}
                    </div>

                    <div className="max-h-[340px] overflow-y-auto custom-scrollbar divide-y divide-border/40">
                      {headerNotifications.length === 0 ? (
                        <div className="p-8 text-center text-xs text-muted-foreground">
                          <Bell size={24} className="mx-auto mb-2 text-muted-foreground/40" />
                          <span>{t.noNotifications || 'Không có thông báo mới'}</span>
                        </div>
                      ) : (
                        headerNotifications.map((n) => {
                          const isUnread = !n.read_at;
                          return (
                            <div
                              key={n.id}
                              onClick={() => handleHeaderMarkRead(n)}
                              className={cn(
                                "px-4 py-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors cursor-pointer flex items-start gap-3",
                                isUnread && "bg-primary/5"
                              )}
                            >
                              <div className={cn(
                                "w-2 h-2 rounded-full mt-1.5 shrink-0",
                                isUnread ? "bg-primary animate-pulse" : "bg-transparent"
                              )} />
                              <div className="flex-1 min-w-0">
                                <div className="text-xs font-semibold text-foreground truncate">{n.title}</div>
                                <div className="text-[11px] text-muted-foreground line-clamp-2 mt-0.5">{n.message}</div>
                                <div className="text-[10px] text-muted-foreground/75 mt-1">
                                  {new Date(n.created_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })} • {new Date(n.created_at).toLocaleDateString('vi-VN')}
                                </div>
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>

                    <div className="px-4 py-2.5 border-t border-border/50 bg-muted/20 text-center">
                      <button
                        onClick={() => { setShowNotif(false); navigate('/app/notifications'); }}
                        className="text-xs font-bold text-primary hover:underline inline-flex items-center gap-1.5 cursor-pointer"
                      >
                        <span>Xem tất cả thông báo</span>
                        <ExternalLink size={12} />
                      </button>
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </header>

        <main data-page={location.pathname.split('/').pop()} className={cn(
          "agri-content flex-1 min-h-0",
          isChatPage ? "flex flex-col overflow-hidden" : "overflow-y-auto custom-scrollbar"
        )}>
          <ErrorBoundary>
            <Outlet context={{ lang, t }} />
          </ErrorBoundary>
        </main>
      </div>

      {/* Settings Modal (Simplified since theme and LLM moved out) */}
      <AnimatePresence>
        {showSettings && (
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="fixed inset-0 bg-black/40 backdrop-blur-sm z-50 flex items-center justify-center p-4"
            onClick={() => setShowSettings(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
              className="glass-card w-full max-w-md p-0 overflow-hidden"
              ref={settingsRef} onClick={e => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50">
                <h2 className="font-bold text-lg">{t.settingsTitle}</h2>
                <button className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground transition-colors" onClick={() => setShowSettings(false)}>
                  <X size={18} />
                </button>
              </div>
              <div className="p-6">
                <p className="text-muted-foreground text-sm">Cài đặt nâng cao sẽ được phát triển trong phiên bản tiếp theo.</p>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
      <Toaster position="top-right" />
    </div>
  );
}
