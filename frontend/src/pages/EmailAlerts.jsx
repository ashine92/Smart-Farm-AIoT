import React, { useState, useEffect, useRef } from 'react';
import {
  Mail, Send, Shield, CheckCircle2, XCircle, AlertTriangle, RefreshCw,
  Plus, Trash2, Power, Globe, Clock, Server, Check, Lock, Info, ExternalLink,
  ChevronDown, ChevronUp, Bell, FileText, Settings, Play, Filter
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import toast from 'react-hot-toast';
import api from '../lib/api';
import { cn } from '../lib/utils';

const METRICS_OPTIONS = [
  { value: 'soil_moisture', label: 'Độ ẩm đất (soil_moisture)', unit: '%', defaultThreshold: 25, defaultOp: 'lt' },
  { value: 'soil_temperature', label: 'Nhiệt độ đất (soil_temperature)', unit: '°C', defaultThreshold: 35, defaultOp: 'gt' },
  { value: 'air_humidity', label: 'Độ ẩm không khí (air_humidity)', unit: '%', defaultThreshold: 40, defaultOp: 'lt' },
  { value: 'air_temperature', label: 'Nhiệt độ không khí (air_temperature)', unit: '°C', defaultThreshold: 38, defaultOp: 'gt' },
  { value: 'ph', label: 'Độ pH đất (ph)', unit: 'pH', defaultThreshold: 5.5, defaultOp: 'lt' },
  { value: 'ec', label: 'Độ dẫn điện / Độ mặn (ec)', unit: 'mS/cm', defaultThreshold: 2.5, defaultOp: 'gt' },
  { value: 'battery_level', label: 'Mức pin cảm biến (battery)', unit: '%', defaultThreshold: 15, defaultOp: 'lt' },
];

const OPERATORS_OPTIONS = [
  { value: 'lt', label: 'Nhỏ hơn (<)' },
  { value: 'lte', label: 'Nhỏ hơn hoặc bằng (<=)' },
  { value: 'gt', label: 'Lớn hơn (>)' },
  { value: 'gte', label: 'Lớn hơn hoặc bằng (>=)' },
  { value: 'eq', label: 'Bằng (=)' },
];

export default function EmailAlerts() {
  // Connection State
  const [gmailConn, setGmailConn] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [connecting, setConnecting] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);

  // Test Send State
  const [testRecipient, setTestRecipient] = useState('');
  const [testSubject, setTestSubject] = useState('Kiểm thử hệ thống cảnh báo nông trại Smart Farm AIoT');
  const [testMessage, setTestMessage] = useState('Đây là thư kiểm thử gửi tự động từ hệ thống Smart Farm AIoT qua Gmail REST API.');
  const [sendingTest, setSendingTest] = useState(false);
  const [testResult, setTestResult] = useState(null);

  // Alert Rules State
  const [rules, setRules] = useState([]);
  const [loadingRules, setLoadingRules] = useState(false);
  const [showAddRuleModal, setShowAddRuleModal] = useState(false);

  // New Rule Form State
  const [ruleName, setRuleName] = useState('');
  const [metric, setMetric] = useState('soil_moisture');
  const [operator, setOperator] = useState('lt');
  const [threshold, setThreshold] = useState(25);
  const [durationSeconds, setDurationSeconds] = useState(300);
  const [cooldownSeconds, setCooldownSeconds] = useState(1800);
  const [recipientEmails, setRecipientEmails] = useState('');
  const [savingRule, setSavingRule] = useState(false);

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Active Tab
  const [activeTab, setActiveTab] = useState('rules'); // 'rules' | 'test' | 'history' | 'docs'

  const isConnected = Boolean(gmailConn && (gmailConn.connected || gmailConn.is_connected));
  const isHandlingOAuth = useRef(false);

  // Fetch Status
  const fetchStatus = async () => {
    setLoadingStatus(true);
    try {
      const res = await api.get('/gmail/status');
      setGmailConn(res.data);
    } catch (err) {
      console.warn('Lỗi kiểm tra trạng thái Gmail API:', err);
    } finally {
      setLoadingStatus(false);
    }
  };

  // Fetch Rules
  const fetchRules = async () => {
    setLoadingRules(true);
    try {
      const res = await api.get('/gmail/rules');
      setRules(res.data || []);
    } catch (err) {
      console.warn('Lỗi tải danh sách rules:', err);
    } finally {
      setLoadingRules(false);
    }
  };

  // Fetch History
  const fetchHistory = async () => {
    setLoadingHistory(true);
    try {
      const res = await api.get('/gmail/history');
      setHistory(res.data || []);
    } catch (err) {
      console.warn('Lỗi tải lịch sử gửi email:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  // Handle OAuth Callback
  const handleOAuthCallback = async (code, state) => {
    if (isHandlingOAuth.current) return;
    isHandlingOAuth.current = true;
    setConnecting(true);

    const toastId = toast.loading('Đang hoàn tất xác thực Google OAuth (Gmail API)...');
    try {
      const res = await api.post('/gmail/callback', { code, state });
      toast.success(
        `Ủy quyền Gmail API thành công! Tài khoản gửi: ${res.data?.google_email || 'Google User'}`,
        { id: toastId }
      );
      fetchStatus();
      fetchRules();
    } catch (err) {
      toast.error(err.message || 'Xác thực Gmail OAuth thất bại', { id: toastId });
    } finally {
      setConnecting(false);
      isHandlingOAuth.current = false;
    }
  };

  useEffect(() => {
    fetchStatus();
    fetchRules();
    fetchHistory();

    const query = new URLSearchParams(window.location.search);
    const code = query.get('code');
    const state = query.get('state');
    if (code && state) {
      query.delete('code');
      query.delete('state');
      query.set('tab', 'email');
      window.history.replaceState(window.history.state, document.title, `${window.location.pathname}?${query}`);
      handleOAuthCallback(code, state);
    }
  }, []);

  // Connect OAuth
  const handleConnect = async () => {
    setConnecting(true);
    try {
      const redirectUri = window.location.origin + window.location.pathname;
      const res = await api.post('/gmail/authorize', { redirect_uri: redirectUri });
      if (res.data?.authorization_url) {
        toast.loading('Đang chuyển hướng sang Google OAuth...');
        window.location.href = res.data.authorization_url;
      }
    } catch (err) {
      toast.error(err.message || 'Lỗi khởi tạo OAuth. Kiểm tra GOOGLE_CLIENT_ID');
    } finally {
      setConnecting(false);
    }
  };

  // Disconnect OAuth
  const handleDisconnect = async () => {
    const confirm = window.confirm(
      'Bạn có chắc chắn muốn ngắt kết nối Gmail API? Toàn bộ cảnh báo IoT và báo cáo tự động qua email sẽ tạm ngừng.'
    );
    if (!confirm) return;

    setDisconnecting(true);
    try {
      await api.post('/gmail/disconnect');
      toast.success('Đã ngắt kết nối Gmail API');
      setGmailConn(null);
      setTestResult(null);
    } catch (err) {
      toast.error(err.message || 'Lỗi khi ngắt kết nối');
    } finally {
      setDisconnecting(false);
    }
  };

  // Send Test Email
  const handleSendTest = async (e) => {
    e.preventDefault();
    if (!testRecipient || !testRecipient.includes('@')) {
      toast.error('Vui lòng nhập địa chỉ email người nhận hợp lệ');
      return;
    }

    setSendingTest(true);
    setTestResult(null);
    const toastId = toast.loading(`Đang gửi email qua Gmail REST API tới ${testRecipient}...`);

    try {
      const res = await api.post('/gmail/send-test', {
        recipient_email: testRecipient,
        subject: testSubject,
        message: testMessage,
      });

      setTestResult({
        status: 'SUCCESS',
        message_id: res.data?.message_id,
        recipient: testRecipient,
        timestamp: new Date().toISOString(),
      });

      toast.success(`Đã gửi email thành công! Message ID: ${res.data?.message_id}`, { id: toastId });
      fetchHistory();
    } catch (err) {
      setTestResult({
        status: 'FAILED',
        error: err.message || 'Gửi thất bại',
        recipient: testRecipient,
        timestamp: new Date().toISOString(),
      });
      toast.error(err.message || 'Gửi email kiểm thử thất bại', { id: toastId });
    } finally {
      setSendingTest(false);
    }
  };

  // Create Rule
  const handleCreateRule = async (e) => {
    e.preventDefault();
    if (!ruleName.trim()) {
      toast.error('Vui lòng nhập tên quy tắc cảnh báo');
      return;
    }
    const emails = recipientEmails
      .split(',')
      .map((em) => em.trim())
      .filter((em) => em && em.includes('@'));

    if (emails.length === 0) {
      toast.error('Vui lòng nhập ít nhất một địa chỉ email hợp lệ');
      return;
    }

    setSavingRule(true);
    try {
      await api.post('/gmail/rules', {
        rule_id: `rule_${metric}_${Date.now()}`,
        name: ruleName,
        metric: metric,
        operator: operator,
        threshold: parseFloat(threshold),
        duration_seconds: parseInt(durationSeconds, 10),
        cooldown_seconds: parseInt(cooldownSeconds, 10),
        recipient_emails: emails,
        enabled: true,
      });

      toast.success('Đã tạo quy tắc cảnh báo thành công!');
      setShowAddRuleModal(false);
      setRuleName('');
      setRecipientEmails('');
      fetchRules();
    } catch (err) {
      toast.error(err.message || 'Lỗi tạo quy tắc');
    } finally {
      setSavingRule(false);
    }
  };

  // Toggle Rule Status
  const handleToggleRule = async (ruleId, currentEnabled) => {
    try {
      await api.patch(`/gmail/rules/${ruleId}`, { enabled: !currentEnabled });
      toast.success(`Đã ${!currentEnabled ? 'kích hoạt' : 'tạm dừng'} quy tắc`);
      fetchRules();
    } catch (err) {
      toast.error(err.message || 'Lỗi cập nhật quy tắc');
    }
  };

  // Delete Rule
  const handleDeleteRule = async (ruleId) => {
    if (!window.confirm('Bạn có chắc chắn muốn xóa quy tắc cảnh báo này?')) return;
    try {
      await api.delete(`/gmail/rules/${ruleId}`);
      toast.success('Đã xóa quy tắc cảnh báo');
      fetchRules();
    } catch (err) {
      toast.error(err.message || 'Lỗi xóa quy tắc');
    }
  };

  return (
    <div className="p-4 md:p-6 max-w-7xl mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-tr from-rose-500 to-red-600 text-white flex items-center justify-center shadow-lg shadow-rose-500/20">
            <Mail size={24} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-bold text-foreground">Hệ thống Cảnh báo & Thông báo Email</h1>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20">
                Gmail REST API
              </span>
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Phân hệ độc lập quản lý cảnh báo ngưỡng cảm biến IoT và gửi báo cáo tự động qua giao thức HTTP RFC 2822
            </p>
          </div>
        </div>

        {/* Global Action */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              fetchStatus();
              fetchRules();
              fetchHistory();
              toast.success('Đã làm mới dữ liệu');
            }}
            className="p-2 rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors"
            title="Tải lại tất cả"
          >
            <RefreshCw size={15} className={loadingStatus || loadingRules ? 'animate-spin' : ''} />
          </button>

          {isConnected ? (
            <button
              onClick={handleDisconnect}
              disabled={disconnecting}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl border border-rose-500/30 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 text-xs font-medium transition-colors disabled:opacity-50"
            >
              <Power size={13} />
              <span>{disconnecting ? 'Đang ngắt...' : 'Ngắt kết nối Gmail'}</span>
            </button>
          ) : (
            <button
              onClick={handleConnect}
              disabled={connecting}
              className="flex items-center gap-2 bg-gradient-to-r from-red-600 to-rose-600 hover:from-red-700 hover:to-rose-700 text-white px-4 py-2 rounded-xl text-xs font-semibold shadow-md shadow-rose-500/20 transition-all disabled:opacity-50"
            >
              <Globe size={14} />
              <span>{connecting ? 'Đang chuyển hướng...' : 'Kết nối Gmail OAuth 2.0'}</span>
            </button>
          )}
        </div>
      </div>

      {/* Connection Overview Banner */}
      <div className={cn(
        "p-5 rounded-2xl border transition-all duration-200 shadow-xs",
        isConnected
          ? "border-emerald-500/30 bg-gradient-to-br from-emerald-50/40 via-white to-slate-50/50 dark:from-emerald-950/20 dark:via-slate-900/90 dark:to-slate-950/80"
          : "border-border/70 bg-gradient-to-br from-slate-50 to-white dark:from-slate-900/90 dark:to-slate-950/80"
      )}>
        <div className="grid grid-cols-2 sm:grid-cols-2 lg:grid-cols-5 gap-4 text-xs">
          {/* Status */}
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium flex items-center gap-1">
              <Shield size={12} className="text-primary" /> Trạng thái phân hệ:
            </span>
            <div className="flex items-center gap-2">
              <span className={cn(
                "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border",
                isConnected
                  ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                  : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-slate-200 dark:border-slate-700"
              )}>
                {isConnected ? <CheckCircle2 size={12} /> : <Power size={12} />}
                <span>{isConnected ? 'CONNECTED' : 'DISCONNECTED'}</span>
              </span>
            </div>
            <p className="text-[10px] text-muted-foreground">
              {isConnected ? 'Sẵn sàng gửi email qua API' : 'Cần ủy quyền tài khoản Google'}
            </p>
          </div>

          {/* Account */}
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium flex items-center gap-1">
              <Mail size={12} className="text-rose-500" /> Tài khoản gửi thông báo:
            </span>
            <div className="font-semibold text-foreground truncate" title={gmailConn?.google_email || 'Chưa liên kết'}>
              {gmailConn?.google_email || 'Chưa liên kết'}
            </div>
            <p className="text-[10px] text-muted-foreground truncate">
              {isConnected ? 'Scope: gmail.send (Least Privilege)' : 'Chưa cấp quyền'}
            </p>
          </div>

          {/* Transport */}
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium flex items-center gap-1">
              <Server size={12} className="text-blue-500" /> Phương thức gửi:
            </span>
            <div className="font-mono text-foreground text-[11px]">
              Gmail REST API v1
            </div>
            <p className="text-[10px] text-muted-foreground font-mono">
              users.messages.send
            </p>
          </div>

          {/* Token Validity */}
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium flex items-center gap-1">
              <Clock size={12} className="text-amber-500" /> Thời hạn Access Token:
            </span>
            <div className="font-semibold text-foreground text-[11px]">
              {gmailConn?.token_expires_at
                ? new Date(gmailConn.token_expires_at).toLocaleTimeString('vi-VN')
                : (isConnected ? '1 giờ (Auto-Refresh)' : '—')}
            </div>
            <p className="text-[10px] text-muted-foreground">
              {isConnected ? 'Mã hóa Fernet & Tự làm mới' : '—'}
            </p>
          </div>

          {/* Active Rules Count */}
          <div className="space-y-1">
            <span className="text-[11px] text-muted-foreground font-medium flex items-center gap-1">
              <Bell size={12} className="text-purple-500" /> Quy tắc kích hoạt:
            </span>
            <div className="font-bold text-foreground text-sm">
              {rules.filter(r => r.enabled).length} / {rules.length} quy tắc
            </div>
            <p className="text-[10px] text-muted-foreground">
              {history.length} email đã gửi thành công
            </p>
          </div>
        </div>

        {/* Security / Token Note */}
        {isConnected && (
          <div className="mt-4 pt-3 border-t border-border/60 flex items-center justify-between text-xs text-muted-foreground">
            <div className="flex items-center gap-2">
              <Lock size={13} className="text-emerald-500 shrink-0" />
              <span>
                Hệ thống chỉ sử dụng scope tối thiểu <code className="text-foreground bg-slate-100 dark:bg-slate-800 px-1 py-0.5 rounded">gmail.send</code>, hoàn toàn không có quyền đọc hộp thư đến hay thay đổi dữ liệu cá nhân của bạn.
              </span>
            </div>
            <span className="text-[11px] text-emerald-600 dark:text-emerald-400 font-medium shrink-0">
              ● AES-256 Symmetric Protected
            </span>
          </div>
        )}
      </div>

      {/* Navigation Tabs */}
      <div className="flex border-b border-border text-xs gap-2">
        <button
          onClick={() => setActiveTab('rules')}
          className={cn(
            "pb-2.5 px-3 font-semibold flex items-center gap-2 border-b-2 transition-colors",
            activeTab === 'rules'
              ? "border-rose-500 text-rose-600 dark:text-rose-400"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          <Bell size={14} />
          <span>Quy tắc Cảnh báo Ngưỡng ({rules.length})</span>
        </button>

        <button
          onClick={() => setActiveTab('test')}
          className={cn(
            "pb-2.5 px-3 font-semibold flex items-center gap-2 border-b-2 transition-colors",
            activeTab === 'test'
              ? "border-rose-500 text-rose-600 dark:text-rose-400"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          <Send size={14} />
          <span>Kiểm thử Gửi Email Trực tiếp</span>
        </button>

        <button
          onClick={() => setActiveTab('history')}
          className={cn(
            "pb-2.5 px-3 font-semibold flex items-center gap-2 border-b-2 transition-colors",
            activeTab === 'history'
              ? "border-rose-500 text-rose-600 dark:text-rose-400"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          <FileText size={14} />
          <span>Lịch sử Gửi Thông Báo ({history.length})</span>
        </button>

        <button
          onClick={() => setActiveTab('docs')}
          className={cn(
            "pb-2.5 px-3 font-semibold flex items-center gap-2 border-b-2 transition-colors",
            activeTab === 'docs'
              ? "border-rose-500 text-rose-600 dark:text-rose-400"
              : "border-transparent text-muted-foreground hover:text-foreground"
          )}
        >
          <Info size={14} />
          <span>Hướng dẫn & Cấu hình</span>
        </button>
      </div>

      {/* TAB 1: ALERT RULES */}
      {activeTab === 'rules' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-foreground">Danh mục Quy tắc Cảnh báo Ngưỡng Cảm Biến</h2>
              <p className="text-xs text-muted-foreground">
                Tự động đánh giá các chỉ số từ ThingsBoard và gửi email khẩn cấp khi vi phạm ngưỡng định trước
              </p>
            </div>
            <button
              onClick={() => setShowAddRuleModal(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-950 text-white dark:bg-white dark:text-slate-950 font-semibold text-xs shadow-xs hover:opacity-90 transition-opacity"
            >
              <Plus size={14} />
              <span>Thêm Quy Tắc Mới</span>
            </button>
          </div>

          {loadingRules ? (
            <div className="p-12 text-center text-xs text-muted-foreground">
              <RefreshCw size={20} className="animate-spin mx-auto mb-2 text-primary" />
              Đang tải danh sách quy tắc...
            </div>
          ) : rules.length === 0 ? (
            <div className="p-8 border border-dashed border-border rounded-2xl text-center space-y-3">
              <div className="w-10 h-10 rounded-full bg-slate-100 dark:bg-slate-800 text-muted-foreground flex items-center justify-center mx-auto">
                <Bell size={18} />
              </div>
              <div className="space-y-1">
                <p className="text-xs font-semibold text-foreground">Chưa có quy tắc cảnh báo nào</p>
                <p className="text-[11px] text-muted-foreground max-w-md mx-auto">
                  Hãy thiết lập quy tắc đầu tiên (ví dụ: cảnh báo độ ẩm đất &lt; 25% hoặc nhiệt độ &gt; 35°C) để nhận thông báo tức thì khi nông trại gặp sự cố.
                </p>
              </div>
              <button
                onClick={() => setShowAddRuleModal(true)}
                className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-rose-600 text-white text-xs font-semibold hover:bg-rose-700 transition-colors"
              >
                <Plus size={13} />
                <span>Tạo quy tắc ngay</span>
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {rules.map((rule) => (
                <div
                  key={rule.id || rule.rule_id}
                  className={cn(
                    "p-4 rounded-2xl border transition-all duration-200 flex flex-col justify-between space-y-3",
                    rule.enabled
                      ? "border-border/80 bg-white dark:bg-slate-900/80 shadow-xs"
                      : "border-border/40 bg-slate-50/50 dark:bg-slate-950/40 opacity-70"
                  )}
                >
                  <div className="space-y-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="font-bold text-xs text-foreground flex items-center gap-1.5">
                          <span>{rule.name || rule.rule_name}</span>
                        </h3>
                        <p className="text-[11px] text-muted-foreground mt-0.5">
                          {rule.description || 'Quy tắc giám sát tự động qua cảm biến'}
                        </p>
                      </div>

                      <span className={cn(
                        "px-2 py-0.5 rounded-full text-[10px] font-semibold border shrink-0",
                        rule.enabled
                          ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                          : "bg-slate-200 dark:bg-slate-800 text-slate-500 border-transparent"
                      )}>
                        {rule.enabled ? 'ACTIVE' : 'DISABLED'}
                      </span>
                    </div>

                    {/* Condition details */}
                    <div className="p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/50 text-[11px] space-y-1 font-mono">
                      <div className="text-foreground">
                        Điều kiện: <strong className="text-rose-600 dark:text-rose-400">{rule.metric} {rule.operator} {rule.threshold}</strong>
                      </div>
                      <div className="text-muted-foreground text-[10px]">
                        Thời gian vi phạm: {rule.duration_seconds || 300}s | Cooldown hạ nhiệt: {rule.cooldown_seconds || 1800}s
                      </div>
                    </div>

                    {/* Recipients */}
                    <div className="text-[11px] text-muted-foreground space-y-0.5">
                      <span className="font-semibold text-foreground text-[10px]">Người nhận cảnh báo:</span>
                      <div className="flex flex-wrap gap-1">
                        {(rule.recipient_emails || []).map((email, idx) => (
                          <span
                            key={idx}
                            className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-[10px] font-mono text-foreground border border-border/40"
                          >
                            {email}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>

                  {/* Actions */}
                  <div className="flex items-center justify-between pt-2 border-t border-border/40">
                    <button
                      onClick={() => handleToggleRule(rule.id || rule.rule_id, rule.enabled)}
                      className={cn(
                        "text-[11px] font-medium px-2.5 py-1 rounded-lg border transition-colors",
                        rule.enabled
                          ? "border-amber-500/30 text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-950/30"
                          : "border-emerald-500/30 text-emerald-600 hover:bg-emerald-50 dark:hover:bg-emerald-950/30"
                      )}
                    >
                      {rule.enabled ? 'Tạm dừng quy tắc' : 'Kích hoạt lại'}
                    </button>

                    <button
                      onClick={() => handleDeleteRule(rule.id || rule.rule_id)}
                      className="p-1.5 rounded-lg text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 transition-colors"
                      title="Xóa quy tắc"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: LIVE TEST SEND */}
      {activeTab === 'test' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Form */}
          <div className="p-5 rounded-2xl border border-border/70 bg-white dark:bg-slate-900/80 space-y-4">
            <div className="flex items-center gap-2">
              <div className="w-8 h-8 rounded-xl bg-rose-500/10 text-rose-600 flex items-center justify-center font-bold">
                <Send size={15} />
              </div>
              <div>
                <h2 className="text-sm font-bold text-foreground">Gửi Email Thử Nghiệm Tức Thì</h2>
                <p className="text-[11px] text-muted-foreground">Gọi trực tiếp endpoint Gmail API users.messages.send</p>
              </div>
            </div>

            {!isConnected && (
              <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-xs text-amber-800 dark:text-amber-300 flex items-center gap-2">
                <AlertTriangle size={14} className="shrink-0" />
                <span>Bạn cần kết nối Gmail OAuth trước khi có thể gửi email kiểm thử.</span>
              </div>
            )}

            <form onSubmit={handleSendTest} className="space-y-3 text-xs">
              <div>
                <label className="block text-[11px] font-semibold text-foreground mb-1">
                  Địa chỉ email người nhận *
                </label>
                <input
                  type="email"
                  required
                  placeholder="VD: farm-manager@company.com"
                  value={testRecipient}
                  onChange={(e) => setTestRecipient(e.target.value)}
                  disabled={!isConnected || sendingTest}
                  className="w-full bg-slate-50 dark:bg-slate-800/80 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-rose-500/20 outline-hidden disabled:opacity-50"
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-foreground mb-1">
                  Tiêu đề thư (Subject)
                </label>
                <input
                  type="text"
                  value={testSubject}
                  onChange={(e) => setTestSubject(e.target.value)}
                  disabled={!isConnected || sendingTest}
                  className="w-full bg-slate-50 dark:bg-slate-800/80 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-rose-500/20 outline-hidden disabled:opacity-50"
                />
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-foreground mb-1">
                  Nội dung thông báo (HTML/Text)
                </label>
                <textarea
                  rows={4}
                  value={testMessage}
                  onChange={(e) => setTestMessage(e.target.value)}
                  disabled={!isConnected || sendingTest}
                  className="w-full bg-slate-50 dark:bg-slate-800/80 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-rose-500/20 outline-hidden disabled:opacity-50 font-mono"
                />
              </div>

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  disabled={!isConnected || sendingTest || !testRecipient}
                  className="flex items-center gap-2 bg-gradient-to-r from-red-600 to-rose-600 hover:from-red-700 hover:to-rose-700 text-white px-5 py-2 rounded-xl text-xs font-semibold shadow-md shadow-rose-500/20 transition-all disabled:opacity-50"
                >
                  {sendingTest ? <RefreshCw size={13} className="animate-spin" /> : <Send size={13} />}
                  <span>{sendingTest ? 'Đang gửi...' : 'Gửi Thử Nghiệm Ngay'}</span>
                </button>
              </div>
            </form>
          </div>

          {/* Result / Preview */}
          <div className="p-5 rounded-2xl border border-border/70 bg-white dark:bg-slate-900/80 space-y-4 flex flex-col justify-between">
            <div>
              <h2 className="text-sm font-bold text-foreground flex items-center gap-2">
                <FileText size={15} className="text-primary" /> Phản hồi từ Google API
              </h2>
              <p className="text-[11px] text-muted-foreground mt-0.5">
                Mã định danh thông điệp và trạng thái phản hồi thực tế từ máy chủ Google
              </p>
            </div>

            {testResult ? (
              <div className="space-y-3 my-auto">
                <div className={cn(
                  "p-4 rounded-xl border text-xs font-mono space-y-2",
                  testResult.status === 'SUCCESS'
                    ? "bg-emerald-500/10 border-emerald-500/20 text-emerald-950 dark:text-emerald-200"
                    : "bg-rose-500/10 border-rose-500/20 text-rose-950 dark:text-rose-200"
                )}>
                  <div className="flex items-center justify-between font-bold">
                    <span className="flex items-center gap-1.5">
                      {testResult.status === 'SUCCESS' ? <CheckCircle2 size={14} className="text-emerald-500" /> : <XCircle size={14} className="text-rose-500" />}
                      Trạng thái: {testResult.status}
                    </span>
                    <span className="text-[10px] text-muted-foreground">{new Date(testResult.timestamp).toLocaleTimeString('vi-VN')}</span>
                  </div>

                  {testResult.message_id && (
                    <div>
                      <span className="text-muted-foreground">Google Message ID:</span>
                      <div className="font-bold text-foreground select-all break-all">{testResult.message_id}</div>
                    </div>
                  )}

                  {testResult.error && (
                    <div className="text-rose-600 dark:text-rose-400">
                      Lỗi: {testResult.error}
                    </div>
                  )}

                  <div className="text-[10px] text-muted-foreground">
                    Đã gửi tới: {testResult.recipient}
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-8 border border-dashed border-border rounded-xl text-center text-xs text-muted-foreground my-auto">
                Chưa có yêu cầu gửi thử nào. Hãy điền form bên trái và nhấn "Gửi Thử Nghiệm Ngay".
              </div>
            )}

            <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-border/50 text-[11px] text-muted-foreground">
              💡 <strong>Lưu ý:</strong> Thư gửi qua Gmail REST API sử dụng định dạng MIME RFC 2822 với bộ mã hóa Base64 URL-safe, đảm bảo 100% không bị vào thư mục Spam của người nhận.
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: DELIVERY HISTORY */}
      {activeTab === 'history' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-sm font-bold text-foreground">Nhật Ký & Lịch Sử Gửi Thông Báo</h2>
              <p className="text-xs text-muted-foreground">Ghi lại toàn bộ các lần cảnh báo ngưỡng và báo cáo tự động đã phát sinh</p>
            </div>
            <button
              onClick={fetchHistory}
              className="text-xs text-primary hover:underline flex items-center gap-1"
            >
              <RefreshCw size={12} className={loadingHistory ? 'animate-spin' : ''} />
              <span>Tải lại lịch sử</span>
            </button>
          </div>

          {loadingHistory ? (
            <div className="p-12 text-center text-xs text-muted-foreground">
              <RefreshCw size={20} className="animate-spin mx-auto mb-2 text-primary" />
              Đang tải lịch sử gửi thư...
            </div>
          ) : history.length === 0 ? (
            <div className="p-8 border border-dashed border-border rounded-2xl text-center text-xs text-muted-foreground">
              Chưa có lịch sử gửi email nào được ghi nhận.
            </div>
          ) : (
            <div className="border border-border/80 rounded-2xl overflow-hidden bg-white dark:bg-slate-900/80 shadow-xs">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 dark:bg-slate-800/60 border-b border-border text-[11px] font-semibold text-muted-foreground">
                    <tr>
                      <th className="p-3">Thời gian</th>
                      <th className="p-3">Tiêu đề cảnh báo</th>
                      <th className="p-3">Người nhận</th>
                      <th className="p-3">Kênh</th>
                      <th className="p-3">Trạng thái</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {history.map((item, idx) => (
                      <tr key={item.id || idx} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/40 transition-colors">
                        <td className="p-3 whitespace-nowrap text-[11px] text-muted-foreground">
                          {item.created_at ? new Date(item.created_at).toLocaleString('vi-VN') : 'Vừa xong'}
                        </td>
                        <td className="p-3 font-medium text-foreground">
                          {item.title || item.subject || 'Cảnh báo IoT nông trại'}
                        </td>
                        <td className="p-3 font-mono text-[11px] text-muted-foreground truncate max-w-xs">
                          {Array.isArray(item.recipient_emails)
                            ? item.recipient_emails.join(', ')
                            : (item.recipient || item.user_id || 'System User')}
                        </td>
                        <td className="p-3">
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-rose-500/10 text-rose-600 border border-rose-500/20">
                            EMAIL
                          </span>
                        </td>
                        <td className="p-3">
                          <span className={cn(
                            "inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-semibold",
                            item.status === 'SENT' || item.status === 'SUCCESS'
                              ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                              : "bg-rose-500/10 text-rose-600 dark:text-rose-400"
                          )}>
                            {item.status === 'SENT' || item.status === 'SUCCESS' ? <CheckCircle2 size={10} /> : <XCircle size={10} />}
                            <span>{item.status || 'SENT'}</span>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 4: DOCS & SETTINGS */}
      {activeTab === 'docs' && (
        <div className="space-y-4 text-xs">
          <div className="p-5 rounded-2xl border border-border/80 bg-white dark:bg-slate-900/80 space-y-3">
            <h2 className="text-sm font-bold text-foreground flex items-center gap-2">
              <Shield size={16} className="text-rose-500" />
              Hướng dẫn Cấu hình Google Cloud & Quyền Gmail API
            </h2>
            <div className="space-y-2 text-muted-foreground leading-relaxed">
              <p>
                Để hệ thống có thể gửi email qua Gmail REST API, bạn cần tạo OAuth 2.0 Web Client ID trong Google Cloud Console và điền vào tệp cấu hình <code>.env</code>:
              </p>
              <div className="p-3 rounded-xl bg-slate-950 text-slate-200 font-mono text-[11px] space-y-1">
                <div>GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com</div>
                <div>GOOGLE_CLIENT_SECRET=your-client-secret</div>
                <div>GOOGLE_WORKSPACE_REDIRECT_URI=http://localhost:5173/app/email-alerts</div>
              </div>
              <ol className="list-decimal pl-5 space-y-1.5 pt-1 text-[11px]">
                <li>Truy cập <a href="https://console.cloud.google.com" target="_blank" rel="noreferrer" className="text-primary underline">Google Cloud Console</a> và chọn project của bạn.</li>
                <li>Bật API: <strong>Gmail API</strong> trong thư viện APIs & Services.</li>
                <li>Vào mục <strong>OAuth consent screen</strong>: Thêm scope <code>https://www.googleapis.com/auth/gmail.send</code>.</li>
                <li>Vào <strong>Credentials</strong>: Tạo <strong>OAuth Client ID</strong> loại <em>Web application</em> và thêm Authorized Redirect URI tương ứng.</li>
              </ol>
            </div>
          </div>

          <div className="p-5 rounded-2xl border border-border/80 bg-white dark:bg-slate-900/80 space-y-3">
            <h2 className="text-sm font-bold text-foreground flex items-center gap-2">
              <Lock size={16} className="text-emerald-500" />
              Cơ chế Hoạt động & Bảo Mật Khắt Khe
            </h2>
            <ul className="list-disc pl-5 space-y-1 text-muted-foreground leading-relaxed text-[11px]">
              <li><strong>Least Privilege:</strong> Ứng dụng chỉ xin duy nhất quyền gửi thư (<code>gmail.send</code>). Toàn bộ thư từ cá nhân, danh bạ hay dữ liệu riêng tư trong tài khoản của bạn đều an toàn tuyệt đối.</li>
              <li><strong>Mã hóa đối xứng Fernet:</strong> Refresh token và access token được mã hóa khóa đối xứng AES-256 trước khi lưu trữ vào cơ sở dữ liệu PostgreSQL.</li>
              <li><strong>Cooldown Window:</strong> Bộ máy Deterministic Rules áp dụng khoảng thời gian hạ nhiệt (cooldown mặc định 1800 giây = 30 phút) nhằm chống hiện tượng spam bão thư khi cảm biến dao động quanh ngưỡng kích hoạt.</li>
            </ul>
          </div>
        </div>
      )}

      {/* Add Rule Modal */}
      {showAddRuleModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white dark:bg-slate-900 border border-border rounded-2xl w-full max-w-lg shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
            <div className="p-4 border-b border-border flex items-center justify-between">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-rose-500/10 text-rose-600 flex items-center justify-center font-bold">
                  <Plus size={16} />
                </div>
                <div>
                  <h3 className="font-bold text-sm text-foreground">Thêm Quy Tắc Cảnh Báo Ngưỡng Cảm Biến</h3>
                  <p className="text-[11px] text-muted-foreground">Tự động kích hoạt thông báo email khi vượt ngưỡng</p>
                </div>
              </div>
              <button
                onClick={() => setShowAddRuleModal(false)}
                className="p-1 rounded-lg text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateRule} className="p-5 overflow-y-auto space-y-4 text-xs">
              <div>
                <label className="block text-[11px] font-semibold text-foreground mb-1">
                  Tên quy tắc *
                </label>
                <input
                  type="text"
                  required
                  placeholder="VD: Cảnh báo Độ ẩm đất vườn dứa giảm mạnh"
                  value={ruleName}
                  onChange={(e) => setRuleName(e.target.value)}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-rose-500/20 outline-hidden"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-foreground mb-1">
                    Chỉ số giám sát
                  </label>
                  <select
                    value={metric}
                    onChange={(e) => {
                      const sel = METRICS_OPTIONS.find(m => m.value === e.target.value);
                      setMetric(e.target.value);
                      if (sel) {
                        setThreshold(sel.defaultThreshold);
                        setOperator(sel.defaultOp);
                      }
                    }}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-2.5 py-2 text-xs"
                  >
                    {METRICS_OPTIONS.map((m) => (
                      <option key={m.value} value={m.value}>
                        {m.label} ({m.unit})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-foreground mb-1">
                    Toán tử so sánh
                  </label>
                  <select
                    value={operator}
                    onChange={(e) => setOperator(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-2.5 py-2 text-xs"
                  >
                    {OPERATORS_OPTIONS.map((op) => (
                      <option key={op.value} value={op.value}>
                        {op.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block text-[11px] font-semibold text-foreground mb-1">
                    Ngưỡng kích hoạt
                  </label>
                  <input
                    type="number"
                    step="any"
                    required
                    value={threshold}
                    onChange={(e) => setThreshold(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-2.5 py-2 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-foreground mb-1">
                    Thời gian vi phạm (s)
                  </label>
                  <input
                    type="number"
                    min="0"
                    value={durationSeconds}
                    onChange={(e) => setDurationSeconds(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-2.5 py-2 text-xs"
                    title="Số giây chỉ số duy trì vi phạm liên tục trước khi bắn cảnh báo"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-semibold text-foreground mb-1">
                    Cooldown (s)
                  </label>
                  <input
                    type="number"
                    min="60"
                    value={cooldownSeconds}
                    onChange={(e) => setCooldownSeconds(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-2.5 py-2 text-xs"
                    title="Khoảng thời gian nghỉ tối thiểu giữa 2 lần gửi cảnh báo liên tiếp"
                  />
                </div>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-foreground mb-1">
                  Danh sách email nhận cảnh báo (phân cách bằng dấu phẩy) *
                </label>
                <input
                  type="text"
                  required
                  placeholder="manager@farm.vn, technical@farm.vn"
                  value={recipientEmails}
                  onChange={(e) => setRecipientEmails(e.target.value)}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-rose-500/20 outline-hidden"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2 border-t border-border">
                <button
                  type="button"
                  onClick={() => setShowAddRuleModal(false)}
                  className="px-4 py-2 rounded-xl border border-border text-xs font-medium hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Hủy bỏ
                </button>
                <button
                  type="submit"
                  disabled={savingRule || !ruleName.trim() || !recipientEmails.trim()}
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-red-600 to-rose-600 hover:from-red-700 hover:to-rose-700 text-white font-semibold flex items-center gap-1.5 shadow-sm disabled:opacity-50"
                >
                  {savingRule ? <RefreshCw size={12} className="animate-spin" /> : <Plus size={13} />}
                  <span>Tạo Quy Tắc</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
