import React, { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { saveAuthSession as persistAuthSession } from '../lib/authSession.js';
import { User, Lock, Mail, Loader2, ArrowRight, Sun, Moon, Monitor, Sprout, KeyRound, X, AlertCircle, CheckCircle2, Eye, EyeOff, ArrowLeft } from 'lucide-react';
import { motion, AnimatePresence, useReducedMotion } from 'framer-motion';
import { toast, Toaster } from 'react-hot-toast';
import { useTheme } from '../context/ThemeContext';
import api from '../lib/api';
import LoginForm from './LoginForm';
import './Login.css';

const CONFIGURED_GOOGLE_CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim();
const DEMO_ENABLED = import.meta.env.DEV || import.meta.env.VITE_ENABLE_DEMO_LOGIN === 'true';

// Only map known HTTP categories; never expose backend details or stack traces.
const authErrorMessage = (err, fallback = 'Không thể hoàn tất yêu cầu. Vui lòng thử lại.') => {
  const status = err.response?.status;
  if (status >= 500) return 'Dịch vụ đăng nhập tạm thời không sẵn sàng. Vui lòng thử lại sau.';
  if (status === 429) return 'Bạn đã thử quá nhiều lần. Vui lòng chờ rồi thử lại.';
  if (status === 401 || status === 403) return 'Thông tin đăng nhập không hợp lệ hoặc tài khoản không được phép truy cập.';
  if (!status && (err.code === 'ERR_NETWORK' || err.message === 'Network Error')) return 'Không thể kết nối máy chủ. Vui lòng kiểm tra kết nối mạng và thử lại.';
  if (err.code === 'ECONNABORTED' || err.code === 'ETIMEDOUT') return 'Máy chủ phản hồi quá lâu. Vui lòng thử lại.';
  if (status === 400 || status === 422) return fallback;
  return fallback;
};

export default function Login() {
  const [isLogin, setIsLogin] = useState(true);
  const reduceMotion = useReducedMotion();
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [error, setError] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [googleReady, setGoogleReady] = useState(false);
  const [googleConfigLoading, setGoogleConfigLoading] = useState(true);
  const requestInFlight = useRef(false);
  const recoveryInFlight = useRef(false);
  const googleExchangeInFlight = useRef(false);
  const dialogRef = useRef(null);
  const [googleClientId, setGoogleClientId] = useState(CONFIGURED_GOOGLE_CLIENT_ID);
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

  // Backend is authoritative when it returns enabled:false. Env config is used
  // only when the config endpoint is unavailable.
  useEffect(() => {
    let active = true;
    api.get('/auth/google-config').then(res => {
      if (active) setGoogleClientId(res?.enabled === false ? '' : (res?.client_id || '').trim());
    }).catch(() => {}).finally(() => { if (active) setGoogleConfigLoading(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!googleClientId || googleConfigLoading) return;
    const ready = () => setGoogleReady(!!window.google?.accounts?.oauth2);
    let script = document.getElementById('google-gsi-script');
    if (!script) {
      script = document.createElement('script');
      script.id = 'google-gsi-script';
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      document.body.appendChild(script);
    }
    script.addEventListener('load', ready);
    ready();
    return () => script.removeEventListener('load', ready);
  }, [googleClientId, googleConfigLoading]);

  useEffect(() => {
    if (!showForgotModal) return;
    const previous = document.activeElement;
    dialogRef.current?.querySelector('input')?.focus();
    const onKey = e => {
      if (e.key === 'Escape' && !recoveryInFlight.current) setShowForgotModal(false);
      if (e.key !== 'Tab') return;
      const nodes = [...dialogRef.current.querySelectorAll('button:not(:disabled),input:not(:disabled),[tabindex="0"]')];
      const first = nodes[0], last = nodes[nodes.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); }
    };
    document.addEventListener('keydown', onKey);
    return () => { document.removeEventListener('keydown', onKey); previous?.focus(); };
  }, [showForgotModal]);

  useEffect(() => {
    if (showForgotModal && forgotStep === 2) otpInputRefs.current[0]?.focus();
  }, [showForgotModal, forgotStep]);

  const handleInputChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  /**
   * Lưu phiên đăng nhập vào localStorage (nếu tick Remember me) hoặc sessionStorage
   */
  const saveAuthSession = (tokenData, userData) => {
    persistAuthSession(tokenData, userData, rememberMe);
  };

  const performLogin = async (username, password) => {
    if (requestInFlight.current) return;
    requestInFlight.current = true;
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
      setError(authErrorMessage(err, 'Không thể đăng nhập. Vui lòng kiểm tra thông tin và thử lại.'));
    } finally {
      requestInFlight.current = false;
      setLoading(false);
    }
  };

  /**
   * Xử lý xác thực token Google gửi về backend
   */
  const handleGoogleCredentialSuccess = async (credentialStr) => {
    if (googleExchangeInFlight.current) return;
    googleExchangeInFlight.current = true;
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
      const msg = authErrorMessage(err, 'Đăng nhập Google thất bại. Vui lòng thử lại.');
      setError(msg);
      toast.error(msg);
    } finally {
      googleExchangeInFlight.current = false;
      requestInFlight.current = false;
      setGoogleLoading(false);
    }
  };

  /**
   * Kích hoạt Google SSO Popup (hỗ trợ Google Identity Services OAuth2 TokenClient & ID Token)
   */
  const handleGoogleSignInClick = () => {
    if (requestInFlight.current || !googleClientId) return;
    if (!window.google?.accounts?.oauth2) {
      setError('Dịch vụ Google chưa sẵn sàng. Vui lòng thử lại.');
      return;
    }

    requestInFlight.current = true;
    setGoogleLoading(true);
    setError('');
    const finishGoogle = message => { requestInFlight.current = false; setGoogleLoading(false); setError(message); };
    try {
      const tokenClient = window.google.accounts.oauth2.initTokenClient({
        client_id: googleClientId,
        scope: 'openid email profile',
        callback: async (tokenResponse) => {
          if (tokenResponse && tokenResponse.access_token) {
            await handleGoogleCredentialSuccess(tokenResponse.access_token);
          } else {
            finishGoogle('Đăng nhập Google đã bị hủy hoặc thất bại.');
          }
        },
        error_callback: () => {
          finishGoogle('Không thể mở cửa sổ đăng nhập Google. Vui lòng thử lại.');
        }
      });
      tokenClient.requestAccessToken({ prompt: 'select_account' });
    } catch (err) {
      finishGoogle('Không thể khởi tạo đăng nhập Google. Vui lòng thử lại.');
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
    if (recoveryInFlight.current) return;
    setForgotError('');

    if (!forgotUsername.trim() || !forgotEmail.trim()) {
      setForgotError('Vui lòng nhập đầy đủ Tên tài khoản và Email.');
      return;
    }

    recoveryInFlight.current = true;
    setForgotLoading(true);
    try {
      const res = await api.post('/auth/forgot-password', {
        username: forgotUsername.trim(),
        email: forgotEmail.trim()
      });
      toast.success(res?.message || 'Mã xác thực OTP đã được gửi tới email của bạn.');
      setForgotStep(2);
    } catch (err) {
      setForgotError(authErrorMessage(err, 'Không thể gửi mã. Vui lòng kiểm tra tên tài khoản và email.'));
    } finally {
      recoveryInFlight.current = false;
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
    if (recoveryInFlight.current) return;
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

    recoveryInFlight.current = true;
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
      setForgotError(authErrorMessage(err, 'Mã OTP không chính xác hoặc đã hết hạn.'));
    } finally {
      recoveryInFlight.current = false;
      setForgotLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (requestInFlight.current) return;
    if (!formData.identifier.trim() || !formData.password) { setError('Vui lòng nhập tên đăng nhập hoặc email và mật khẩu.'); return; }
    if (isLogin) {
      await performLogin(formData.identifier.trim(), formData.password);
    } else {
      requestInFlight.current = true;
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
        setError(authErrorMessage(err, 'Không thể đăng ký. Vui lòng kiểm tra thông tin và thử lại.'));
      } finally {
        requestInFlight.current = false;
        setLoading(false);
      }
    }
  };

  return (
    <main className="agri-public agri-auth enterprise-login w-full relative">
      <Toaster position="top-center" reverseOrder={false} />

      <aside className="login-story" aria-label="Giới thiệu Smart Farm AIoT">
        <a className="login-brand" href="/"><Sprout aria-hidden="true" /><span>SATY Smart Farm<small>SMART FARM AIoT</small></span></a>
        <div className="login-story-body">
          <p className="login-eyebrow">KẾT NỐI DỮ LIỆU. CHỦ ĐỘNG CANH TÁC.</p>
          <h2>Nông trại trong tầm tay. Quyết định có căn cứ.</h2>
          <p>Quản lý nông trại, theo dõi dữ liệu IoT và làm việc cùng trợ lý AI trong một không gian.</p>
          <svg className="login-field-drawing" viewBox="0 0 440 235" fill="none" aria-hidden="true">
            <g stroke="currentColor" strokeWidth="1.2" strokeLinecap="round" strokeLinejoin="round">
              <path opacity=".18" d="M20 150 220 40 420 150 220 230Z M20 175 220 65 420 175 M70 178l200-110 M120 205 320 95 M170 230l200-110" />
              <path opacity=".5" d="m55 149 165-91 165 91-165 91Z M83 148l137-75 137 75-137 75Z M110 148l110-60 110 60-110 60Z M137 148l83-45 83 45-83 45Z" />
              <path d="M220 155v-37m0 16c-22 0-29-12-29-24 19 0 29 8 29 24Zm0-9c0-17 10-27 28-27 0 17-9 27-28 27Z" />
              <path opacity=".45" d="M107 137v-37m-5 0h10m-8-5h6 M333 138v-37m-5 0h10m-8-5h6" />
              <circle cx="107" cy="89" r="4"/><circle cx="333" cy="89" r="4"/>
              <path opacity=".45" strokeDasharray="3 5" d="M107 79V61h113V36 M333 79V61H220" />
              <rect x="204" y="8" width="32" height="26" rx="6"/><path d="m213 21 5 5 10-10" />
            </g>
          </svg>
        </div>
        <p className="login-story-footer">Smart Farm AIoT<span>Dữ liệu là căn cứ cho quyết định.</span></p>
      </aside>
      <div className="login-theme" role="group" aria-label="Giao diện">
        {[[ 'light', Sun, 'Giao diện sáng' ],[ 'system', Monitor, 'Theo hệ thống' ],[ 'dark', Moon, 'Giao diện tối' ]].map(([value, Icon, label]) => <button key={value} type="button" title={label} aria-label={label} aria-pressed={theme === value} onClick={() => setTheme(value)}><Icon size={15} /></button>)}
      </div>
      <LoginForm {...{ isLogin, setIsLogin, formData, handleInputChange, handleSubmit, loading, googleLoading, error, setError, rememberMe, setRememberMe, showPassword, setShowPassword, openForgotPasswordModal, googleClientId, googleReady, googleConfigLoading, handleGoogleSignInClick, performLogin }} demoEnabled={DEMO_ENABLED} />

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
              initial={reduceMotion ? false : { opacity: 0, scale: 0.94, y: 12 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={reduceMotion ? { opacity: 0 } : { opacity: 0, scale: 0.94, y: 12 }}
              transition={{ duration: reduceMotion ? 0 : 0.2 }}
              onClick={(e) => e.stopPropagation()}
              className="agri-auth-dialog relative w-full max-w-[360px] p-6 rounded-2xl border shadow-2xl"
              ref={dialogRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby="forgot-password-title"
            >
              <button
                type="button"
                disabled={forgotLoading}
                aria-label="Đóng khôi phục mật khẩu"
                onClick={() => setShowForgotModal(false)}
                className="absolute top-4 right-4 w-7 h-7 rounded-full bg-white/5 hover:bg-white/15 flex items-center justify-center text-slate-400 hover:text-white transition-colors"
              >
                <X size={15} />
              </button>

              <div className="mb-4">
                <div className="w-10 h-10 rounded-xl bg-emerald-500/15 border border-emerald-500/25 flex items-center justify-center text-emerald-400 mb-2.5">
                  <KeyRound size={18} />
                </div>
                <h3 id="forgot-password-title" className="text-lg font-bold text-white">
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
                    <span role="alert">{forgotError}</span>
                  </motion.div>
                )}
              </AnimatePresence>

              {forgotStep === 1 ? (
                <form onSubmit={handleRequestOtp} className="space-y-3">
                  <div>
                    <label htmlFor="recovery-username" className="block text-[11px] font-semibold text-slate-300 mb-1">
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
                        id="recovery-username"
                        autoComplete="username"
                        value={forgotUsername}
                        onChange={(e) => setForgotUsername(e.target.value)}
                        className="w-full h-10 pl-9 pr-3.5 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                      />
                    </div>
                  </div>

                  <div>
                    <label htmlFor="recovery-email" className="block text-[11px] font-semibold text-slate-300 mb-1">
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
                        id="recovery-email"
                        autoComplete="email"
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
                          aria-label={`Chữ số OTP ${idx + 1}`}
                          autoComplete={idx === 0 ? "one-time-code" : "off"}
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

                  <label htmlFor="recovery-password" className="block text-xs">Mật khẩu mới</label>
                  {/* New Password */}
                  <div className="relative">
                    <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                      <Lock size={15} />
                    </div>
                    <input
                      type={showResetPassword ? 'text' : 'password'}
                      required
                      placeholder="Mật khẩu mới (tối thiểu 6 ký tự)"
                      id="recovery-password"
                      autoComplete="new-password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      className="w-full h-10 pl-9 pr-9 bg-slate-950/70 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 text-sm text-white placeholder:text-slate-500"
                    />
                    <button
                      type="button"
                      aria-label={showResetPassword ? "Ẩn mật khẩu mới" : "Hiện mật khẩu mới"}
                      onClick={() => setShowResetPassword(!showResetPassword)}
                      className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
                    >
                      {showResetPassword ? <EyeOff size={14} /> : <Eye size={14} />}
                    </button>
                  </div>

                  <label htmlFor="recovery-confirm" className="block text-xs">Xác nhận mật khẩu mới</label>
                  {/* Confirm New Password */}
                  <div className="relative">
                    <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                      <CheckCircle2 size={15} />
                    </div>
                    <input
                      type={showResetPassword ? 'text' : 'password'}
                      required
                      placeholder="Xác nhận mật khẩu mới"
                      id="recovery-confirm"
                      autoComplete="new-password"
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
    </main>
  );
}
