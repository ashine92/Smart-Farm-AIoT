import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { User, Lock, Mail, Loader2, ArrowRight, Github, Sun, Moon, Monitor, Activity, Droplets, Thermometer, Zap, Camera, Bot, Sparkles } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { cn } from '../lib/utils';
import { useTheme } from '../context/ThemeContext';
import api from '../lib/api';

// Background Floating Widgets
const FloatingWidgets = () => {
  return (
    <div className="absolute inset-0 overflow-hidden pointer-events-none select-none z-0">
      {/* Animated Gradient Background */}
      <div className="absolute inset-0 bg-slate-950" />
      <motion.div
        animate={{
          backgroundPosition: ['0% 0%', '100% 100%', '0% 0%'],
        }}
        transition={{ duration: 20, ease: "linear", repeat: Infinity }}
        className="absolute inset-0 opacity-40 bg-[radial-gradient(circle_at_50%_50%,_rgba(16,185,129,0.15),_rgba(59,130,246,0.1)_50%,_transparent_100%)]"
        style={{ backgroundSize: '200% 200%' }}
      />

      {/* Widget 1: Temp & Humidity (Top Left) */}
      <motion.div
        animate={{ y: [0, -15, 0] }} transition={{ duration: 6, repeat: Infinity, ease: "easeInOut" }}
        className="absolute top-[15%] left-[10%] w-64 glass-card p-4 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center gap-3 mb-4">
          <div className="p-2 bg-emerald-500/20 rounded-lg text-emerald-400"><Thermometer size={20} /></div>
          <div>
            <div className="text-xs text-slate-400 font-medium uppercase tracking-wider">Zone A Temp</div>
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
        animate={{ y: [0, 15, 0] }} transition={{ duration: 7, repeat: Infinity, ease: "easeInOut", delay: 1 }}
        className="absolute bottom-[20%] left-[15%] w-72 glass-card p-5 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center gap-3 mb-4">
          <div className="relative">
            <div className="p-2 bg-blue-500/20 rounded-lg text-blue-400"><Bot size={20} /></div>
            <span className="absolute -top-1 -right-1 w-2 h-2 bg-blue-400 rounded-full animate-ping" />
          </div>
          <div>
            <div className="text-sm font-bold text-white flex items-center gap-2">Farm AI Agent <Sparkles size={12} className="text-blue-400" /></div>
            <div className="text-xs text-blue-400 animate-pulse">Processing telemetry...</div>
          </div>
        </div>
        <div className="space-y-2 text-xs font-mono text-slate-300">
          <div className="flex items-center gap-2"><span className="text-emerald-400">✓</span> Visual scan completed</div>
          <div className="flex items-center gap-2"><span className="text-emerald-400">✓</span> Irrigation optimized</div>
          <div className="flex items-center gap-2 opacity-50">⟳ Calculating yield prediction...</div>
        </div>
      </motion.div>

      {/* Widget 3: Soil Moisture (Top Right) */}
      <motion.div
        animate={{ y: [0, -20, 0] }} transition={{ duration: 5, repeat: Infinity, ease: "easeInOut", delay: 0.5 }}
        className="absolute top-[25%] right-[12%] w-56 glass-card p-5 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex justify-between items-start mb-4">
          <div className="p-2 bg-cyan-500/20 rounded-lg text-cyan-400"><Droplets size={20} /></div>
          <div className="px-2 py-1 bg-cyan-500/20 text-cyan-400 text-[10px] font-bold rounded-md uppercase">Normal</div>
        </div>
        <div className="text-xs text-slate-400 font-medium uppercase tracking-wider mb-1">Soil Moisture</div>
        <div className="text-3xl font-bold text-white mb-2">56%</div>
        <div className="w-full bg-slate-800 rounded-full h-1.5">
          <div className="bg-cyan-400 h-1.5 rounded-full w-[56%]" />
        </div>
      </motion.div>

      {/* Widget 4: AI Camera Feed (Bottom Right) */}
      <motion.div
        animate={{ y: [0, 10, 0] }} transition={{ duration: 8, repeat: Infinity, ease: "easeInOut", delay: 1.5 }}
        className="absolute bottom-[15%] right-[10%] w-80 glass-card p-3 border border-white/10 bg-slate-900/40 backdrop-blur-md rounded-2xl shadow-2xl hidden lg:block"
      >
        <div className="flex items-center justify-between mb-3 px-2 pt-1">
          <div className="flex items-center gap-2 text-sm font-bold text-white"><Camera size={16} className="text-amber-400" /> Cam 02 (Greenhouse)</div>
          <div className="flex items-center gap-1.5 text-[10px] font-bold text-amber-400 bg-amber-400/10 px-2 py-1 rounded-md"><span className="w-1.5 h-1.5 rounded-full bg-amber-400 animate-pulse" /> LIVE</div>
        </div>
        <div className="relative aspect-video rounded-xl bg-slate-800 overflow-hidden border border-white/5">
          {/* Mock Camera Image - slightly darkened/blurred */}
          <div className="absolute inset-0 bg-[url('https://images.unsplash.com/photo-1592982537447-6f296d9e18b8?q=80&w=600&auto=format&fit=crop')] bg-cover bg-center opacity-40 mix-blend-luminosity" />

          {/* AI Scanning Line Animation */}
          <motion.div
            animate={{ top: ['0%', '100%', '0%'] }}
            transition={{ duration: 4, ease: "linear", repeat: Infinity }}
            className="absolute left-0 right-0 h-0.5 bg-amber-400 shadow-[0_0_15px_rgba(251,191,36,1)] z-10"
          />

          {/* Fake Bounding Boxes */}
          <div className="absolute top-[20%] left-[30%] w-[25%] h-[40%] border border-emerald-500 bg-emerald-500/10 rounded-sm">
            <div className="absolute -top-4 left-0 bg-emerald-500 text-white text-[8px] font-bold px-1 py-0.5">Healthy 98%</div>
          </div>
        </div>
      </motion.div>

      {/* Abstract Glowing Orbs in the background */}
      <motion.div
        animate={{ scale: [1, 1.2, 1], opacity: [0.1, 0.2, 0.1] }} transition={{ duration: 10, repeat: Infinity }}
        className="absolute top-1/4 left-1/4 w-[40vw] h-[40vw] bg-emerald-500/20 rounded-full blur-[120px] mix-blend-screen"
      />
      <motion.div
        animate={{ scale: [1, 1.3, 1], opacity: [0.1, 0.3, 0.1] }} transition={{ duration: 12, repeat: Infinity, delay: 2 }}
        className="absolute bottom-1/4 right-1/4 w-[50vw] h-[50vw] bg-blue-500/20 rounded-full blur-[150px] mix-blend-screen"
      />

      {/* Heavy Blur Overlay to make the center focus pop */}
      <div className="absolute inset-0 backdrop-blur-[8px] bg-slate-950/40" />
    </div>
  );
};

