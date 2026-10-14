import React, { useState, useEffect, useRef } from 'react';
import { Outlet, NavLink, useLocation } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  MessageSquare, LayoutDashboard, Settings, Menu, X, Bell, Globe, LogOut, ChevronDown, Sun, Moon, Monitor, Cpu, Activity, Sparkles, Check, BookOpen, Database, QrCode, Users, Map, FileCheck, FileText, Wrench, ListChecks, Server
} from 'lucide-react';
import { useTheme } from '../context/ThemeContext';
import { cn } from '../lib/utils';
import { Toaster } from 'react-hot-toast';
import SimulatorService from '../services/SimulatorService';

const translations = {
  vi: {
    aiAssistant: 'Trợ lý AI',
    tbDashboard: 'Bảng điều khiển',
    deviceManagement: 'Quản lý thiết bị',
    farmAnalytics: 'Phân tích trang trại',
    docs: 'Tài liệu',
    knowledgeBase: 'Quản lý Kiến thức',
    traceability: 'Truy xuất Nguồn gốc',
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
    deviceManagement: 'Device Management',
    farmAnalytics: 'Farm Analytics',
    docs: 'Documentation',
    knowledgeBase: 'Knowledge Base',
    traceability: 'Traceability',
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
  const [isMobile, setIsMobile] = useState(window.innerWidth <= 1024);
  const [sidebarOpen, setSidebarOpen] = useState(!isMobile);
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
  
  // Refs for click outside
  const notifRef = useRef(null);
  const langRef = useRef(null);
  const themeRef = useRef(null);
  const modelRef = useRef(null);
  const settingsRef = useRef(null);

  const t = translations[lang];

  const userRole = localStorage.getItem('userRole') || 'FARMER';
  const isAdmin = userRole === 'ADMIN';
  const isManager = userRole === 'FARM_MANAGER';
  const isFarmer = userRole === 'FARMER';
  const isExpert = userRole === 'AGRICULTURAL_EXPERT';

  const navItems = [
    { path: '/app/chat', label: t.aiAssistant, icon: MessageSquare, show: true },
    { path: '/app/dashboard', label: t.tbDashboard, icon: LayoutDashboard, show: !isExpert },
    { path: '/app/devices', label: t.deviceManagement, icon: Cpu, show: !isExpert },
    { path: '/app/analytics', label: t.farmAnalytics, icon: Activity, show: isAdmin || isManager },
    { path: '/app/reports', label: "Báo cáo", icon: FileText, show: isAdmin || isManager || isExpert },
    { path: '/app/traceability', label: t.traceability, icon: QrCode, show: !isExpert },
    { path: '/app/knowledge', label: t.knowledgeBase, icon: Database, show: isAdmin || isExpert },
    { path: '/app/review-queue', label: "Duyệt Tri thức", icon: FileCheck, show: isExpert },
    { path: '/app/docs', label: t.docs, icon: BookOpen, show: true },
    { path: '/app/farms', label: t.farmManagement, icon: Map, show: isAdmin || isManager || isFarmer },
    { path: '/app/users', label: t.userManagement, icon: Users, show: isAdmin },
    { path: '/app/staff', label: t.staffManagement, icon: Users, show: isManager || isAdmin },
    { path: '/app/mcp-servers', label: "MCP Servers", icon: Server, show: isAdmin },
    { path: '/app/mcp-tools', label: "MCP Tools", icon: Wrench, show: isAdmin },
    { path: '/app/mcp-executions', label: "Tool Executions", icon: ListChecks, show: isAdmin },
  ].filter(item => item.show);

  const pageTitle = navItems.find(i => i.path === location.pathname)?.label || t.appTitle;

  useEffect(() => {
    localStorage.setItem('lang', lang);
  }, [lang]);

  useEffect(() => {
    const token = localStorage.getItem('accessToken');
    fetch('/api/v1/llm/status', { headers: { 'Authorization': `Bearer ${token}` } })
      .then(r => r.json())
      .then(data => setLlmStatus(data))
      .catch(() => {});
      
    // Start Simulator Service
    SimulatorService.start();
    return () => SimulatorService.stop();
  }, []);

  const handleLlmSwitch = async (provider) => {
    if (!llmStatus || provider === llmStatus.provider) return;
    setLlmSwitching(true);
    setLlmMessage('');
    const token = localStorage.getItem('accessToken');
    try {
      const res = await fetch('/api/v1/llm/switch', {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider }),
      });
      const data = await res.json();
      if (res.ok) {
        setLlmStatus(prev => ({ ...prev, provider: data.provider, model: data.model }));
        setLlmMessage(`✅ ${data.message}`);
        window.dispatchEvent(new CustomEvent('llm_switched', { detail: data }));
        // Close menu on success
        setTimeout(() => setShowModelMenu(false), 1000);
      } else {
        setLlmMessage(`❌ ${data.detail || 'Lỗi chuyển đổi'}`);
      }
    } catch {
      setLlmMessage('❌ Không thể kết nối server');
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

  // Close all other menus when one opens
  const toggleMenu = (menu) => {
    if (menu !== 'notif') setShowNotif(false);
    if (menu !== 'lang') setShowLangMenu(false);
    if (menu !== 'theme') setShowThemeMenu(false);
    if (menu !== 'model') setShowModelMenu(false);
  };

  const username = localStorage.getItem('username') || 'Admin';
  const initials = username.slice(0, 2).toUpperCase();
  const farmName = "Green Valley Farm";

  return (
    <div className="flex h-screen bg-slate-50 dark:bg-[#0F172A] overflow-hidden relative">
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
        animate={{ x: sidebarOpen ? 0 : -320, width: sidebarOpen ? 280 : 0 }}
        transition={{ type: "spring", stiffness: 300, damping: 30 }}
        className={cn(
          "fixed lg:static top-0 left-0 h-full z-50 flex flex-col glass-card m-0 lg:m-4 lg:h-[calc(100vh-32px)] border-r lg:border border-border",
          "w-[280px]"
        )}
      >
        <div className="p-6 flex items-center gap-3 border-b border-border/50">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-soft">
            <span className="text-xl">🌱</span>
          </div>
          <div className="flex flex-col">
            <span className="font-bold text-lg tracking-tight text-foreground leading-none">{t.appTitle}</span>
            <span className="text-xs text-muted-foreground mt-1 font-medium">{farmName}</span>
          </div>
        </div>

        <nav className="flex-1 overflow-y-auto p-4 space-y-1">
          <div className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider px-3 mb-2">{t.aiotSystem}</div>
          {navItems.map((item, i) => (
            <motion.div
              key={item.path}
              initial={{ opacity: 0, x: -20 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.1 }}
            >
              <NavLink
                to={item.path}
                className={({ isActive }) => cn(
                  "flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-200 active:scale-[0.98]",
                  isActive 
                    ? "bg-primary text-primary-foreground shadow-primary" 
                    : "text-muted-foreground hover:bg-slate-100 dark:hover:bg-white/5 hover:text-foreground"
                )}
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

        <div className="p-4 border-t border-border/50 space-y-1">
          <button 
            className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-white/5 hover:text-foreground transition-all active:scale-[0.98]"
            onClick={() => { 
              setShowSettings(true); 
              if (isMobile) setSidebarOpen(false); 
            }}
          >
            <Settings size={18} />
            {t.settings}
          </button>
          
          <div className="mt-4 pt-4 border-t border-border/50 flex items-center gap-3">
            <div className="w-10 h-10 rounded-full bg-primary/10 text-primary flex items-center justify-center font-bold">
              {initials}
            </div>
            <div className="flex flex-col flex-1">
              <span className="text-sm font-semibold">{username}</span>
              <span className="text-xs text-muted-foreground">{isAdmin ? t.admin : (userRole || 'User')}</span>
            </div>
            <button 
              className="p-2 text-muted-foreground hover:text-danger hover:bg-danger/10 rounded-md transition-all"
              onClick={() => {
                localStorage.removeItem('accessToken');
                localStorage.removeItem('refreshToken');
                localStorage.removeItem('farmId');
                localStorage.removeItem('username');
                localStorage.removeItem('userRole');
                window.location.href = '/login';
              }}
            >
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </motion.aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-[72px] flex items-center justify-between px-6 bg-transparent border-b border-border/50 backdrop-blur-xl sticky top-0 z-30">
          <div className="flex items-center gap-4">
            <button
              className="p-2 -ml-2 rounded-lg text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
              onClick={() => setSidebarOpen(!sidebarOpen)}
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
                    "flex items-center gap-2 px-3 py-1.5 rounded-full border transition-all text-sm font-medium",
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
                      <div className="px-4 py-2 text-xs font-semibold text-muted-foreground uppercase mb-1">Mô hình AI</div>
                      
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
                          <span className="text-xl">☁️</span>
                          <div className="flex flex-col items-start">
                            <span className="font-semibold">Azure OpenAI</span>
                            <span className="text-[10px] text-muted-foreground">GPT-4 Turbo</span>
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
                          <span className="text-xl">🖥️</span>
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
                        <div className="px-4 py-2 mt-1 mx-2 rounded bg-slate-100 dark:bg-slate-800 text-xs font-medium text-center text-muted-foreground animate-pulse">
                          Đang chuyển đổi...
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
                    <div className="px-4 py-2 text-xs font-semibold text-muted-foreground uppercase mb-1">{t.theme}</div>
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
                    <div className="px-4 py-2 text-xs font-semibold text-muted-foreground uppercase mb-1">{t.language}</div>
                    <button 
                      className={cn("w-full flex items-center justify-between px-4 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors", lang === 'vi' && "text-primary font-medium")}
                      onClick={() => { setLang('vi'); setShowLangMenu(false); }}
                    >
                      <div className="flex items-center gap-3"><span className="text-base leading-none">🇻🇳</span> <span>{t.vietnamese}</span></div>
                      {lang === 'vi' && <Check size={14} />}
                    </button>
                    <button 
                      className={cn("w-full flex items-center justify-between px-4 py-2 text-sm hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors", lang === 'en' && "text-primary font-medium")}
                      onClick={() => { setLang('en'); setShowLangMenu(false); }}
                    >
                      <div className="flex items-center gap-3"><span className="text-base leading-none">🇬🇧</span> <span>{t.english}</span></div>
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
                onClick={() => { toggleMenu('notif'); setShowNotif(!showNotif); }}
                title={t.notifications}
              >
                <Bell size={18} />
                <span className="absolute top-2 right-2 w-2 h-2 rounded-full bg-danger ring-2 ring-background"></span>
              </button>
              <AnimatePresence>
                {showNotif && (
                  <motion.div 
                    initial={{ opacity: 0, y: 10, scale: 0.95 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 10, scale: 0.95 }}
                    className="absolute right-0 mt-2 w-80 glass-card rounded-xl shadow-lg border border-border/50 py-2 z-50 origin-top-right"
                  >
                    <div className="px-4 py-3 border-b border-border/50 text-sm font-bold">{t.notifTitle}</div>
                    <div className="max-h-[300px] overflow-y-auto custom-scrollbar">
                      {[
                        { text: t.notif1, time: t.notif1time },
                        { text: t.notif2, time: t.notif2time },
                        { text: t.notif3, time: t.notif3time }
                      ].map((n, i) => (
                        <div key={i} className="px-4 py-3 border-b border-border/50 last:border-0 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors cursor-pointer">
                          <div className="text-sm font-medium">{n.text}</div>
                          <div className="text-xs text-muted-foreground mt-1">{n.time}</div>
                        </div>
                      ))}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-8 custom-scrollbar">
          <Outlet context={{ lang, t }} />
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
