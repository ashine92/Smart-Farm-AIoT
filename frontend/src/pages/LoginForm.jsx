import React from 'react';
import { ArrowRight, Eye, EyeOff, Loader2, Sprout } from 'lucide-react';

// Presentation only: requests and session handling stay in Login.
export default function LoginForm({ isLogin, setIsLogin, formData, handleInputChange, handleSubmit,
  loading, googleLoading, error, setError, rememberMe, setRememberMe, showPassword, setShowPassword,
  openForgotPasswordModal, googleClientId, googleReady, googleConfigLoading, handleGoogleSignInClick,
  demoEnabled, performLogin }) {
  const busy = loading || googleLoading;
  return (
    <section className="login-form-region" aria-labelledby="login-title">
      <div className="login-mobile-brand"><Sprout aria-hidden="true" size={25} /><span>Smart Farm<small>Smart Farm AIoT</small></span></div>
      <div className="login-form-panel">
        <header>
          <p className="login-eyebrow">KHÔNG GIAN QUẢN LÝ NÔNG TRẠI</p>
          <h1 id="login-title">{isLogin ? 'Đăng nhập' : 'Tạo tài khoản'}</h1>
          <p>{isLogin ? 'Tiếp tục công việc tại nông trại của bạn.' : 'Đăng ký để bắt đầu quản lý nông trại.'}</p>
        </header>
        <div className="login-notice-slot">
          <div id="login-feedback" role="status" aria-live="polite" aria-atomic="true" className={error ? `login-notice ${error.includes('thành công') ? 'is-success' : ''}` : ''}>{error}</div>
        </div>
        <form onSubmit={handleSubmit} aria-busy={busy} aria-describedby={error ? 'login-feedback' : undefined}>
          <fieldset disabled={busy}>
            {!isLogin && <>
              <label htmlFor="full-name">Họ và tên</label>
              <input id="full-name" name="full_name" autoComplete="name" required value={formData.full_name} onChange={handleInputChange} />
              <label htmlFor="farm-name">Tên trang trại</label>
              <input id="farm-name" name="farm_name" required value={formData.farm_name} onChange={handleInputChange} />
              <label htmlFor="farm-location">Địa chỉ trang trại</label>
              <input id="farm-location" name="farm_location" required value={formData.farm_location} onChange={handleInputChange} />
            </>}
            <label htmlFor="login-identifier">Tên đăng nhập hoặc email</label>
            <input id="login-identifier" name="identifier" autoComplete="username" autoCapitalize="none" spellCheck={false} required value={formData.identifier} onChange={handleInputChange} />
            <label htmlFor="login-password">Mật khẩu</label>
            <div className="login-password">
              <input id="login-password" name="password" type={showPassword ? 'text' : 'password'} autoComplete={isLogin ? 'current-password' : 'new-password'} required value={formData.password} onChange={handleInputChange} />
              <button type="button" aria-label={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'} aria-pressed={showPassword} onClick={() => setShowPassword(!showPassword)}>{showPassword ? <EyeOff size={19} /> : <Eye size={19} />}</button>
            </div>
            {isLogin && <div className="login-options">
              <label className="login-remember"><input type="checkbox" checked={rememberMe} onChange={e => setRememberMe(e.target.checked)} />Ghi nhớ đăng nhập</label>
              <button className="login-text-button" type="button" onClick={openForgotPasswordModal}>Quên mật khẩu?</button>
            </div>}
            <button type="submit" className="login-primary">{loading ? <><Loader2 size={18} className="motion-safe:animate-spin" />Đang xử lý…</> : <>{isLogin ? 'Đăng nhập' : 'Tạo tài khoản'}<ArrowRight size={18} aria-hidden="true" /></>}</button>
          </fieldset>
        </form>
        {isLogin && <>
          <div className="login-divider"><span>hoặc</span></div>
          <button className="login-google" type="button" disabled={busy || !googleClientId || !googleReady} onClick={handleGoogleSignInClick} aria-describedby="google-availability">
            {googleLoading ? <Loader2 size={20} className="motion-safe:animate-spin" /> : <svg aria-hidden="true" width="20" height="20" viewBox="0 0 48 48"><path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5Z" /><path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6C44.4 38.02 46.98 31.88 46.98 24.55Z" /><path fill="#FBBC05" d="M10.53 28.59A14.41 14.41 0 0 1 9.75 24c0-1.59.27-3.13.78-4.59l-7.98-6.19A23.87 23.87 0 0 0 0 24c0 3.87.93 7.53 2.56 10.78l7.97-6.19Z" /><path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.91-5.8l-7.73-6c-2.15 1.45-4.92 2.3-8.18 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48Z" /></svg>}
            {googleLoading ? 'Đang xác thực…' : 'Tiếp tục với Google'}
          </button>
          <p id="google-availability" className="login-google-status" role="status">{googleConfigLoading ? 'Đang kiểm tra cấu hình Google…' : !googleClientId ? 'Đăng nhập Google chưa được cấu hình.' : !googleReady ? 'Dịch vụ Google chưa sẵn sàng. Bạn có thể dùng tài khoản.' : ''}</p>
        </>}
        <p className="login-switch">{isLogin ? 'Chưa có tài khoản?' : 'Đã có tài khoản?'} <button type="button" className="login-text-button" disabled={busy} onClick={() => { setIsLogin(!isLogin); setError(''); }}>{isLogin ? 'Đăng ký' : 'Đăng nhập'}</button></p>
        {isLogin && demoEnabled && <details className="login-demo"><summary>Tài khoản demo · Môi trường thử nghiệm</summary><div>{[['admin', 'Quản trị'], ['manager', 'Quản lý'], ['expert', 'Chuyên gia'], ['farmer', 'Vận hành']].map(([username, label]) => <button type="button" key={username} disabled={busy} onClick={() => performLogin(username, 'Password123!')}>{label}</button>)}</div></details>}
      </div>
      <p className="login-form-footer">Smart Farm AIoT · Quản lý nông nghiệp thông minh</p>
    </section>
  );
}
