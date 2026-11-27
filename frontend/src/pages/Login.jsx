import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  User,
  Lock,
  Mail,
  Loader2,
  ArrowRight,
  Sun,
  Moon,
  Monitor,
  Thermometer,
  Droplets,
  Camera,
  Bot,
  Sparkles,
  Sprout,
  KeyRound,
  ShieldCheck,
  X,
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  ArrowLeft
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { toast, Toaster } from 'react-hot-toast';
import { cn } from '../lib/utils';
import { useTheme } from '../context/ThemeContext';
import api from '../lib/api';

const FALLBACK_GOOGLE_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_CLIENT_ID ||
  '231958306399-2iifp0c63vdc0bjt16hjsjptv72ve4oc.apps.googleusercontent.com';

// Background Floating Widgets
const FloatingWidgets = () => {
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none select-none z-0">
      <div className="absolute inset-0 bg-slate-950" />
      <div className="absolute inset-0 opacity-40 bg-slate-900" />

      {/* Widget 1: Temp & Humidity (Top Left) */}
      <motion.div
        animate={{ y: [0, -15, 0] }}
        transition={{ duration: 6, repeat: Infinity, ease: 'easeInOut' }}
        className="absolute top-[15%] left-[10%] w-64 glass-card p-4 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center gap-3 mb-4">
          <div className="p-2 bg-emerald-500/20 rounded-lg text-emerald-400">
            <Thermometer size={20} />
          </div>
          <div>
            <div className="text-xs text-slate-400 font-medium">Zone A Temp</div>
            <div className="text-2xl font-bold text-white">24.8°C</div>
          </div>
        </div>
        <div className="h-10 w-full flex items-end gap-1 opacity-50">
          {[40, 50, 45, 60, 55, 70, 65, 80].map((h, i) => (
            <motion.div
              key={i}
              animate={{ height: [`${h}%`, `${h + (Math.random() * 20 - 10)}%`, `${h}%`] }}
              transition={{ duration: 3 + Math.random() * 2, repeat: Infinity }}
              className="flex-1 bg-emerald-500 rounded-t-sm"
            />
          ))}
        </div>
      </motion.div>

      {/* Widget 2: AI Agent Log (Bottom Left) */}
      <motion.div
        animate={{ y: [0, 15, 0] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut', delay: 1 }}
        className="absolute bottom-[20%] left-[15%] w-72 glass-card p-5 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center gap-3 mb-4">
          <div className="relative">
            <div className="p-2 bg-blue-500/20 rounded-lg text-blue-400">
              <Bot size={20} />
            </div>
            <span className="absolute -top-1 -right-1 w-2 h-2 bg-blue-400 rounded-full motion-safe:animate-ping" />
          </div>
          <div>
            <div className="text-sm font-bold text-white flex items-center gap-2">
              Farm AI Agent <Sparkles size={12} className="text-blue-400" />
            </div>
            <div className="text-xs text-blue-400 motion-safe:animate-pulse">Processing telemetry…</div>
          </div>
        </div>
        <div className="space-y-2 text-xs font-mono text-slate-300">
          <div className="flex items-center gap-2"><span className="text-emerald-400">✓</span> Visual scan completed</div>
          <div className="flex items-center gap-2"><span className="text-emerald-400">✓</span> Irrigation optimized</div>
          <div className="flex items-center gap-2 opacity-50">⟳ Calculating yield prediction…</div>
        </div>
      </motion.div>

      {/* Widget 3: Soil Moisture (Top Right) */}
      <motion.div
        animate={{ y: [0, -20, 0] }}
        transition={{ duration: 5, repeat: Infinity, ease: 'easeInOut', delay: 0.5 }}
        className="absolute top-[25%] right-[12%] w-56 glass-card p-5 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex justify-between items-start mb-4">
          <div className="p-2 bg-cyan-500/20 rounded-lg text-cyan-400">
            <Droplets size={20} />
          </div>
          <div className="px-2 py-1 bg-cyan-500/20 text-cyan-400 text-[10px] font-medium rounded-md">Normal</div>
        </div>
        <div className="text-xs text-slate-400 font-medium mb-1">Soil Moisture</div>
        <div className="text-3xl font-bold text-white mb-2">56%</div>
        <div className="w-full bg-slate-800 rounded-full h-1.5">
          <div className="bg-cyan-400 h-1.5 rounded-full w-[56%]" />
        </div>
      </motion.div>

      {/* Widget 4: AI Camera Feed (Bottom Right) */}
      <motion.div
        animate={{ y: [0, 10, 0] }}
        transition={{ duration: 8, repeat: Infinity, ease: 'easeInOut', delay: 1.5 }}
        className="absolute bottom-[15%] right-[10%] w-80 glass-card p-3 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center justify-between mb-3 px-2 pt-1">
          <div className="flex items-center gap-2 text-sm font-bold text-white">
            <Camera size={16} className="text-amber-400" /> Cam 02 (Greenhouse)
          </div>
          <div className="flex items-center gap-1.5 text-[10px] font-bold text-amber-400 bg-amber-400/10 px-2 py-1 rounded-md">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" /> LIVE
          </div>
        </div>
        <div className="relative aspect-video rounded-xl bg-slate-800 overflow-hidden border border-white/5">
          <div className="absolute inset-0 bg-[url('https://images.unsplash.com/photo-1592982537447-6f296d9e18b8?q=80&w=600&auto=format&fit=crop')] bg-cover bg-center opacity-40 mix-blend-luminosity" />
          <motion.div
            animate={{ top: ['0%', '100%', '0%'] }}
            transition={{ duration: 4, ease: 'linear', repeat: Infinity }}
            className="absolute left-0 right-0 h-0.5 bg-amber-400 shadow-sm z-10"
          />
          <div className="absolute top-[20%] left-[30%] w-[25%] h-[40%] border border-emerald-500 bg-emerald-500/10 rounded-sm">
            <div className="absolute -top-4 left-0 bg-emerald-500 text-white text-[8px] font-bold px-1 py-0.5">Healthy 98%</div>
          </div>
        </div>
      </motion.div>

      {/* Abstract Glowing Orbs */}
      <motion.div
        animate={{ scale: [1, 1.2, 1], opacity: [0.1, 0.2, 0.1] }}
        transition={{ duration: 10, repeat: Infinity }}
        className="absolute top-1/4 left-1/4 w-[40vw] h-[40vw] bg-emerald-500/20 rounded-full blur-[120px] mix-blend-screen"
      />
      <motion.div
        animate={{ scale: [1, 1.3, 1], opacity: [0.1, 0.3, 0.1] }}
        transition={{ duration: 12, repeat: Infinity, delay: 2 }}
        className="absolute bottom-1/4 right-1/4 w-[50vw] h-[50vw] bg-blue-500/20 rounded-full blur-[150px] mix-blend-screen"
      />

      <div className="absolute inset-0 backdrop-blur-[8px] bg-slate-950/40" />
    </div>
  );
};

export default function Login() {
  const [isLogin, setIsLogin] = useState(true);
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [showDemoPopover, setShowDemoPopover] = useState(false);
  const [googleClientId, setGoogleClientId] = useState(FALLBACK_GOOGLE_CLIENT_ID);
  const { theme, setTheme } = useTheme();

  // Forgot Password Modal States
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotStep, setForgotStep] = useState(1); // 1: Username + Email, 2: OTP + New Password
  const [forgotUsername, setForgotUsername] = useState('');
  const [forgotEmail, setForgotEmail] = useState('');
  const [otpDigits, setOtpDigits] = useState(['', '', '', '', '', '']);
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showResetPassword, setShowResetPassword] = useState(false);
  const [forgotLoading, setForgotLoading] = useState(false);
  const [forgotError, setForgotError] = useState('');
  const otpInputRefs = useRef([]);

  const [formData, setFormData] = useState({
    identifier: '',
    username: '',
    password: '',
    full_name: '',
    farm_name: 'SATY Smart Farm',
    farm_location: ''
  });

  const navigate = useNavigate();

  // Load Google Client ID & Google Identity Services script
  useEffect(() => {
    api.get('/auth/google-config')
      .then((res) => {
        if (res?.client_id) {
          setGoogleClientId(res.client_id);
        }
      })
      .catch(() => {});

    if (!document.getElementById('google-gsi-script')) {
      const script = document.createElement('script');
      script.id = 'google-gsi-script';
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      document.body.appendChild(script);
    }
  }, []);

  const handleInputChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  /**
   * Lưu phiên đăng nhập vào localStorage (nếu tick Remember me) hoặc sessionStorage
   */
  const saveAuthSession = (tokenData, userData) => {
    const primaryStorage = rememberMe ? localStorage : sessionStorage;
    const secondaryStorage = rememberMe ? sessionStorage : localStorage;

    primaryStorage.setItem('accessToken', tokenData.access_token);
    primaryStorage.setItem('refreshToken', tokenData.refresh_token);

    if (userData) {
      primaryStorage.setItem('username', userData.username);
      primaryStorage.setItem('userRole', userData.role);
      if (userData.farm_id) {
        primaryStorage.setItem('farmId', userData.farm_id);
      }
    }

    secondaryStorage.removeItem('accessToken');
    secondaryStorage.removeItem('refreshToken');
    secondaryStorage.removeItem('username');
    secondaryStorage.removeItem('userRole');
    secondaryStorage.removeItem('farmId');
  };

  const performLogin = async (username, password) => {
    setLoading(true);
    setError('');

    try {
      localStorage.removeItem('farmId');
      sessionStorage.removeItem('farmId');

      const data = await api.post('/auth/login', {
        username,
        password
      });

      const tokenPayload = data?.data || data;
      let user = tokenPayload?.user;
      if (!user) {
        try {
          const userProfile = await api.get('/auth/me');
          user = userProfile?.data || userProfile;
        } catch {
          user = { username, role: 'FARMER' };
        }
      }

      saveAuthSession(tokenPayload, user);
      navigate('/app/dashboard');
    } catch (err) {
      setError(err.message || 'Tài khoản hoặc mật khẩu không chính xác');
    } finally {
      setLoading(false);
    }
  };

  /**
   * Đăng nhập chế độ Demo (Viewer): Ưu tiên viewer, fallback farmer
   */
  const handleDemoLogin = async () => {
    setLoading(true);
    setError('');

    try {
      const data = await api.post('/auth/login', {
        username: 'viewer',
        password: 'Password123!'
      });
      const tokenPayload = data?.data || data;
      const user = tokenPayload?.user || { username: 'viewer', role: 'VIEWER' };
      saveAuthSession(tokenPayload, user);
      navigate('/app/dashboard');
    } catch {
      try {
        const fallbackData = await api.post('/auth/login', {
          username: 'farmer',
          password: 'Password123!'
        });
        const tokenPayload = fallbackData?.data || fallbackData;
        const user = tokenPayload?.user || { username: 'farmer', role: 'FARMER' };
        saveAuthSession(tokenPayload, user);
        navigate('/app/dashboard');
      } catch (fallbackErr) {
        setError(fallbackErr.message || 'Không thể đăng nhập tài khoản Demo');
      }
    } finally {
      setLoading(false);
    }
  };

  /**
   * Xử lý xác thực token Google gửi về backend
   */
  const handleGoogleCredentialSuccess = async (credentialStr) => {
    setGoogleLoading(true);
    setError('');
    try {
      const res = await api.post('/auth/google-login', {
        credential: credentialStr
      });
      const tokenPayload = res?.data || res;
      const user = tokenPayload?.user;
      saveAuthSession(tokenPayload, user);
      toast.success(`Xin chào ${user?.full_name || user?.username || 'bạn'}!`);
      navigate('/app/dashboard');
    } catch (err) {
      const msg = err.message || 'Đăng nhập Google thất bại';
      setError(msg);
      toast.error(msg);
    } finally {
      setGoogleLoading(false);
    }
  };

  /**
   * Kích hoạt Google SSO Popup (hỗ trợ Google Identity Services OAuth2 TokenClient & ID Token)
   */
  const handleGoogleSignInClick = () => {
    if (!window.google || !window.google.accounts) {
      toast.error('Đang tải dịch vụ Google Sign-In, vui lòng thử lại sau giây lát.');
      return;
    }

    try {
      const tokenClient = window.google.accounts.oauth2.initTokenClient({
        client_id: googleClientId,
        scope: 'openid email profile',
        callback: async (tokenResponse) => {
          if (tokenResponse && tokenResponse.access_token) {
            await handleGoogleCredentialSuccess(tokenResponse.access_token);
          } else if (tokenResponse && tokenResponse.error) {
            toast.error('Đăng nhập Google đã bị hủy hoặc thất bại.');
          }
        },
        error_callback: () => {
          toast.error('Không thể mở cửa sổ đăng nhập Google.');
        }
      });
      tokenClient.requestAccessToken({ prompt: 'select_account' });
    } catch (err) {
      toast.error('Không thể khởi tạo Google SSO.');
    }
  };

  // ── Forgot Password Modal Handlers ──────────────────────────────────────

  const openForgotPasswordModal = () => {
    setForgotUsername(formData.identifier && !formData.identifier.includes('@') ? formData.identifier : '');
    setForgotEmail(formData.identifier && formData.identifier.includes('@') ? formData.identifier : '');
    setOtpDigits(['', '', '', '', '', '']);
    setNewPassword('');
    setConfirmPassword('');
    setForgotError('');
    setForgotStep(1);
    setShowForgotModal(true);
  };

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setForgotError('');

    if (!forgotUsername.trim() || !forgotEmail.trim()) {
      setForgotError('Vui lòng nhập đầy đủ Tên tài khoản và Email.');
      return;
    }

    setForgotLoading(true);
    try {
      const res = await api.post('/auth/forgot-password', {
        username: forgotUsername.trim(),
        email: forgotEmail.trim()
      });
      toast.success(res?.message || 'Mã xác thực OTP đã được gửi tới email của bạn.');
      setForgotStep(2);
      setTimeout(() => {
        otpInputRefs.current[0]?.focus();
      }, 150);
    } catch (err) {
      setForgotError(err.message || 'Tên tài khoản hoặc email không chính xác, vui lòng kiểm tra lại.');
    } finally {
      setForgotLoading(false);
    }
  };

  const handleOtpDigitChange = (index, value) => {
    const cleaned = value.replace(/\D/g, '');
    if (!cleaned) {
      const next = [...otpDigits];
      next[index] = '';
      setOtpDigits(next);
      return;
    }

    // Nếu người dùng dán nhiều số cùng lúc
    if (cleaned.length > 1) {
      const chars = cleaned.slice(0, 6).split('');
      const next = [...otpDigits];
      chars.forEach((ch, idx) => {
        if (index + idx < 6) next[index + idx] = ch;
      });
      setOtpDigits(next);
      const focusIdx = Math.min(index + chars.length, 5);
      otpInputRefs.current[focusIdx]?.focus();
      return;
    }

    const next = [...otpDigits];
    next[index] = cleaned[0];
    setOtpDigits(next);

    if (index < 5) {
      otpInputRefs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index, e) => {
    if (e.key === 'Backspace' && !otpDigits[index] && index > 0) {
      otpInputRefs.current[index - 1]?.focus();
    }
  };

  const handleOtpPaste = (e) => {
    e.preventDefault();
    const pasted = (e.clipboardData.getData('text') || '').replace(/\D/g, '').slice(0, 6);
    if (!pasted) return;
    const next = ['', '', '', '', '', ''];
    pasted.split('').forEach((ch, i) => {
      next[i] = ch;
    });
    setOtpDigits(next);
    otpInputRefs.current[Math.min(pasted.length, 5)]?.focus();
  };

  const handleVerifyAndResetPassword = async (e) => {
    e.preventDefault();
    setForgotError('');

    const otpCode = otpDigits.join('');
    if (otpCode.length !== 6) {
      setForgotError('Vui lòng nhập đủ 6 chữ số OTP.');
      return;
    }

    if (newPassword.length < 6) {
      setForgotError('Mật khẩu mới phải có ít nhất 6 ký tự.');
      return;
    }

    if (newPassword !== confirmPassword) {
      setForgotError('Mật khẩu xác nhận không khớp.');
      return;
    }

    setForgotLoading(true);
    try {
      // 1. Xác thực mã OTP
      const verifyRes = await api.post('/auth/verify-reset-otp', {
        username: forgotUsername.trim(),
        otp: otpCode
      });

      const resetToken = verifyRes?.reset_token || verifyRes?.data?.reset_token;

      // 2. Đặt lại mật khẩu mới
      const resetRes = await api.post('/auth/reset-password', {
        reset_token: resetToken,
        username: forgotUsername.trim(),
        otp: otpCode,
        new_password: newPassword
      });

      toast.success(resetRes?.message || 'Đặt lại mật khẩu thành công!');
      setShowForgotModal(false);
      setFormData((prev) => ({
        ...prev,
        identifier: forgotUsername.trim(),
        password: ''
      }));
      setError('Đặt lại mật khẩu thành công! Vui lòng đăng nhập bằng mật khẩu mới.');
    } catch (err) {
      setForgotError(err.message || 'Mã OTP không chính xác hoặc đã hết hạn.');
    } finally {
      setForgotLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isLogin) {
      await performLogin(formData.identifier, formData.password);
    } else {
      setLoading(true);
      setError('');
      try {
        await api.post('/auth/register', {
          email: formData.identifier.includes('@') ? formData.identifier : `${formData.identifier}@smartfarm.com`,
          username: formData.username || formData.identifier.split('@')[0],
          password: formData.password,
          full_name: formData.full_name || 'New User',
          role: 'FARMER',
        });

        setIsLogin(true);
        setError('Đăng ký thành công! Hãy đăng nhập lại.');
      } catch (err) {
        setError(err.message || 'Lỗi đăng ký tài khoản');
      } finally {
        setLoading(false);
      }
    }
  };

  return (
    <div className="min-h-screen w-full flex items-center justify-center bg-slate-950 font-inter relative overflow-hidden text-slate-100 p-4">
      <Toaster position="top-center" reverseOrder={false} />

      {/* Background Layer */}
      <FloatingWidgets />

      {/* Theme Toggle Top Right */}
      <div className="absolute top-5 right-5 z-40 flex bg-white/5 backdrop-blur-xl border border-white/10 rounded-full p-1 shadow-lg">
        <button
          onClick={() => setTheme('light')}
          title="Light theme"
          className={cn('p-1.5 rounded-full transition-colors', theme === 'light' ? 'bg-white/20 shadow-sm text-white' : 'text-slate-400 hover:text-white')}
        >
          <Sun size={15} />
        </button>
        <button
          onClick={() => setTheme('system')}
          title="System theme"
          className={cn('p-1.5 rounded-full transition-colors', theme === 'system' ? 'bg-white/20 shadow-sm text-white' : 'text-slate-400 hover:text-white')}
        >
          <Monitor size={15} />
        </button>
        <button
          onClick={() => setTheme('dark')}
          title="Dark theme"
          className={cn('p-1.5 rounded-full transition-colors', theme === 'dark' ? 'bg-white/20 shadow-sm text-white' : 'text-slate-400 hover:text-white')}
        >
          <Moon size={15} />
        </button>
      </div>

      {/* Center Login Modal - Compact 360px & rounded-2xl */}
      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 15 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.4, ease: [0.23, 1, 0.32, 1] }}
        className="relative z-10 w-full max-w-[360px] p-6 bg-slate-900/70 dark:bg-slate-950/70 backdrop-blur-3xl border border-white/10 rounded-2xl shadow-2xl"
      >
        {/* Abstract Top Inner Glow */}
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[70%] h-[2px] bg-gradient-to-r from-transparent via-emerald-500/50 to-transparent rounded-t-full opacity-60" />

        {/* Floating Quick Demo Accounts Pill / Popover */}
        {isLogin && (
          <div
            className="absolute top-4 right-4 z-30"
            onMouseEnter={() => setShowDemoPopover(true)}
            onMouseLeave={() => setShowDemoPopover(false)}
          >
            <button
              type="button"
              title="Tài khoản mẫu hệ thống"
              onClick={() => setShowDemoPopover(!showDemoPopover)}
              className="w-8 h-8 rounded-full border border-white/10 bg-white/5 hover:bg-white/15 flex items-center justify-center text-slate-400 hover:text-white transition-all cursor-pointer shadow-sm"
            >
              <KeyRound size={15} />
            </button>

            <AnimatePresence>
              {showDemoPopover && (
                <motion.div
                  initial={{ opacity: 0, scale: 0.9, y: -4 }}
                  animate={{ opacity: 1, scale: 1, y: 0 }}
                  exit={{ opacity: 0, scale: 0.9, y: -4 }}
                  transition={{ duration: 0.15, ease: 'easeOut' }}
                  className="absolute right-0 top-9 w-44 p-2 rounded-xl bg-slate-900/95 backdrop-blur-2xl border border-white/15 shadow-2xl space-y-1.5 z-40"
                >
                  <div className="flex items-center justify-between px-1.5 pt-0.5">
                    <span className="text-[10px] uppercase font-bold text-slate-400 tracking-wider">
                      Tài khoản mẫu
                    </span>
                    <ShieldCheck size={11} className="text-emerald-400" />
                  </div>
                  <div className="space-y-1">
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        setShowDemoPopover(false);
                        performLogin('admin', 'Password123!');
                      }}
                      className="w-full py-1.5 px-2 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 text-xs font-semibold border border-emerald-500/20 transition-colors flex items-center justify-between text-left disabled:opacity-50"
                    >
                      <span>Admin</span>
                      <span className="text-[10px] text-emerald-400/70 font-normal">Quản trị</span>
                    </button>
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        setShowDemoPopover(false);
                        performLogin('manager', 'Password123!');
                      }}
                      className="w-full py-1.5 px-2 rounded-lg bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 text-xs font-semibold border border-blue-500/20 transition-colors flex items-center justify-between text-left disabled:opacity-50"
                    >
                      <span>Manager</span>
                      <span className="text-[10px] text-blue-400/70 font-normal">Quản lý</span>
                    </button>
                    <button
                      type="button"
                      disabled={loading}
                      onClick={() => {
                        setShowDemoPopover(false);
                        performLogin('farmer', 'Password123!');
                      }}
                      className="w-full py-1.5 px-2 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 text-xs font-semibold border border-amber-500/20 transition-colors flex items-center justify-between text-left disabled:opacity-50"
                    >
                      <span>Farmer</span>
                      <span className="text-[10px] text-amber-400/70 font-normal">Vận hành</span>
                    </button>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )}

        {/* Header: Compact Sprout Logo & Title */}
        <div className="text-center mb-4">
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: 1 }}
            transition={{ delay: 0.15, type: 'spring' }}
            className="w-11 h-11 mx-auto bg-gradient-to-br from-emerald-400 to-blue-500 rounded-xl flex items-center justify-center shadow-md shadow-emerald-500/20 mb-2.5"
          >
            <Sprout size={22} className="text-white" />
          </motion.div>
          <h2 className="text-xl font-bold tracking-tight text-white mb-0.5">
            {isLogin ? 'SATY Smart Farm' : 'Tham gia SATY Farm'}
          </h2>
          <p className="text-slate-400 text-xs font-normal">
            {isLogin ? 'Đăng nhập vào hệ thống điều hành thông minh' : 'Tạo tài khoản mới để bắt đầu'}
          </p>
        </div>

        {/* Error / Success Alert */}
        <AnimatePresence mode="wait">
          {error && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className={cn(
                'px-3 py-2 rounded-lg text-xs mb-3 font-medium border backdrop-blur-md',
                error.includes('thành công')
                  ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                  : 'bg-red-500/10 text-red-400 border-red-500/20'
              )}
            >
              {error}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Login Form */}
        <form onSubmit={handleSubmit} className="space-y-3">
          <AnimatePresence>
            {!isLogin && (
              <motion.div
                initial={{ opacity: 0, height: 0, marginBottom: 0 }}
                animate={{ opacity: 1, height: 'auto', marginBottom: 12 }}
                exit={{ opacity: 0, height: 0, marginBottom: 0 }}
                className="space-y-2.5"
              >
                <div className="relative">
                  <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                    <User size={16} />
                  </div>
                  <input
                    type="text"
                    name="full_name"
                    placeholder="Họ và tên"
                    required={!isLogin}
                    value={formData.full_name}
                    onChange={handleInputChange}
                    className="w-full h-10 pl-10 pr-3.5 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
                  />
                </div>
                <input
                  type="text"
                  name="farm_name"
                  placeholder="Tên trang trại"
                  required={!isLogin}
                  value={formData.farm_name}
                  onChange={handleInputChange}
                  className="w-full h-10 px-3.5 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
                />
                <input
                  type="text"
                  name="farm_location"
                  placeholder="Địa chỉ trang trại"
                  required={!isLogin}
                  value={formData.farm_location}
                  onChange={handleInputChange}
                  className="w-full h-10 px-3.5 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
                />
              </motion.div>
            )}
          </AnimatePresence>

          {/* Identifier Input */}
          <div className="relative">
            <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
              <User size={16} />
            </div>
            <input
              type="text"
              name="identifier"
              placeholder="Username or Email"
              required
              value={formData.identifier}
              onChange={handleInputChange}
              className="w-full h-10 pl-10 pr-3.5 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
            />
          </div>

          {/* Password Input */}
          <div className="relative">
            <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
              <Lock size={16} />
            </div>
            <input
              type="password"
              name="password"
              placeholder="Password"
              required
              value={formData.password}
              onChange={handleInputChange}
              className="w-full h-10 pl-10 pr-3.5 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
            />
          </div>

          {/* Remember Me & Forgot Password */}
          {isLogin && (
            <div className="flex items-center justify-between pt-0.5 text-xs">
              <label className="flex items-center gap-1.5 text-slate-400 cursor-pointer hover:text-slate-300 transition-colors select-none">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="rounded border-white/10 bg-slate-900/50 text-emerald-500 focus:ring-emerald-500/20 focus:ring-offset-0 focus:ring-offset-transparent w-3.5 h-3.5 cursor-pointer"
                />
                <span>Remember me</span>
              </label>
              <button
                type="button"
                onClick={openForgotPasswordModal}
                className="text-xs font-medium text-emerald-400 hover:text-emerald-300 transition-colors"
              >
                Forgot password?
              </button>
            </div>
          )}

          {/* Main Submit Button */}
          <button
            type="submit"
            disabled={loading || googleLoading}
            className="w-full h-10 bg-white text-slate-900 font-bold text-sm rounded-xl shadow-md hover:shadow-lg hover:bg-slate-100 transition-colors flex items-center justify-center gap-2 active:opacity-95 disabled:opacity-50"
          >
            {loading ? (
              <Loader2 size={16} className="motion-safe:animate-spin" />
            ) : (
              <>
                <span>{isLogin ? 'Sign In' : 'Create Account'}</span>
                <ArrowRight size={16} />
              </>
            )}
          </button>
        </form>

        {/* Google SSO & Demo Action Buttons */}
        {isLogin && (
          <div className="mt-3 space-y-2">
            <div className="flex items-center justify-between">
              <div className="h-px w-full bg-white/10" />
              <span className="px-3 text-[10px] font-semibold uppercase tracking-wider text-slate-500">Or</span>
              <div className="h-px w-full bg-white/10" />
            </div>

            <div className="grid grid-cols-1 gap-2">
              <button
                type="button"
                disabled={loading || googleLoading}
                onClick={handleGoogleSignInClick}
                className="w-full h-10 bg-slate-900/60 hover:bg-slate-800/80 border border-white/10 rounded-xl text-xs font-semibold text-white transition-colors flex items-center justify-center gap-2.5 active:opacity-95 disabled:opacity-50"
              >
                {googleLoading ? (
                  <Loader2 size={15} className="motion-safe:animate-spin" />
                ) : (
                  <>
                    <svg aria-hidden="true" viewBox="0 0 24 24" width="16" height="16" xmlns="http://www.w3.org/2000/svg">
                      <g transform="matrix(1, 0, 0, 1, 27.009001, -39.238998)">
                        <path fill="#4285F4" d="M -3.264 51.509 C -3.264 50.719 -3.334 49.969 -3.454 49.239 L -14.754 49.239 L -14.754 53.749 L -8.284 53.749 C -8.574 55.229 -9.424 56.479 -10.684 57.329 L -10.684 60.329 L -6.824 60.329 C -4.564 58.239 -3.264 55.159 -3.264 51.509 Z" />
                        <path fill="#34A853" d="M -14.754 63.239 C -11.514 63.239 -8.804 62.159 -6.824 60.329 L -10.684 57.329 C -11.764 58.049 -13.134 58.489 -14.754 58.489 C -17.884 58.489 -20.534 56.379 -21.484 53.529 L -25.464 53.529 L -25.464 56.619 C -23.494 60.539 -19.444 63.239 -14.754 63.239 Z" />
                        <path fill="#FBBC05" d="M -21.484 53.529 C -21.734 52.809 -21.864 52.039 -21.864 51.239 C -21.864 50.439 -21.724 49.669 -21.484 48.949 L -21.484 45.859 L -25.464 45.859 C -26.284 47.479 -26.754 49.299 -26.754 51.239 C -26.754 53.179 -26.284 54.999 -25.464 56.619 L -21.484 53.529 Z" />
                        <path fill="#EA4335" d="M -14.754 43.989 C -12.984 43.989 -11.404 44.599 -10.154 45.789 L -6.734 42.369 C -8.804 40.429 -11.514 39.239 -14.754 39.239 C -19.444 39.239 -23.494 41.939 -25.464 45.859 L -21.484 48.949 C -20.534 46.099 -17.884 43.989 -14.754 43.989 Z" />
                      </g>
                    </svg>
                    <span>Continue with Google</span>
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={loading || googleLoading}
                onClick={handleDemoLogin}
                className="w-full h-10 bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 border border-emerald-500/20 text-xs font-semibold rounded-xl transition-all flex items-center justify-center gap-2 active:opacity-95 disabled:opacity-50"
              >
                {loading ? (
                  <Loader2 size={15} className="motion-safe:animate-spin" />
                ) : (
                  <>
                    <Sparkles size={14} className="text-emerald-400" />
                    <span>Trải nghiệm Demo (Viewer)</span>
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Switch Sign in / Sign up */}
        <div className="mt-3.5 text-center text-xs font-medium">
          <span className="text-slate-400">
            {isLogin ? "Don't have an account? " : 'Already have an account? '}
          </span>
          <button
            type="button"
            onClick={() => {
              setIsLogin(!isLogin);
              setError('');
            }}
            className="text-white hover:text-emerald-400 font-semibold transition-colors"
          >
            {isLogin ? 'Sign up' : 'Sign in'}
          </button>
        </div>
      </motion.div>

      {/* ── Forgot Password Modal (2-Step OTP Flow) ───────────────────────── */}
      <AnimatePresence>
        {showForgotModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 backdrop-blur-md p-4"
            onClick={() => !forgotLoading && setShowForgotModal(false)}
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.94, y: 12 }}
              transition={{ duration: 0.2 }}
              onClick={(e) => e.stopPropagation()}
              className="relative w-full max-w-[360px] p-6 rounded-2xl bg-slate-900 border border-white/15 shadow-2xl text-slate-100"
            >
              <button
                type="button"
                disabled={forgotLoading}
                onClick={() => setShowForgotModal(false)}
                className="absolute top-4 right-4 w-7 h-7 rounded-full bg-white/5 hover:bg-white/15 flex items-center justify-center text-slate-400 hover:text-white transition-colors"
              >
                <X size={15} />
              </button>

              <div className="mb-4">
                <div className="w-10 h-10 rounded-xl bg-emerald-500/15 border border-emerald-500/25 flex items-center justify-center text-emerald-400 mb-2.5">
                  <KeyRound size={18} />
                </div>
                <h3 className="text-lg font-bold text-white">
                  {forgotStep === 1 ? 'Khôi phục mật khẩu' : 'Xác thực OTP & Đổi mật khẩu'}
                </h3>
                <p className="text-xs text-slate-400 mt-0.5 leading-relaxed">
                  {forgotStep === 1
                    ? 'Nhập đúng tên tài khoản và email đã đăng ký để nhận mã OTP 6 chữ số.'
                    : `Mã xác thực gồm 6 số đã được gửi tới ${forgotEmail}.`}
                </p>
              </div>

              <AnimatePresence mode="wait">
                {forgotError && (
                  <motion.div
                    initial={{ opacity: 0, height: 0 }}
                    animate={{ opacity: 1, height: 'auto' }}
                    exit={{ opacity: 0, height: 0 }}
                    className="mb-3 px-3 py-2 rounded-lg bg-red-500/10 border border-red-500/25 text-red-400 text-xs font-medium flex items-start gap-2"
                  >
                    <AlertCircle size={14} className="shrink-0 mt-0.5" />
                    <span>{forgotError}</span>
                  </motion.div>
                )}
              </AnimatePresence>

              {forgotStep === 1 ? (
                <form onSubmit={handleRequestOtp} className="space-y-3">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                      Tên tài khoản (Username)
                    </label>
                    <div className="relative">
                      <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                        <User size={15} />
                      </div>
                      <input
                        type="text"
                        required
                        placeholder="Ví dụ: admin, farmer..."
                        value={forgotUsername}
                        onChange={(e) => setForgotUsername(e.target.value)}
                        className="w-full h-10 pl-9 pr-3.5 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                      Email đăng ký
                    </label>
                    <div className="relative">
                      <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                        <Mail size={15} />
                      </div>
                      <input
                        type="email"
                        required
                        placeholder="Ví dụ: admin@smartfarm.com"
                        value={forgotEmail}
                        onChange={(e) => setForgotEmail(e.target.value)}
                        className="w-full h-10 pl-9 pr-3.5 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                      />
                    </div>
                  </div>

                  <button
                    type="submit"
                    disabled={forgotLoading}
                    className="w-full h-10 mt-1 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs rounded-xl transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    {forgotLoading ? (
                      <>
                        <Loader2 size={15} className="motion-safe:animate-spin" />
                        <span>Đang kiểm tra & gửi mã...</span>
                      </>
                    ) : (
                      <>
                        <span>Gửi mã xác thực</span>
                        <ArrowRight size={15} />
                      </>
                    )}
                  </button>
                </form>
              ) : (
                <form onSubmit={handleVerifyAndResetPassword} className="space-y-3">
                  {/* 6-digit OTP Boxes */}
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                      Mã xác thực OTP (6 chữ số)
                    </label>
                    <div className="grid grid-cols-6 gap-1.5" onPaste={handleOtpPaste}>
                      {otpDigits.map((digit, idx) => (
                        <input
                          key={idx}
                          ref={(el) => (otpInputRefs.current[idx] = el)}
                          type="text"
                          inputMode="numeric"
                          maxLength={6}
                          value={digit}
                          onChange={(e) => handleOtpDigitChange(idx, e.target.value)}
                          onKeyDown={(e) => handleOtpKeyDown(idx, e)}
                          className="w-full h-10 text-center font-mono text-base font-bold bg-slate-950/80 border border-white/15 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500 focus:border-emerald-500 text-emerald-400"
                        />
                      ))}
                    </div>
                  </div>

                  {/* New Password */}
                  <div className="relative">
                    <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                      <Lock size={15} />
                    </div>
                    <input
                      type={showResetPassword ? 'text' : 'password'}
                      required
                      placeholder="Mật khẩu mới (tối thiểu 6 ký tự)"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="w-full h-10 pl-9 pr-9 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                    />
                    <button
                      type="button"
                      onClick={() => setShowResetPassword(!showResetPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                    >
                      {showResetPassword ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  </div>

                  {/* Confirm New Password */}
                  <div className="relative">
                    <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                      <CheckCircle2 size={15} />
                    </div>
                    <input
                      type={showResetPassword ? 'text' : 'password'}
                      required
                      placeholder="Xác nhận mật khẩu mới"
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                      className="w-full h-10 pl-9 pr-3.5 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                    />
                  </div>

                  <button
                    type="submit"
                    disabled={forgotLoading}
                    className="w-full h-10 bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs rounded-xl transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
                  >
                    {forgotLoading ? (
                      <>
                        <Loader2 size={15} className="motion-safe:animate-spin" />
                        <span>Đang cập nhật mật khẩu...</span>
                      </>
                    ) : (
                      <span>Xác nhận đổi mật khẩu</span>
                    )}
                  </button>

                  <div className="flex items-center justify-between pt-1 text-[11px]">
                    <button
                      type="button"
                      disabled={forgotLoading}
                      onClick={() => {
                        setForgotError('');
                        setForgotStep(1);
                      }}
                      className="inline-flex items-center gap-1 text-slate-400 hover:text-white transition-colors"
                    >
                      <ArrowLeft size={12} />
                      <span>Đổi tài khoản / Email</span>
                    </button>
                    <button
                      type="button"
                      disabled={forgotLoading}
                      onClick={handleRequestOtp}
                      className="text-emerald-400 hover:text-emerald-300 font-medium transition-colors"
                    >
                      Gửi lại mã OTP
                    </button>
                  </div>
                </form>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
