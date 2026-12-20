import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate, useSearchParams, Link } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Server, HardDrive, ArrowLeft, RefreshCw, CheckCircle2, XCircle,
  AlertTriangle, Shield, Terminal, Globe, Power, ExternalLink,
  Link2, Unlink, Key, Info, Lock, Copy, Check, Wrench, Clock,
  FileText, ChevronRight, User, Sparkles, ChevronDown, Eye
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../lib/api';
import { notifyMcpToolsChanged, loadAllMcpTools } from '../lib/mcpSync';
import { cn } from '../lib/utils';

export default function McpConnect() {
  const { serverId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  // Route identifier normalization
  const isGoogleDrive = serverId === 'google-drive';
  const isNotion = serverId === 'notion';
  const isCustomServer = !isGoogleDrive && !isNotion;

  // General Loading & State
  const [loading, setLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState(null);
  const [activeSubTab, setActiveSubTab] = useState('overview'); // 'overview' | 'tools' | 'raw'
  const [selectedToolModal, setSelectedToolModal] = useState(null);

  // Server & Connection Data
  const [serverData, setServerData] = useState(null);
  const [connectionInfo, setConnectionInfo] = useState(null);
  const [toolsList, setToolsList] = useState([]);

  // Notion-specific form state
  const [notionTab, setNotionTab] = useState('oauth'); // 'oauth' | 'token'
  const [notionToken, setNotionToken] = useState('');
  const [notionWorkspaceName, setNotionWorkspaceName] = useState('');

  // OAuth Callback Processing Ref
  const isProcessingCallback = useRef(false);

  // Fetch status based on server type
  const fetchStatus = async () => {
    setLoading(true);
    try {
      if (isGoogleDrive) {
        const [statusRes, toolsRes] = await Promise.allSettled([
          api.get('/mcp/google-drive/status'),
          api.get('/mcp/google-drive/tools')
        ]);

        if (statusRes.status === 'fulfilled') {
          const data = statusRes.value?.data || statusRes.value;
          setConnectionInfo(data);
        }
        if (toolsRes.status === 'fulfilled') {
          const tList = toolsRes.value?.data || toolsRes.value || [];
          setToolsList(Array.isArray(tList) ? tList : []);
        }
      } else if (isNotion) {
        const [statusRes, allToolsRes] = await Promise.allSettled([
          api.get('/mcp/notion/status'),
          api.get('/mcp/tools?page=1&page_size=100')
        ]);

        if (statusRes.status === 'fulfilled') {
          const data = statusRes.value?.data || statusRes.value;
          setConnectionInfo(data);
        }
        if (allToolsRes.status === 'fulfilled') {
          const items = allToolsRes.value?.items || allToolsRes.value?.data?.items || [];
          const notionTools = items.filter(t => t.server_id === 'notion' || t.name?.startsWith('notion'));
          setToolsList(notionTools);
        }
      } else {
        // Custom Server from DB
        const serversRes = await api.get('/mcp/servers');
        const list = serversRes.items || serversRes.data?.items || (Array.isArray(serversRes) ? serversRes : []);
        const found = list.find(s => s.id === serverId || s.name === serverId);
        if (found) {
          setServerData(found);
          // Fetch tools for this server
          const allTools = await loadAllMcpTools(api);
          setToolsList(allTools.filter(tool => [String(found.id), found.name?.toLowerCase()].includes(String(tool.server_id).toLowerCase())));
        } else {
          toast.error(`Không tìm thấy MCP Server: ${serverId}`);
        }
      }
    } catch (err) {
      console.error('Error fetching MCP server detail:', err);
      toast.error('Lỗi tải thông tin trạng thái máy chủ MCP');
    } finally {
      setLoading(false);
    }
  };

  // OAuth Callback Handler
  useEffect(() => {
    const code = searchParams.get('code');
    const state = searchParams.get('state');

    if (code && state && !isProcessingCallback.current) {
      isProcessingCallback.current = true;
      // Clean query string immediately to prevent replay
      window.history.replaceState({}, document.title, window.location.pathname);

      const processCallback = async () => {
        setActionLoading(true);
        if (state.startsWith('gauth_') || isGoogleDrive) {
          const toastId = toast.loading('Đang xác thực mã OAuth và cấu hình Google Drive MCP...');
          try {
            const res = await api.post('/mcp/google-drive/callback', { code, state });
            toast.success(
              `Kết nối Google Drive MCP thành công! Tài khoản: ${res.data?.connection?.google_email || 'Google User'}`,
              { id: toastId }
            );
            notifyMcpToolsChanged();
            await fetchStatus();
          } catch (err) {
            toast.error(err.message || 'Xác thực Google OAuth thất bại', { id: toastId });
          } finally {
            setActionLoading(false);
            isProcessingCallback.current = false;
          }
        } else if (isNotion || !state.startsWith('gauth_')) {
          const toastId = toast.loading('Đang trao đổi mã OAuth PKCE với Notion MCP...');
          try {
            const res = await api.post('/mcp/notion/callback', { code, state });
            toast.success(
              `Kết nối Notion Workspace thành công! Khám phá được ${res.data?.tools_count || 0} công cụ.`,
              { id: toastId }
            );
            notifyMcpToolsChanged();
            await fetchStatus();
          } catch (err) {
            toast.error(err.message || 'Xác thực Notion OAuth thất bại', { id: toastId });
          } finally {
            setActionLoading(false);
            isProcessingCallback.current = false;
          }
        }
      };

      processCallback();
      return;
    }

    fetchStatus();
  }, [serverId]);

  // Connection Actions
  const handleConnectGoogle = async () => {
    setActionLoading(true);
    try {
      const redirectUri = `${window.location.origin}/app/mcp-connect/google-drive`;
      const res = await api.post('/mcp/google-drive/authorize', { redirect_uri: redirectUri });
      if (res.data?.authorization_url) {
        toast.loading('Đang chuyển hướng sang Google Accounts để xác thực quyền truy cập...');
        window.location.href = res.data.authorization_url;
      } else {
        throw new Error('Không nhận được URL ủy quyền từ máy chủ');
      }
    } catch (err) {
      toast.error(err.message || 'Lỗi khởi tạo ủy quyền Google OAuth. Kiểm tra GOOGLE_CLIENT_ID.');
      setActionLoading(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    if (!window.confirm('Bạn có chắc chắn muốn ngắt kết nối Google Drive MCP Server không?')) return;
    setActionLoading(true);
    try {
      await api.post('/mcp/google-drive/disconnect');
      toast.success('Đã ngắt kết nối Google Drive MCP thành công');
      setTestResult(null);
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      toast.error(err.message || 'Lỗi khi ngắt kết nối Google Drive');
    } finally {
      setActionLoading(false);
    }
  };

  const handleTestGoogleDrive = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.post('/mcp/google-drive/test', {
        tool_name: 'tools/list',
        arguments: {}
      });
      setTestResult(res.data);
      if (res.data?.status === 'PASS') {
        toast.success(`Google Drive MCP phản hồi thành công (${res.data.latency_ms}ms)`);
      } else if (res.data?.status === 'BLOCKED_PREVIEW') {
        toast('Google Drive MCP yêu cầu quyền Developer Preview', { icon: '🔒' });
      } else {
        toast.error(`Kiểm thử thất bại: ${res.data?.error || 'Lỗi không xác định'}`);
      }
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      setTestResult({
        status: 'FAIL',
        error: err.message || 'Lỗi kết nối tới endpoint',
        latency_ms: 0
      });
      toast.error(err.message || 'Lỗi kiểm thử');
    } finally {
      setTesting(false);
    }
  };

  const handleConnectNotionOAuth = async () => {
    setActionLoading(true);
    try {
      const redirectUri = `${window.location.origin}/app/mcp-connect/notion`;
      const res = await api.post('/mcp/notion/authorize', {
        redirect_uri: redirectUri,
        mcp_server_url: 'https://mcp.notion.com/mcp'
      });
      if (res.data?.authorization_url) {
        toast.loading('Đang chuyển hướng sang Notion để phân quyền Workspace...');
        window.location.href = res.data.authorization_url;
      }
    } catch (err) {
      toast.error(err.message || 'Lỗi khởi tạo Notion OAuth PKCE');
      setActionLoading(false);
    }
  };

  const handleConnectNotionToken = async (e) => {
    e.preventDefault();
    if (!notionToken.trim()) {
      toast.error('Vui lòng nhập Notion Integration Secret');
      return;
    }
    setActionLoading(true);
    const toastId = toast.loading('Đang xác thực Notion Token và kích hoạt MCP Tools...');
    try {
      const res = await api.post('/mcp/notion/connect-token', {
        token: notionToken.trim(),
        workspace_name: notionWorkspaceName.trim() || undefined
      });
      toast.success(
        `Kết nối Notion Workspace thành công! Đã phát hiện ${res.data?.tools_count || 0} công cụ.`,
        { id: toastId }
      );
      setNotionToken('');
      setNotionWorkspaceName('');
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      toast.error(err.message || 'Xác thực token thất bại', { id: toastId });
    } finally {
      setActionLoading(false);
    }
  };

  const handleDisconnectNotion = async () => {
    if (!window.confirm('Bạn có chắc chắn muốn ngắt kết nối Notion Workspace không?')) return;
    setActionLoading(true);
    try {
      await api.post('/mcp/notion/disconnect');
      toast.success('Đã ngắt kết nối Notion MCP Server');
      setTestResult(null);
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      toast.error(err.message || 'Lỗi ngắt kết nối Notion');
    } finally {
      setActionLoading(false);
    }
  };

  const handleTestNotion = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await api.post('/mcp/notion/test', {
        tool_name: 'notion-get-self',
        arguments: {}
      });
      setTestResult(res.data);
      if (res.data?.status === 'PASS') {
        toast.success(`Notion MCP hoạt động bình thường (${res.data.latency_ms}ms)`);
      } else {
        toast.error(`Kiểm thử thất bại: ${res.data?.error || 'Lỗi'}`);
      }
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      setTestResult({
        status: 'FAIL',
        error: err.message || 'Lỗi gọi MCP',
        latency_ms: 0
      });
      toast.error(err.message || 'Kiểm thử Notion thất bại');
    } finally {
      setTesting(false);
    }
  };

  const handleDiscoverCustomServer = async () => {
    if (!serverData) return;
    setActionLoading(true);
    try {
      const res = await api.post(`/mcp/servers/${serverData.id}/discover`);
      toast.success(`Đã đồng bộ ${res.data?.length || 0} công cụ từ MCP Server`);
      notifyMcpToolsChanged();
      await fetchStatus();
    } catch (err) {
      toast.error(err.message || 'Lỗi đồng bộ công cụ');
    } finally {
      setActionLoading(false);
    }
  };

  // Status computation for Google Drive
  const isGoogleConnected = Boolean(
    connectionInfo && (
      connectionInfo.connected ||
      connectionInfo.has_drive_access ||
      connectionInfo.drive_status === 'CONNECTED' ||
      connectionInfo.drive_status === 'BLOCKED_PREVIEW' ||
      connectionInfo.is_connected
    )
  );
  const isGoogleBlockedPreview =
    testResult?.status === 'BLOCKED_PREVIEW' ||
    connectionInfo?.drive_status === 'BLOCKED_PREVIEW';

  // Status computation for Notion
  const isNotionConnected = Boolean(
    connectionInfo && (
      connectionInfo.connected ||
      connectionInfo.connection_status === 'CONNECTED'
    )
  );

  // Status computation for Custom Server
  const isCustomConnected = Boolean(
    serverData && (
      serverData.connection_status === 'CONNECTED' ||
      (serverData.enabled && serverData.connection_status !== 'ERROR')
    )
  );

  return (
    <div className="max-w-[1400px] mx-auto px-4 py-6 space-y-6">
      {/* Breadcrumb Navigation & Top Bar */}
      <div className="agri-page-heading flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <button
            onClick={() => navigate('/app/mcp-workspace')}
            className="p-2 rounded-xl border border-border/70 hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors"
            title="Quay lại danh sách Máy chủ MCP"
          >
            <ArrowLeft size={18} />
          </button>
          <div>
            <div className="flex items-center gap-2 text-xs text-muted-foreground mb-1">
              <Link to="/app/mcp-workspace" className="hover:text-primary transition-colors">
                Quản lý MCP
              </Link>
              <ChevronRight size={12} />
              <span>Kết nối Máy chủ</span>
              <ChevronRight size={12} />
              <span className="font-semibold text-foreground">
                {isGoogleDrive ? 'Google Drive MCP' : (isNotion ? 'Notion Workspace MCP' : (serverData?.name || serverId))}
              </span>
            </div>
            <h1 className="text-xl font-bold tracking-tight text-foreground flex items-center gap-2">
              {isGoogleDrive ? (
                <>
                  <div className="w-7 h-7 rounded-lg bg-blue-600 text-white flex items-center justify-center">
                    <HardDrive size={16} />
                  </div>
                  Google Drive MCP Server (Official Hosted)
                </>
              ) : isNotion ? (
                <>
                  <div className="w-7 h-7 rounded-lg bg-slate-900 text-white dark:bg-white dark:text-slate-900 flex items-center justify-center font-serif font-bold text-sm">
                    N
                  </div>
                  Notion Workspace MCP Server
                </>
              ) : (
                <>
                  <div className="w-7 h-7 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
                    <Server size={16} />
                  </div>
                  {serverData?.name || 'Máy chủ MCP'}
                </>
              )}
            </h1>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={fetchStatus}
            disabled={loading || actionLoading}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border/60 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin' : ''} />
            <span>Làm mới</span>
          </button>
          <button
            onClick={() => navigate('/app/mcp-workspace')}
            className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-foreground text-xs font-semibold transition-colors"
          >
            Về Danh sách MCP
          </button>
        </div>
      </div>

      {loading && !connectionInfo && !serverData ? (
        <div className="py-20 flex flex-col items-center justify-center gap-3 text-muted-foreground text-sm">
          <RefreshCw size={24} className="animate-spin text-primary" />
          <span>Đang tải thông tin kết nối MCP...</span>
        </div>
      ) : (
        <>
          {/* ========================================================================= */}
          {/* 1. GOOGLE DRIVE MCP CONNECTION PAGE */}
          {/* ========================================================================= */}
          {isGoogleDrive && (
            <div className="space-y-6">
              {/* Status Header Hero */}
              <div className={cn(
                "p-6 rounded-2xl border transition-all duration-200 shadow-sm",
                isGoogleConnected
                  ? "border-blue-500/30 bg-gradient-to-br from-blue-50/50 via-white to-slate-50 dark:from-blue-950/20 dark:via-slate-900 dark:to-slate-950"
                  : "border-border/70 bg-white dark:bg-slate-900"
              )}>
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
                  <div className="flex items-start sm:items-center gap-4">
                    <div className="relative shrink-0">
                      <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-500 to-blue-700 text-white flex items-center justify-center shadow-md">
                        <HardDrive size={32} />
                      </div>
                      {isGoogleConnected && (
                        <span className="absolute -bottom-1 -right-1 flex h-4 w-4">
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                          <span className="relative inline-flex rounded-full h-4 w-4 bg-blue-500 border-2 border-white dark:border-slate-900"></span>
                        </span>
                      )}
                    </div>
                    <div className="space-y-1">
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <h2 className="text-lg font-bold text-foreground">Google Drive MCP Server</h2>
                        <span className={cn(
                          "px-2.5 py-0.5 rounded-full text-xs font-semibold border flex items-center gap-1",
                          isGoogleConnected
                            ? (isGoogleBlockedPreview
                                ? "bg-amber-500/10 text-amber-700 dark:text-amber-400 border-amber-500/20"
                                : "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20")
                            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-border"
                        )}>
                          {isGoogleConnected ? (
                            isGoogleBlockedPreview ? (
                              <>
                                <AlertTriangle size={12} />
                                <span>CẦN EARLY ACCESS PREVIEW</span>
                              </>
                            ) : (
                              <>
                                <CheckCircle2 size={12} />
                                <span>ĐÃ KẾT NỐI (CONNECTED)</span>
                              </>
                            )
                          ) : (
                            <>
                              <Power size={12} />
                              <span>CHƯA KẾT NỐI (DISCONNECTED)</span>
                            </>
                          )}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[11px] bg-blue-500/10 text-blue-700 dark:text-blue-400 font-mono border border-blue-500/20">
                          Official Hosted
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        Tích hợp giao thức Model Context Protocol cho phép Farm AI Agent tìm kiếm tài liệu agronomy, đọc tài liệu PDF nghiên cứu dứa MD2 và truy xuất bảng tính Google Sheets lưu trữ trên Drive.
                      </p>
                    </div>
                  </div>

                  {/* Actions Button Bar */}
                  <div className="flex items-center gap-2.5 flex-wrap">
                    {isGoogleConnected ? (
                      <>
                        <button
                          onClick={handleTestGoogleDrive}
                          disabled={testing}
                          className="flex items-center gap-2 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
                        >
                          <RefreshCw size={13} className={testing ? "animate-spin" : ""} />
                          <span>{testing ? 'Đang kiểm tra...' : 'Kiểm tra phiên (Health Check)'}</span>
                        </button>
                        <button
                          onClick={handleConnectGoogle}
                          disabled={actionLoading}
                          title="Ủy quyền lại với Google Cloud"
                          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
                        >
                          <Link2 size={13} />
                          <span>Tái kết nối (Reconnect)</span>
                        </button>
                        <button
                          onClick={handleDisconnectGoogle}
                          disabled={actionLoading}
                          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-rose-500/30 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 text-xs font-medium transition-colors"
                        >
                          <Unlink size={13} />
                          <span>Ngắt kết nối</span>
                        </button>
                      </>
                    ) : (
                      <button
                        onClick={handleConnectGoogle}
                        disabled={actionLoading}
                        className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-blue-700 hover:from-blue-700 hover:to-blue-800 text-white text-xs font-semibold shadow-md transition-all hover:shadow-lg disabled:opacity-50"
                      >
                        <Link2 size={15} />
                        <span>{actionLoading ? 'Đang chuyển hướng OAuth...' : 'Bắt đầu Kết nối & Ủy quyền (Connect)'}</span>
                      </button>
                    )}
                  </div>
                </div>

                {/* Account & Metadata Grid (When Connected) */}
                {isGoogleConnected && (
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-4 pt-5 mt-5 border-t border-border/50 text-xs">
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground flex items-center gap-1.5">
                        <User size={12} className="text-blue-500" /> Tài khoản Google:
                      </span>
                      <div className="font-semibold text-foreground truncate" title={connectionInfo?.google_email}>
                        {connectionInfo?.google_email || 'Google User'}
                      </div>
                      <p className="text-[10px] text-muted-foreground truncate">
                        {connectionInfo?.google_name || 'Đã cấp quyền OAuth 2.0'}
                      </p>
                    </div>

                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground flex items-center gap-1.5">
                        <Globe size={12} className="text-primary" /> Endpoint MCP:
                      </span>
                      <div className="font-mono text-foreground truncate text-[11px]" title="drivemcp.googleapis.com/mcp/v1">
                        drivemcp.googleapis.com
                      </div>
                      <p className="text-[10px] text-muted-foreground font-mono">
                        streamable_http
                      </p>
                    </div>

                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground flex items-center gap-1.5">
                        <Clock size={12} className="text-amber-500" /> Thời hạn Access Token:
                      </span>
                      <div className="font-medium text-foreground">
                        {connectionInfo?.token_expires_at
                          ? new Date(connectionInfo.token_expires_at).toLocaleTimeString('vi-VN')
                          : '1 giờ (Auto-Refresh)'}
                      </div>
                      <p className="text-[10px] text-muted-foreground">
                        Tự động làm mới bằng Refresh Token
                      </p>
                    </div>

                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground flex items-center gap-1.5">
                        <Wrench size={12} className="text-emerald-500" /> Số công cụ (Tools):
                      </span>
                      <div className="font-semibold text-foreground">
                        {toolsList.length || connectionInfo?.drive_tools_count || 8} công cụ
                      </div>
                      <p className="text-[10px] text-muted-foreground">
                        Sẵn sàng cho Farm AI Agent
                      </p>
                    </div>

                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground flex items-center gap-1.5">
                        <Shield size={12} className="text-purple-500" /> Quyền truy cập (Scopes):
                      </span>
                      <div className="font-medium text-foreground truncate">
                        drive.readonly, drive.file
                      </div>
                      <p className="text-[10px] text-muted-foreground">
                        Bảo mật cấp OAuth 2.0 Web Client
                      </p>
                    </div>
                  </div>
                )}
              </div>

              {/* Developer Preview Early Access Notice Banner */}
              {isGoogleBlockedPreview && (
                <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-950 dark:text-amber-200 flex items-start gap-3">
                  <AlertTriangle size={20} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
                  <div className="space-y-1.5 flex-1 leading-relaxed">
                    <p className="font-bold text-[13px] text-amber-900 dark:text-amber-300">
                      Google Drive MCP Server yêu cầu quyền Developer Preview (Early Access)
                    </p>
                    <p className="text-[11px] text-amber-800/90 dark:text-amber-300/80">
                      Tài khoản Google và luồng OAuth đã kết nối thành công. Tuy nhiên, endpoint <code>https://drivemcp.googleapis.com/mcp/v1</code> hiện trả về HTTP 403 do Google Cloud Project của bạn chưa được Google Workspace Developer Preview phê duyệt.
                    </p>
                    <div className="flex items-center gap-4 pt-1 flex-wrap">
                      <a
                        href="https://developers.google.com/workspace/preview"
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-semibold text-xs shadow-xs"
                      >
                        <ExternalLink size={12} /> Đăng ký Developer Preview tại Google
                      </a>
                      <span className="text-[11px] text-muted-foreground">
                        ℹ️ Trong thời gian chờ duyệt, tính năng gửi cảnh báo Email qua Gmail API vẫn hoạt động 100%!
                      </span>
                    </div>
                  </div>
                </div>
              )}

              {/* Live Test Console Output */}
              {testResult && (
                <div className="p-4 rounded-xl bg-slate-900 text-slate-100 space-y-2 text-xs font-mono shadow-md border border-slate-800">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-2 font-bold">
                      <span className={cn(
                        "w-2.5 h-2.5 rounded-full",
                        testResult.status === 'PASS' ? "bg-emerald-400" : (testResult.status === 'BLOCKED_PREVIEW' ? "bg-amber-400" : "bg-rose-400")
                      )} />
                      Kết quả kiểm tra Endpoint: {testResult.status} ({testResult.endpoint || 'drivemcp.googleapis.com'})
                    </span>
                    <span className="text-slate-400">Độ trễ phản hồi: {testResult.latency_ms}ms</span>
                  </div>
                  <div className="p-3 rounded-lg bg-slate-950 text-slate-300 max-h-44 overflow-y-auto text-[11px] whitespace-pre-wrap leading-relaxed">
                    {testResult.error ? `Chi tiết lỗi: ${testResult.error}` : (testResult.preview_status_message || JSON.stringify(testResult, null, 2))}
                  </div>
                </div>
              )}

              {/* Available Tools Catalog Section */}
              <div className="space-y-4">
                <div className="flex items-center justify-between">
                  <div>
                    <h3 className="text-sm font-bold text-foreground flex items-center gap-2">
                      <Wrench size={16} className="text-primary" />
                      Danh mục Công cụ Khả dụng ({toolsList.length || 8})
                    </h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Các tool được công bố chính thức bởi Google Drive MCP Server mà Farm AI Agent được phép kích hoạt.
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {(toolsList.length > 0 ? toolsList : [
                    { name: 'gdrive-search-files', remote_tool_name: 'search_files', description: 'Tìm kiếm tệp tin và thư mục trên Google Drive theo tên hoặc nội dung truy vấn.', category: 'Google Drive', mutating: false },
                    { name: 'gdrive-read-file-content', remote_tool_name: 'read_file_content', description: 'Đọc nội dung tệp tin văn bản, tài liệu, Google Docs hoặc bảng tính Google Sheets.', category: 'Google Drive', mutating: false },
                    { name: 'gdrive-get-file-metadata', remote_tool_name: 'get_file_metadata', description: 'Lấy metadata chi tiết (kích thước, MIME type, ngày sửa đổi, quyền chia sẻ) của tệp tin.', category: 'Google Drive', mutating: false },
                    { name: 'gdrive-list-folders', remote_tool_name: 'list_folders', description: 'Liệt kê danh sách thư mục và cây phân cấp dữ liệu trên Google Drive.', category: 'Google Drive', mutating: false },
                    { name: 'gdrive-create-file', remote_tool_name: 'create_file', description: 'Tạo tệp tin mới hoặc lưu kết quả phân tích nông học lên Google Drive (Yêu cầu xác nhận 2 bước).', category: 'Google Drive', mutating: true },
                    { name: 'gdrive-update-file', remote_tool_name: 'update_file', description: 'Cập nhật nội dung tệp tin hiện hữu trên Google Drive (Yêu cầu xác nhận 2 bước).', category: 'Google Drive', mutating: true },
                    { name: 'gdrive-copy-file', remote_tool_name: 'copy_file', description: 'Sao chép tệp mẫu hoặc bảng tính sang thư mục làm việc mới.', category: 'Google Drive', mutating: true },
                    { name: 'gdrive-list-comments', remote_tool_name: 'list_comments', description: 'Truy xuất bình luận và ghi chú phản hồi của chuyên gia nông học trong tài liệu.', category: 'Google Drive', mutating: false },
                  ]).map((tool, idx) => {
                    const isMutating = tool.mutating || tool.metadata_config?.is_mutating || ['create_file', 'update_file', 'copy_file'].includes(tool.remote_tool_name);
                    return (
                      <div
                        key={idx}
                        className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs hover:border-primary/40 transition-all flex flex-col justify-between space-y-3"
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-mono font-bold text-xs text-foreground truncate">
                              {tool.remote_tool_name || tool.name}
                            </span>
                            <span className={cn(
                              "px-2 py-0.5 rounded text-[10px] font-semibold shrink-0",
                              isMutating
                                ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border border-amber-500/20"
                                : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20"
                            )}>
                              {isMutating ? 'Ghi (Mutating)' : 'Đọc (Read-only)'}
                            </span>
                          </div>
                          <p className="text-xs text-muted-foreground line-clamp-2 leading-relaxed">
                            {tool.description}
                          </p>
                        </div>

                        <div className="pt-2.5 border-t border-border/40 flex items-center justify-between text-[11px] text-muted-foreground">
                          <span className="font-mono">Google Drive MCP</span>
                          <button
                            onClick={() => setSelectedToolModal(tool)}
                            className="text-primary hover:underline font-medium flex items-center gap-1"
                          >
                            <Eye size={12} /> Schema
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Instructions and Security Accordion */}
              <div className="p-5 rounded-2xl border border-border/60 bg-slate-50 dark:bg-slate-900/50 space-y-3 text-xs text-muted-foreground">
                <div className="flex items-center gap-2 font-bold text-foreground">
                  <Shield size={16} className="text-primary" /> Tiêu chuẩn An toàn và Bảo mật Dữ liệu
                </div>
                <ul className="list-disc pl-5 space-y-1.5 leading-relaxed">
                  <li><strong>Bảo mật Token:</strong> Access Token và Refresh Token được mã hóa đối xứng AES-256 (Fernet) trước khi lưu trữ vào cơ sở dữ liệu. Không bao giờ gửi lộ token lên giao diện trình duyệt.</li>
                  <li><strong>Cách ly người dùng (Tenant Isolation):</strong> Mọi phiên kết nối gắn chặt với tài khoản người dùng đăng nhập hiện tại. Công cụ và quyền truy cập Drive không bị chia sẻ chéo giữa các tài khoản khác nhau.</li>
                  <li><strong>Giao thức Streamable HTTP:</strong> Tận dụng chuẩn truyền thông stream của giao thức Model Context Protocol (MCP 2026-07-28), tối ưu hóa độ trễ khi Agent triệu gọi công cụ.</li>
                </ul>
              </div>
            </div>
          )}

          {/* ========================================================================= */}
          {/* 2. NOTION MCP CONNECTION PAGE */}
          {/* ========================================================================= */}
          {isNotion && (
            <div className="space-y-6">
              <div className={cn(
                "p-6 rounded-2xl border transition-all duration-200 shadow-sm",
                isNotionConnected
                  ? "border-emerald-500/30 bg-gradient-to-br from-emerald-50/50 via-white to-slate-50 dark:from-emerald-950/20 dark:via-slate-900 dark:to-slate-950"
                  : "border-border/70 bg-white dark:bg-slate-900"
              )}>
                <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
                  <div className="flex items-start sm:items-center gap-4">
                    <div className="w-16 h-16 rounded-2xl bg-slate-950 text-white dark:bg-white dark:text-slate-950 flex items-center justify-center font-serif font-bold text-3xl shadow-md shrink-0">
                      N
                    </div>
                    <div className="space-y-1">
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <h2 className="text-lg font-bold text-foreground">Notion Workspace MCP Server</h2>
                        <span className={cn(
                          "px-2.5 py-0.5 rounded-full text-xs font-semibold border flex items-center gap-1",
                          isNotionConnected
                            ? "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border-emerald-500/20"
                            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-border"
                        )}>
                          {isNotionConnected ? (
                            <>
                              <CheckCircle2 size={12} />
                              <span>ĐÃ KẾT NỐI (CONNECTED)</span>
                            </>
                          ) : (
                            <>
                              <Power size={12} />
                              <span>CHƯA KẾT NỐI (DISCONNECTED)</span>
                            </>
                          )}
                        </span>
                        <span className="px-2 py-0.5 rounded-full text-[11px] bg-slate-100 dark:bg-slate-800 font-mono text-muted-foreground border border-border">
                          Streamable HTTP
                        </span>
                      </div>
                      <p className="text-xs text-muted-foreground leading-relaxed max-w-2xl">
                        Kết nối cơ sở dữ liệu Notion Workspace để Farm AI Agent đồng bộ tài liệu, nhật ký canh tác và quy trình nông nghiệp thông minh.
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2.5 flex-wrap">
                    {isNotionConnected ? (
                      <>
                        <button
                          onClick={handleTestNotion}
                          disabled={testing}
                          className="flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
                        >
                          <RefreshCw size={13} className={testing ? "animate-spin" : ""} />
                          <span>{testing ? 'Đang kiểm tra...' : 'Kiểm tra phiên (Health Check)'}</span>
                        </button>
                        <button
                          onClick={handleDisconnectNotion}
                          disabled={actionLoading}
                          className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-rose-500/30 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 text-xs font-medium transition-colors"
                        >
                          <Unlink size={13} />
                          <span>Ngắt kết nối</span>
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>

                {/* Connected Metadata */}
                {isNotionConnected && (
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-5 mt-5 border-t border-border/50 text-xs">
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Workspace:</span>
                      <div className="font-semibold text-foreground truncate">
                        {connectionInfo?.workspace_name || 'Notion Workspace'}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Bot User ID:</span>
                      <div className="font-mono text-foreground truncate text-[11px]">
                        {connectionInfo?.bot_id || 'Auto-Provisioned'}
                      </div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Công cụ khả dụng:</span>
                      <div className="font-semibold text-emerald-600 dark:text-emerald-400">
                        {toolsList.length || connectionInfo?.tools_count || 3} tools
                      </div>
                    </div>
                    <div className="space-y-1">
                      <span className="text-[11px] text-muted-foreground">Phương thức:</span>
                      <div className="font-medium text-foreground">
                        {connectionInfo?.auth_method === 'INTERNAL_TOKEN' ? 'Internal Token' : 'OAuth 2.0 PKCE'}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              {/* Not Connected Auth Flow Cards */}
              {!isNotionConnected && (
                <div className="p-6 rounded-2xl border border-border/60 bg-white dark:bg-slate-900 space-y-5">
                  <div className="flex items-center gap-2 border-b border-border/50 pb-3">
                    <button
                      onClick={() => setNotionTab('oauth')}
                      className={cn(
                        "px-4 py-2 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1.5",
                        notionTab === 'oauth'
                          ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <Globe size={14} /> OAuth 2.0 PKCE (Khuyến nghị)
                    </button>
                    <button
                      onClick={() => setNotionTab('token')}
                      className={cn(
                        "px-4 py-2 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1.5",
                        notionTab === 'token'
                          ? "bg-slate-900 text-white dark:bg-white dark:text-slate-900"
                          : "text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <Key size={14} /> Nhập Token Bí mật (Internal Integration)
                    </button>
                  </div>

                  {notionTab === 'oauth' ? (
                    <div className="space-y-4 max-w-xl">
                      <p className="text-xs text-muted-foreground leading-relaxed">
                        Ủy quyền nhanh chóng và an toàn qua chuẩn <strong>OAuth 2.0 với PKCE (RFC 7636)</strong> và tự động khám phá metadata RFC 9470 từ Notion. Bạn sẽ được chọn trang cụ thể mà Agent được phép đọc/ghi.
                      </p>
                      <button
                        onClick={handleConnectNotionOAuth}
                        disabled={actionLoading}
                        className="flex items-center gap-2 px-6 py-2.5 rounded-xl bg-slate-900 text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100 text-xs font-semibold shadow-md transition-all disabled:opacity-50"
                      >
                        <Link2 size={15} />
                        <span>{actionLoading ? 'Đang chuyển hướng sang Notion...' : 'Ủy quyền Notion qua OAuth 2.0 PKCE'}</span>
                      </button>
                    </div>
                  ) : (
                    <form onSubmit={handleConnectNotionToken} className="space-y-4 max-w-xl">
                      <div className="space-y-1.5">
                        <label className="text-xs font-semibold text-foreground flex items-center gap-1">
                          <Key size={13} className="text-primary" /> Notion Integration Secret Token:
                        </label>
                        <input
                          type="password"
                          value={notionToken}
                          onChange={(e) => setNotionToken(e.target.value)}
                          placeholder="ntn_... hoặc secret_..."
                          className="w-full h-10 px-3.5 bg-slate-50 dark:bg-slate-800/80 border border-border rounded-xl text-xs font-mono outline-none focus:ring-2 focus:ring-primary/40"
                          required
                        />
                        <p className="text-[11px] text-muted-foreground">
                          Lấy token tại <a href="https://www.notion.so/my-integrations" target="_blank" rel="noreferrer" className="underline text-primary">notion.so/my-integrations</a> và chia sẻ quyền truy cập trang cho Integration này.
                        </p>
                      </div>

                      <div className="space-y-1.5">
                        <label className="text-xs font-semibold text-foreground">
                          Tên Workspace (Tùy chọn):
                        </label>
                        <input
                          type="text"
                          value={notionWorkspaceName}
                          onChange={(e) => setNotionWorkspaceName(e.target.value)}
                          placeholder="VD: Smart Farm MD2 Docs"
                          className="w-full h-10 px-3.5 bg-slate-50 dark:bg-slate-800/80 border border-border rounded-xl text-xs outline-none focus:ring-2 focus:ring-primary/40"
                        />
                      </div>

                      <button
                        type="submit"
                        disabled={actionLoading || !notionToken.trim()}
                        className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white hover:bg-primary-hover text-xs font-semibold shadow-xs disabled:opacity-50"
                      >
                        <Link2 size={14} />
                        <span>{actionLoading ? 'Đang xác thực Token...' : 'Lưu & Kích hoạt Notion MCP'}</span>
                      </button>
                    </form>
                  )}
                </div>
              )}
            </div>
          )}

          {/* ========================================================================= */}
          {/* 3. CUSTOM SERVER CONNECTION PAGE */}
          {/* ========================================================================= */}
          {isCustomServer && (
            <div className="space-y-6">
              <div className="p-6 rounded-2xl border border-border/70 bg-white dark:bg-slate-900 shadow-sm space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div className="flex items-center gap-3">
                    <div className="w-12 h-12 rounded-xl bg-primary/10 text-primary flex items-center justify-center font-bold">
                      <Server size={24} />
                    </div>
                    <div>
                      <h2 className="text-lg font-bold text-foreground flex items-center gap-2">
                        {serverData?.name}
                        <span className={cn(
                          "px-2.5 py-0.5 rounded-full text-xs font-semibold border",
                          isCustomConnected
                            ? "bg-emerald-500/10 text-emerald-600 border-emerald-500/20"
                            : "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-border"
                        )}>
                          {serverData?.connection_status || 'DISCONNECTED'}
                        </span>
                      </h2>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        {serverData?.description || 'Máy chủ dịch vụ tích hợp Farm AIoT'}
                      </p>
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={handleDiscoverCustomServer}
                      disabled={actionLoading}
                      className="flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-white hover:bg-primary-hover text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
                    >
                      <RefreshCw size={13} className={actionLoading ? "animate-spin" : ""} />
                      <span>{actionLoading ? 'Đang đồng bộ...' : 'Đồng bộ Tools & Kết nối'}</span>
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-4 border-t border-border/50 text-xs font-mono">
                  <div>
                    <span className="text-muted-foreground">Transport:</span>
                    <div className="font-semibold text-foreground">{serverData?.transport}</div>
                  </div>
                  {serverData?.transport === 'stdio' ? (
                    <div className="sm:col-span-2">
                      <span className="text-muted-foreground">Command:</span>
                      <div className="font-semibold text-foreground truncate">{serverData?.command} {serverData?.args?.join(' ')}</div>
                    </div>
                  ) : (
                    <div className="sm:col-span-2">
                      <span className="text-muted-foreground">Endpoint:</span>
                      <div className="font-semibold text-foreground truncate">{serverData?.endpoint_url}</div>
                    </div>
                  )}
                </div>
              </div>

              {/* Tools from this custom server */}
              <div className="space-y-3">
                <h3 className="text-sm font-bold text-foreground flex items-center gap-2">
                  <Wrench size={16} className="text-primary" />
                  Công cụ đã phát hiện ({toolsList.length})
                </h3>
                {toolsList.length === 0 ? (
                  <div className="p-8 text-center text-xs text-muted-foreground border border-dashed border-border rounded-xl">
                    Chưa có công cụ nào được phát hiện từ máy chủ này. Nhấn "Đồng bộ Tools & Kết nối" để khám phá danh sách tools.
                  </div>
                ) : (
                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {toolsList.map(t => (
                      <div key={t.id} className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-2">
                        <div className="font-bold text-xs text-foreground font-mono">{t.name}</div>
                        <p className="text-xs text-muted-foreground line-clamp-2">{t.description}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}

      {/* Tool Schema Modal */}
      <AnimatePresence>
        {selectedToolModal && (
          <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
            <motion.div
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.95 }}
              className="w-full max-w-2xl bg-white dark:bg-slate-900 rounded-2xl shadow-xl border border-border overflow-hidden"
            >
              <div className="p-5 border-b border-border/50 flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Wrench size={18} className="text-primary" />
                  <h3 className="font-bold text-sm text-foreground">
                    Schema: {selectedToolModal.remote_tool_name || selectedToolModal.name}
                  </h3>
                </div>
                <button
                  onClick={() => setSelectedToolModal(null)}
                  className="p-1 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground"
                >
                  ✕
                </button>
              </div>

              <div className="p-5 space-y-4 max-h-[70vh] overflow-y-auto text-xs">
                <div>
                  <span className="font-semibold text-foreground">Mô tả:</span>
                  <p className="text-muted-foreground mt-1 leading-relaxed">{selectedToolModal.description}</p>
                </div>

                <div>
                  <span className="font-semibold text-foreground">Input Schema (JSON Schema):</span>
                  <pre className="p-3 mt-1.5 rounded-xl bg-slate-950 text-slate-200 font-mono text-[11px] overflow-x-auto">
                    {JSON.stringify(selectedToolModal.input_schema || { type: 'object', properties: {} }, null, 2)}
                  </pre>
                </div>
              </div>

              <div className="p-4 border-t border-border/50 bg-slate-50 dark:bg-slate-800/50 flex justify-end">
                <button
                  onClick={() => setSelectedToolModal(null)}
                  className="px-4 py-2 rounded-xl bg-slate-900 text-white dark:bg-white dark:text-slate-900 text-xs font-semibold"
                >
                  Đóng
                </button>
              </div>
            </motion.div>
          </div>
        )}
      </AnimatePresence>
    </div>
  );
}
