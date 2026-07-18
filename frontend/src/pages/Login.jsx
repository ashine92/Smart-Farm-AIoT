import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { User, Lock, Mail, Leaf, Loader2 } from 'lucide-react';
import { motion } from 'framer-motion';

export default function Login() {
  const [isLogin, setIsLogin] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  
  const [formData, setFormData] = useState({
    email: '',
    username: '',
    password: '',
    full_name: ''
  });

  const navigate = useNavigate();

  const handleInputChange = (e) => {
    setFormData({ ...formData, [e.target.name]: e.target.value });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');

    try {
      if (isLogin) {
        // Login API
        const response = await fetch('/api/v1/auth/login', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            username: formData.email, // backend now accepts email via this field
            password: formData.password
          }),
        });

        if (!response.ok) {
          throw new Error('Email hoặc mật khẩu không chính xác');
        }

        const data = await response.json();
        localStorage.setItem('accessToken', data.data.access_token);
        navigate('/chat');
      } else {
        // Register API
        const response = await fetch('/api/v1/auth/register', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            email: formData.email,
            username: formData.username || formData.email.split('@')[0],
            password: formData.password,
            full_name: formData.full_name || 'New User',
            is_active: true,
            is_superuser: false,
          }),
        });

        if (!response.ok) {
          const text = await response.text();
          let errData;
          try {
            errData = JSON.parse(text);
          } catch (e) {
            throw new Error(`Lỗi máy chủ (Không phải JSON): ${text.substring(0, 50)}...`);
          }

          let errorMessage = errData.message || 'Lỗi khi đăng ký tài khoản';
          if (Array.isArray(errData.detail)) {
            const errorMessages = errData.detail.map(err => {
              const field = err.loc[err.loc.length - 1];
              if (field === 'password' && err.msg.includes('at least')) return 'Mật khẩu phải dài ít nhất 8 ký tự.';
              if (field === 'username' && err.msg.includes('at least')) return 'Tên đăng nhập phải có ít nhất 3 ký tự.';
              if (field === 'email') return 'Địa chỉ email không hợp lệ.';
              return `Dữ liệu ${field} không hợp lệ.`;
            });
            // Remove duplicates
            errorMessage = [...new Set(errorMessages)].join(' ');
          } else if (errData.detail) {
            errorMessage = errData.detail;
            if (errorMessage.includes('already exists')) {
               errorMessage = 'Email hoặc Tên đăng nhập này đã được sử dụng.';
            }
          }
          throw new Error(errorMessage);
        }

        // Auto login after register
        setIsLogin(true);
        setError('Đăng ký thành công! Hãy đăng nhập lại.');
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      background: 'transparent',
      padding: 20
    }}>
      <motion.div 
        initial={{ opacity: 0, scale: 0.95, y: 20 }}
        animate={{ opacity: 1, scale: 1, y: 0 }}
        transition={{ duration: 0.4, type: "spring", bounce: 0.4 }}
        className="glass-panel" 
        style={{ width: '100%', maxWidth: 400, padding: 40, zIndex: 10 }}
      >
        <div style={{ textAlign: 'center', marginBottom: 24 }}>
          <div style={{
            width: 56, height: 56, borderRadius: '50%',
            background: 'linear-gradient(135deg, var(--color-primary), var(--color-accent-cyan))',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            margin: '0 auto 16px'
          }}>
            <Leaf size={28} color="#fff" />
          </div>
          <h2>{isLogin ? 'Đăng Nhập' : 'Tạo Tài Khoản'}</h2>
          <p style={{ color: 'var(--text-muted)' }}>Hệ thống Smart Farm AIoT</p>
        </div>

        {error && (
          <div style={{
            padding: 12, borderRadius: 8, marginBottom: 16, fontSize: 14,
            backgroundColor: error.includes('thành công') ? 'rgba(46, 204, 113, 0.1)' : 'rgba(231, 76, 60, 0.1)',
            color: error.includes('thành công') ? 'var(--color-success)' : 'var(--color-danger)',
            border: `1px solid ${error.includes('thành công') ? 'var(--color-success)' : 'var(--color-danger)'}`
          }}>
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          
          {!isLogin && (
            <div className="chat-input-container" style={{ padding: '0 12px' }}>
              <User size={18} color="var(--text-muted)" style={{ marginRight: 8 }} />
              <input
                type="text"
                name="full_name"
                className="chat-input"
                placeholder="Họ và tên"
                value={formData.full_name}
                onChange={handleInputChange}
                required={!isLogin}
              />
            </div>
          )}

          <div className="chat-input-container" style={{ padding: '0 12px' }}>
            <Mail size={18} color="var(--text-muted)" style={{ marginRight: 8 }} />
            <input
              type="email"
              name="email"
              className="chat-input"
              placeholder="Email"
              value={formData.email}
              onChange={handleInputChange}
              required
            />
          </div>

          <div className="chat-input-container" style={{ padding: '0 12px' }}>
            <Lock size={18} color="var(--text-muted)" style={{ marginRight: 8 }} />
            <input
              type="password"
              name="password"
              className="chat-input"
              placeholder="Mật khẩu"
              value={formData.password}
              onChange={handleInputChange}
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" style={{ marginTop: 8, justifyContent: 'center' }} disabled={loading}>
            {loading ? <Loader2 size={18} className="animate-spin" /> : (isLogin ? 'Đăng Nhập' : 'Đăng Ký')}
          </button>
        </form>

        <div style={{ textAlign: 'center', marginTop: 20, fontSize: 14 }}>
          <span style={{ color: 'var(--text-muted)' }}>
            {isLogin ? 'Chưa có tài khoản? ' : 'Đã có tài khoản? '}
          </span>
          <button
            onClick={() => { setIsLogin(!isLogin); setError(''); }}
            style={{ background: 'none', border: 'none', color: 'var(--color-primary)', fontWeight: 600, cursor: 'pointer', padding: 0 }}
          >
            {isLogin ? 'Đăng ký ngay' : 'Đăng nhập'}
          </button>
        </div>
      </motion.div>

      <style>{`
        .animate-spin { animation: spin 1s linear infinite; }
        @keyframes spin { from { transform: rotate(0deg); } to { transform: rotate(360deg); } }
      `}</style>
    </div>
  );
}