export default function Login() {
  const [isLogin, setIsLogin] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const { theme, setTheme } = useTheme();

  const [formData, setFormData] = useState({
    identifier: '',
    username: '',
    password: '',
    full_name: '',
    farm_name: 'SATY Smart Farm',
    farm_location: ''
  });

  const navigate = useNavigate();

  const handleInputChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const performLogin = async (username, password) => {
    setLoading(true);
    setError('');

    try {
      localStorage.removeItem('farmId');
      const data = await api.post('/auth/login', {
        username,
        password
      });

      // Save tokens
      localStorage.setItem('accessToken', data.data.access_token);
      localStorage.setItem('refreshToken', data.data.refresh_token);

      // Save user info from embedded user object in token response
      if (data.data.user) {
        localStorage.setItem('username', data.data.user.username);
        localStorage.setItem('userRole', data.data.user.role);
        if (data.data.user.farm_id) {
          localStorage.setItem('farmId', data.data.user.farm_id);
        }
      } else {
        // Fallback: fetch user profile
        const userProfile = await api.get('/auth/me');
        if (userProfile.data) {
          localStorage.setItem('username', userProfile.data.username);
          localStorage.setItem('userRole', userProfile.data.role);
          if (userProfile.data.farm_id) {
            localStorage.setItem('farmId', userProfile.data.farm_id);
          }
        }
      }

      navigate('/app/dashboard');
    } catch (err) {
      setError(err.message || 'Tài khoản hoặc mật khẩu không chính xác');
    } finally {
      setLoading(false);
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
    <div className="min-h-screen w-full flex items-center justify-center bg-slate-950 font-inter relative overflow-hidden text-slate-100">

      {/* Background Layer */}
      <FloatingWidgets />

      {/* Theme Toggle Top Right */}
      <div className="absolute top-6 right-6 z-50 flex bg-white/5 backdrop-blur-xl border border-white/10 rounded-full p-1 shadow-lg">
        <button onClick={() => setTheme('light')} className={cn("p-2 rounded-full transition-all", theme === 'light' ? "bg-white/20 shadow-sm text-white" : "text-slate-400 hover:text-white")}>
          <Sun size={16} />
        </button>
        <button onClick={() => setTheme('system')} className={cn("p-2 rounded-full transition-all", theme === 'system' ? "bg-white/20 shadow-sm text-white" : "text-slate-400 hover:text-white")}>
          <Monitor size={16} />
        </button>
        <button onClick={() => setTheme('dark')} className={cn("p-2 rounded-full transition-all", theme === 'dark' ? "bg-white/20 shadow-sm text-white" : "text-slate-400 hover:text-white")}>
          <Moon size={16} />
        </button>
      </div>

      {/* Center Login Modal (Apple Vision / Arc Browser Style) */}
      <motion.div
        initial={{ opacity: 0, scale: 0.95, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.5, ease: [0.23, 1, 0.32, 1] }}
        className="relative z-10 w-full max-w-[420px] p-6 md:p-10 mx-4 bg-slate-900/60 dark:bg-slate-950/60 backdrop-blur-3xl border border-white/10 rounded-[32px] shadow-[0_0_80px_rgba(0,0,0,0.5)]"
      >
        {/* Abstract Inner Glow */}
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[80%] h-1 bg-gradient-to-r from-transparent via-emerald-500/50 to-transparent rounded-t-full opacity-50" />

        <div className="text-center mb-8">
          <motion.div
            initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.2, type: "spring" }}
            className="w-16 h-16 mx-auto bg-gradient-to-br from-emerald-400 to-blue-500 rounded-2xl flex items-center justify-center shadow-lg shadow-emerald-500/20 mb-6"
          >
            <span className="text-3xl filter drop-shadow-md">🌱</span>
          </motion.div>
          <h2 className="text-2xl font-bold tracking-tight text-white mb-2">
            {isLogin ? 'Welcome to SATY Smart Farm' : 'Join SATY Smart Farm'}
          </h2>
          <p className="text-slate-400 text-sm font-medium">
            {isLogin ? 'Sign in to access your intelligent dashboard' : 'Create an account to start automating your farm'}
          </p>
        </div>

        <AnimatePresence mode="wait">
          {error && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              className={cn(
                "px-4 py-3 rounded-xl text-sm mb-6 font-medium border backdrop-blur-md",
                error.includes('thành công')
                  ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                  : "bg-red-500/10 text-red-400 border-red-500/20"
              )}
            >
              {error}
            </motion.div>
          )}
        </AnimatePresence>

        <form onSubmit={handleSubmit} className="space-y-4">
          <AnimatePresence>
            {!isLogin && (
              <motion.div
                initial={{ opacity: 0, height: 0, marginBottom: 0 }}
                animate={{ opacity: 1, height: 'auto', marginBottom: 16 }}
                exit={{ opacity: 0, height: 0, marginBottom: 0 }}
                className="space-y-4"
              >
                <div className="relative">
                  <div className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">
                    <User size={18} />
                  </div>
                  <input
                    type="text" name="full_name" placeholder="Full Name" required={!isLogin}
                    value={formData.full_name} onChange={handleInputChange}
                    className="w-full h-12 pl-12 pr-4 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-all text-white placeholder:text-slate-500"
                  />
                </div>
                <input
                  type="text" name="farm_name" placeholder="Farm name" required={!isLogin}
                  value={formData.farm_name} onChange={handleInputChange}
                  className="w-full h-12 px-4 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-all text-white placeholder:text-slate-500"
                />
                <input
                  type="text" name="farm_location" placeholder="Farm address / location" required={!isLogin}
                  value={formData.farm_location} onChange={handleInputChange}
                  className="w-full h-12 px-4 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-all text-white placeholder:text-slate-500"
                />
              </motion.div>
            )}
          </AnimatePresence>

          <div className="relative">
            <div className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">
              <User size={18} />
            </div>
            <input
              type="text" name="identifier" placeholder="Username or Email" required
              value={formData.identifier} onChange={handleInputChange}
              className="w-full h-12 pl-12 pr-4 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-all text-white placeholder:text-slate-500"
            />
          </div>

          <div className="relative">
            <div className="absolute left-4 top-1/2 -translate-y-1/2 text-slate-400">
              <Lock size={18} />
            </div>
            <input
              type="password" name="password" placeholder="Password" required
              value={formData.password} onChange={handleInputChange}
              className="w-full h-12 pl-12 pr-4 bg-slate-900/50 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-all text-white placeholder:text-slate-500"
            />
          </div>

          {isLogin && (
            <div className="flex items-center justify-between pt-1">
              <label className="flex items-center gap-2 text-sm text-slate-400 cursor-pointer hover:text-slate-300 transition-colors">
                <input type="checkbox" className="rounded border-white/10 bg-slate-900/50 text-emerald-500 focus:ring-emerald-500/20 focus:ring-offset-0 focus:ring-offset-transparent" />
                Remember me
              </label>
              <a href="#" className="text-sm font-medium text-emerald-400 hover:text-emerald-300 transition-colors">
                Forgot password?
              </a>
            </div>
          )}

          <button
            type="submit" disabled={loading}
            className="w-full h-12 mt-6 bg-white text-slate-900 font-bold rounded-xl shadow-lg hover:shadow-xl hover:bg-slate-100 transition-all flex items-center justify-center gap-2 hover:scale-[1.02] active:scale-[0.98]"
          >
            {loading ? (
              <Loader2 size={18} className="animate-spin" />
            ) : (
              <>
                {isLogin ? 'Sign In' : 'Create Account'}
                <ArrowRight size={18} />
              </>
            )}
          </button>
        </form>

        <div className="mt-6 flex items-center justify-between">
          <div className="h-px w-full bg-white/10" />
          <span className="px-4 text-xs font-semibold text-slate-500 uppercase tracking-wider">Or</span>
          <div className="h-px w-full bg-white/10" />
        </div>

        <button className="mt-6 w-full h-12 bg-slate-900/50 hover:bg-slate-800 border border-white/10 rounded-xl font-medium text-white transition-all flex items-center justify-center gap-3 hover:scale-[1.02] active:scale-[0.98]">
          <svg viewBox="0 0 24 24" width="20" height="20" xmlns="http://www.w3.org/2000/svg">
            <g transform="matrix(1, 0, 0, 1, 27.009001, -39.238998)">
              <path fill="#4285F4" d="M -3.264 51.509 C -3.264 50.719 -3.334 49.969 -3.454 49.239 L -14.754 49.239 L -14.754 53.749 L -8.284 53.749 C -8.574 55.229 -9.424 56.479 -10.684 57.329 L -10.684 60.329 L -6.824 60.329 C -4.564 58.239 -3.264 55.159 -3.264 51.509 Z" />
              <path fill="#34A853" d="M -14.754 63.239 C -11.514 63.239 -8.804 62.159 -6.824 60.329 L -10.684 57.329 C -11.764 58.049 -13.134 58.489 -14.754 58.489 C -17.884 58.489 -20.534 56.379 -21.484 53.529 L -25.464 53.529 L -25.464 56.619 C -23.494 60.539 -19.444 63.239 -14.754 63.239 Z" />
              <path fill="#FBBC05" d="M -21.484 53.529 C -21.734 52.809 -21.864 52.039 -21.864 51.239 C -21.864 50.439 -21.724 49.669 -21.484 48.949 L -21.484 45.859 L -25.464 45.859 C -26.284 47.479 -26.754 49.299 -26.754 51.239 C -26.754 53.179 -26.284 54.999 -25.464 56.619 L -21.484 53.529 Z" />
              <path fill="#EA4335" d="M -14.754 43.989 C -12.984 43.989 -11.404 44.599 -10.154 45.789 L -6.734 42.369 C -8.804 40.429 -11.514 39.239 -14.754 39.239 C -19.444 39.239 -23.494 41.939 -25.464 45.859 L -21.484 48.949 C -20.534 46.099 -17.884 43.989 -14.754 43.989 Z" />
            </g>
          </svg>
          Continue with Google
        </button>

        {/* Quick Demo Accounts */}
        {isLogin && (
          <div className="mt-4 p-3 rounded-xl bg-slate-900/60 border border-white/10 text-xs">
            <div className="text-slate-400 font-medium mb-2">
              <span>Tài khoản mẫu hệ thống:</span>
            </div>
            <div className="grid grid-cols-3 gap-2">
              <button
                type="button"
                disabled={loading}
                onClick={() => performLogin('admin', 'Password123!')}
                className="py-1.5 px-2 rounded-lg bg-emerald-500/10 hover:bg-emerald-500/20 text-emerald-400 font-semibold border border-emerald-500/20 transition-all text-center disabled:opacity-50"
              >
                👑 Admin
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => performLogin('manager', 'Password123!')}
                className="py-1.5 px-2 rounded-lg bg-blue-500/10 hover:bg-blue-500/20 text-blue-400 font-semibold border border-blue-500/20 transition-all text-center disabled:opacity-50"
              >
                👔 Manager
              </button>
              <button
                type="button"
                disabled={loading}
                onClick={() => performLogin('farmer', 'Password123!')}
                className="py-1.5 px-2 rounded-lg bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 font-semibold border border-amber-500/20 transition-all text-center disabled:opacity-50"
              >
                👨‍🌾 Farmer
              </button>
            </div>
          </div>
        )}

        <button
          type="button"
          disabled={loading}
          onClick={() => performLogin('admin', 'Password123!')}
          className="mt-4 w-full h-12 bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/20 rounded-xl font-medium text-emerald-400 transition-all flex items-center justify-center gap-3 hover:scale-[1.02] active:scale-[0.98]"
        >
          {loading ? <Loader2 size={18} className="animate-spin" /> : <>🌱 Trải nghiệm Demo (Admin)</>}
        </button>

        <div className="mt-8 text-center text-sm font-medium">
          <span className="text-slate-400">
            {isLogin ? "Don't have an account? " : "Already have an account? "}
          </span>
          <button
            onClick={() => { setIsLogin(!isLogin); setError(''); }}
            className="text-white hover:text-emerald-400 transition-colors"
          >
            {isLogin ? 'Sign up' : 'Sign in'}
          </button>
        </div>
      </motion.div>
    </div>
  );
}
