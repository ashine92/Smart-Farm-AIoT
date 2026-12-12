import React, { useState } from 'react';
import { useNavigate, useSearchParams, Link } from 'react-router-dom';
import {
  Lock,
  Loader2,
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  Sprout,
  AlertCircle,
  KeyRound
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import { toast, Toaster } from 'react-hot-toast';
import api from '../lib/api';
import AgriAuthStory from '../components/ui/AgriAuthStory';

export default function ResetPassword() {
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || '';
  const navigate = useNavigate();

  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!token) {
      setError('Không tìm thấy mã token hợp lệ trong đường dẫn. Vui lòng yêu cầu gửi lại email.');
      return;
    }

    if (newPassword.length < 6) {
      setError('Mật khẩu mới phải có ít nhất 6 ký tự.');
      return;
    }

    if (newPassword !== confirmPassword) {
      setError('Mật khẩu xác nhận không khớp.');
      return;
    }

    setLoading(true);
    try {
      const res = await api.post('/auth/reset-password', {
        reset_token: token,
        new_password: newPassword
      });
      setSuccess(true);
      toast.success(res?.message || 'Đặt lại mật khẩu thành công!');
      setTimeout(() => {
        navigate('/login');
      }, 2200);
    } catch (err) {
      setError(err.message || 'Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="agri-public agri-auth w-full relative">
      <Toaster position="top-center" />

      <AgriAuthStory />

      <motion.div
        initial={{ opacity: 0, scale: 0.96, y: 15 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.35 }}
        className="agri-auth-form relative z-10"
      >
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[70%] h-[2px] bg-gradient-to-r from-transparent via-emerald-500/50 to-transparent rounded-t-full opacity-60" />

        <div className="text-center mb-5">
          <div className="w-11 h-11 mx-auto bg-gradient-to-br from-emerald-400 to-blue-500 rounded-xl flex items-center justify-center shadow-md shadow-emerald-500/20 mb-3">
            <Sprout size={22} className="text-white" />
          </div>
          <h2 className="text-xl font-bold tracking-tight text-white mb-1">
            Đặt lại mật khẩu
          </h2>
          <p className="text-slate-400 text-xs">
            Thiết lập mật khẩu mới cho tài khoản SATY Smart Farm
          </p>
        </div>

        {success ? (
          <motion.div
            initial={{ opacity: 0, scale: 0.95 }}
            animate={{ opacity: 1, scale: 1 }}
            className="text-center py-4 space-y-3"
          >
            <div className="w-12 h-12 mx-auto rounded-full bg-emerald-500/20 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
              <CheckCircle2 size={26} />
            </div>
            <h3 className="text-base font-bold text-white">Đổi mật khẩu thành công!</h3>
            <p className="text-xs text-slate-400">
              Đang chuyển hướng bạn về trang đăng nhập...
            </p>
            <Link
              to="/login"
              className="inline-flex items-center justify-center gap-1.5 w-full h-10 bg-white text-slate-900 font-bold text-xs rounded-xl hover:bg-slate-100 transition-colors mt-2"
            >
              Về trang Đăng nhập ngay
            </Link>
          </motion.div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-3">
            <AnimatePresence mode="wait">
              {error && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: 'auto' }}
                  exit={{ opacity: 0, height: 0 }}
                  className="px-3 py-2 rounded-lg text-xs font-medium bg-red-500/10 text-red-400 border border-red-500/20 flex items-start gap-2"
                >
                  <AlertCircle size={14} className="shrink-0 mt-0.5" />
                  <span>{error}</span>
                </motion.div>
              )}
            </AnimatePresence>

            <div className="relative">
              <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                <Lock size={16} />
              </div>
              <input
                type={showPassword ? 'text' : 'password'}
                placeholder="Mật khẩu mới (tối thiểu 6 ký tự)"
                required
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="w-full h-10 pl-10 pr-10 bg-slate-900/60 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white"
              >
                {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>

            <div className="relative">
              <div className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400">
                <KeyRound size={16} />
              </div>
              <input
                type={showPassword ? 'text' : 'password'}
                placeholder="Xác nhận mật khẩu mới"
                required
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                className="w-full h-10 pl-10 pr-3.5 bg-slate-900/60 border border-white/10 rounded-xl focus:outline-none focus:ring-2 focus:ring-emerald-500/50 focus:border-emerald-500/50 transition-colors text-white placeholder:text-slate-500 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full h-10 bg-white text-slate-900 font-bold text-sm rounded-xl shadow-md hover:bg-slate-100 transition-colors flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {loading ? (
                <Loader2 size={16} className="motion-safe:animate-spin" />
              ) : (
                <span>Xác nhận đổi mật khẩu</span>
              )}
            </button>

            <div className="pt-2 text-center">
              <Link
                to="/login"
                className="inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white transition-colors"
              >
                <ArrowLeft size={13} />
                <span>Quay lại đăng nhập</span>
              </Link>
            </div>
          </form>
        )}
      </motion.div>
    </div>
  );
}
