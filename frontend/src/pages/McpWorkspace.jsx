import React, { useState, useEffect, useMemo, useRef } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Server, Wrench, ListChecks, Play, RefreshCw, Plus, Search,
  CheckCircle2, XCircle, Clock, AlertTriangle, Shield, Terminal,
  Globe, Power, Eye, Filter, Code2, ArrowUpRight, Cpu, Layers,
  ChevronRight, Sparkles, Send, Check, AlertCircle, Copy,
  BookOpen, ExternalLink, Link2, Unlink, FileText, Key, Info, Lock, HelpCircle,
  Mail, HardDrive, Table, Activity, BarChart2
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import toast from 'react-hot-toast';
import api from '../lib/api';
import { loadAllMcpTools, notifyMcpToolsChanged, MCP_TOOLS_CHANGED } from '../lib/mcpSync';
import { mcpToolStats, isMcpToolAvailable } from '../lib/mcpAvailability';
import { rememberMcpOAuthProvider, consumeMcpOAuthProvider } from '../lib/mcpOAuthReturn';
import { cn } from '../lib/utils';
import LatencyWaterfallChart from '../components/LatencyWaterfallChart';
import {
  getLocalizedTool,
  isGoogleDriveTool,
  isNotionTool,
  isInternalTool,
  isExternalTool,
  STATUS_LABELS,
} from '../lib/mcpToolLocalization';

const PROTOCOL_VERSION = "2026-07-28";
const SDK_VERSION = "v1.30.0";

const StatusBadge = ({ status }) => {
  const styles = {
    SUCCESS: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20",
    CONNECTED: "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20",
    FAILED: "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20",
    ERROR: "bg-rose-500/10 text-rose-600 dark:text-rose-400 border-rose-500/20",
    RUNNING: "bg-primary/10 text-primary border-primary/20",
    TIMEOUT: "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20",
    BLOCKED_PREVIEW: "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20",
    PENDING: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-slate-200 dark:border-slate-700",
    DISCONNECTED: "bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border-slate-200 dark:border-slate-700",
  };

  const icons = {
    SUCCESS: <CheckCircle2 size={13} />,
    CONNECTED: <CheckCircle2 size={13} />,
    FAILED: <XCircle size={13} />,
    ERROR: <XCircle size={13} />,
    RUNNING: <RefreshCw size={13} className="animate-spin" />,
    TIMEOUT: <Clock size={13} />,
    BLOCKED_PREVIEW: <AlertTriangle size={13} />,
    PENDING: <Clock size={13} />,
    DISCONNECTED: <Power size={13} />,
  };

  const normalized = status ? status.toUpperCase() : 'PENDING';
  const style = styles[normalized] || styles.PENDING;
  const icon = icons[normalized] || icons.PENDING;
  const labelText = STATUS_LABELS[normalized] || normalized;

  return (
    <span className={cn("inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border", style)}>
      {icon}
      <span>{labelText}</span>
    </span>
  );
};

const NotionMcpCard = ({
  notionConn,
  loadingNotion,
  testingNotion,
  notionTestResult,
  onConnect,
  onNavigateToConnect,
  onOpenSettings,
  onDisconnect,
  onTest,
  onViewTools,
  notionToolsCount = 0,
}) => {
  const isConnected = Boolean(notionConn && (notionConn.connected || notionConn.connection_status === 'CONNECTED'));
  const effectiveToolsCount = notionConn?.tools_count || notionToolsCount;

  return (
    <div className={cn(
      "p-5 rounded-2xl border transition-all duration-200 shadow-xs space-y-4",
      isConnected
        ? "border-emerald-500/30 bg-gradient-to-br from-emerald-50/40 via-white to-slate-50/50 dark:from-emerald-950/20 dark:via-slate-900/90 dark:to-slate-950/80"
        : "border-border/70 bg-gradient-to-br from-slate-50 to-white dark:from-slate-900/90 dark:to-slate-950/80"
    )}>
      {/* Header bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="relative">
            <div className="w-11 h-11 rounded-xl bg-slate-950 text-white dark:bg-white dark:text-slate-950 flex items-center justify-center font-bold text-xl font-serif shadow-sm">
              N
            </div>
            {isConnected && (
              <span className="absolute -bottom-0.5 -right-0.5 flex h-3.5 w-3.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3.5 w-3.5 bg-emerald-500 border-2 border-white dark:border-slate-900"></span>
              </span>
            )}
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-bold text-sm text-foreground">Notion MCP Server (Official Hosted)</h3>
              <StatusBadge status={isConnected ? 'CONNECTED' : (loadingNotion ? 'RUNNING' : 'DISCONNECTED')} />
              {isConnected && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-400 border border-emerald-500/20 flex items-center gap-1">
                  <Shield size={10} />
                  Phiên hoạt động (Auto-Managed)
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Tích hợp tài nguyên Notion Workspace qua <strong>Streamable HTTP</strong> & OAuth 2.0 PKCE.
            </p>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-2 flex-wrap sm:flex-nowrap">
          {isConnected ? (
            <>
              <button
                onClick={onNavigateToConnect || onConnect}
                title="Xem chi tiết và cấu hình kết nối Notion MCP"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-semibold transition-colors"
              >
                <ExternalLink size={13} />
                <span>Chi tiết kết nối</span>
              </button>
              <button
                onClick={() => onTest('notion-get-self')}
                disabled={testingNotion}
                title="Kiểm tra kết nối và tính sẵn sàng của phiên làm việc"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
              >
                <RefreshCw size={12} className={testingNotion ? "animate-spin" : ""} />
                <span>{testingNotion ? 'Đang kiểm tra...' : 'Health Check'}</span>
              </button>
              <button
                onClick={onViewTools}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
              >
                <Wrench size={13} className="text-amber-500" />
                <span>Tools ({effectiveToolsCount})</span>
              </button>
              <button
                onClick={onDisconnect}
                disabled={loadingNotion}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-500/30 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 text-xs font-medium transition-colors"
              >
                <Unlink size={13} />
                <span>Ngắt</span>
              </button>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={onNavigateToConnect || onConnect}
                className="flex items-center gap-2 bg-slate-950 text-white hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100 px-4 py-2 rounded-xl text-xs font-semibold shadow-xs transition-colors"
              >
                <Link2 size={14} />
                <span>Connect Notion</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Comprehensive Metadata Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3 pt-3 border-t border-border/50 text-xs">
        {/* Workspace */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Globe size={11} /> Workspace:
          </span>
          <div className="font-semibold text-foreground truncate flex items-center gap-1.5">
            {notionConn?.workspace_icon ? (
              <img src={notionConn.workspace_icon} alt="" className="w-3.5 h-3.5 rounded object-cover shrink-0" />
            ) : null}
            <span className="truncate" title={notionConn?.workspace_name || 'Chưa liên kết'}>
              {notionConn?.workspace_name || 'Chưa liên kết'}
            </span>
          </div>
          {notionConn?.workspace_id && (
            <p className="text-[10px] text-muted-foreground font-mono truncate" title={notionConn.workspace_id}>
              ID: {notionConn.workspace_id.slice(0, 10)}...
            </p>
          )}
        </div>

        {/* User / Bot Identity */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Lock size={11} /> Tài khoản ủy quyền:
          </span>
          <div className="font-medium text-foreground truncate text-[11px]">
            {notionConn?.email_domain ? `@${notionConn.email_domain}` : (notionConn?.notion_user_id ? `User: ${notionConn.notion_user_id.slice(0, 8)}...` : (isConnected ? 'Workspace Member' : '—'))}
          </div>
          <p className="text-[10px] text-muted-foreground truncate">
            {notionConn?.auth_type || (isConnected ? 'OAuth 2.0 PKCE' : 'Chưa xác thực')}
          </p>
        </div>

        {/* Protocol & Transport */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground">Giao thức & Endpoint:</span>
          <div className="font-semibold text-foreground font-mono text-[11px] truncate">
            {notionConn?.transport || 'streamable_http'}
          </div>
          <p className="text-[10px] text-muted-foreground font-mono truncate" title="https://mcp.notion.com/mcp">
            mcp.notion.com/mcp
          </p>
        </div>

        {/* Session Status & Expiry */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Clock size={11} /> Hiệu lực Token:
          </span>
          <div className="font-medium text-emerald-600 dark:text-emerald-400 text-[11px] flex items-center gap-1">
            <CheckCircle2 size={11} />
            <span>{notionConn?.expiry_description || (isConnected ? 'Không giới hạn (Long-lived)' : '—')}</span>
          </div>
          <p className="text-[10px] text-muted-foreground">
            {isConnected ? 'Hệ thống tự động gia hạn' : 'Chưa có phiên'}
          </p>
        </div>

        {/* Auto Keep-Alive Status */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Shield size={11} /> Duy trì phiên:
          </span>
          <div className="font-semibold text-foreground text-[11px] flex items-center gap-1">
            <span className={cn("w-1.5 h-1.5 rounded-full", isConnected ? "bg-emerald-500" : "bg-slate-400")} />
            <span>{isConnected ? 'Tự động (Bật)' : 'Chưa kích hoạt'}</span>
          </div>
          <p className="text-[10px] text-muted-foreground">
            {isConnected ? 'Không cần bấm Connect lại' : '—'}
          </p>
        </div>

        {/* Last Checked */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground">Kiểm tra gần nhất:</span>
          <div className="text-[11px] font-medium text-foreground">
            {notionConn?.last_checked_at
              ? new Date(notionConn.last_checked_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
              : (isConnected ? 'Vừa xong' : 'Chưa kiểm tra')}
          </div>
          <p className="text-[10px] text-muted-foreground">
            {notionConn?.last_connected_at ? `Liên kết: ${new Date(notionConn.last_connected_at).toLocaleDateString('vi-VN')}` : ''}
          </p>
        </div>
      </div>

      {/* Peace of Mind Guarantee Banner (When Connected) */}
      {isConnected && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-xs text-emerald-950 dark:text-emerald-200 flex items-start gap-2.5">
          <CheckCircle2 size={16} className="text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
          <div className="space-y-0.5 flex-1 leading-relaxed">
            <p className="font-semibold text-[12px] text-emerald-900 dark:text-emerald-300">
              Kết nối Notion Workspace "{notionConn?.workspace_name || 'Shine\'s Notion'}" đang hoạt động ổn định
            </p>
            <p className="text-[11px] text-emerald-800/90 dark:text-emerald-300/80">
              {notionConn?.reconnect_message || 'Hệ thống đã lưu trữ thông tin xác thực bảo mật và tự động duy trì phiên làm việc trong nền. Bạn KHÔNG cần phải nhấn Connect Notion mỗi lần truy cập hay sử dụng Farm AI Agent.'}
            </p>
          </div>
        </div>
      )}

      {/* Test Execution Output Banner */}
      {notionTestResult && (
        <div className="p-3.5 rounded-xl bg-slate-900 text-slate-100 space-y-2 text-xs font-mono shadow-inner">
          <div className="flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1.5 font-bold">
              <span className={cn(
                "w-2 h-2 rounded-full",
                notionTestResult.status === 'PASS' ? "bg-emerald-400" : "bg-rose-400"
              )} />
              Kết quả kiểm thử Live MCP: {notionTestResult.status} ({notionTestResult.tool_called})
            </span>
            <span className="text-slate-400">Độ trễ phản hồi: {notionTestResult.latency_ms}ms</span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-950 text-slate-300 max-h-36 overflow-y-auto text-[11px] whitespace-pre-wrap leading-relaxed">
            {notionTestResult.result || notionTestResult.error || 'Thành công (200 OK)'}
          </div>
        </div>
      )}
    </div>
  );
};

const GoogleDriveMcpCard = ({
  driveConn,
  loadingDrive,
  testingDrive,
  driveTestResult,
  onConnect,
  onNavigateToConnect,
  onDisconnect,
  onTestDrive,
  onViewTools,
  driveToolsCount = 8,
}) => {
  const isConnected = Boolean(
    driveConn && (
      driveConn.connected ||
      driveConn.has_drive_access ||
      driveConn.drive_status === 'CONNECTED' ||
      driveConn.drive_status === 'BLOCKED_PREVIEW' ||
      driveConn.is_connected
    )
  );
  const isBlockedPreview = driveTestResult?.status === 'BLOCKED_PREVIEW' || driveConn?.drive_status === 'BLOCKED_PREVIEW';

  return (
    <div className={cn(
      "p-5 rounded-2xl border transition-all duration-200 shadow-xs space-y-4",
      isConnected
        ? "border-blue-500/30 bg-gradient-to-br from-blue-50/40 via-white to-slate-50/50 dark:from-blue-950/20 dark:via-slate-900/90 dark:to-slate-950/80"
        : "border-border/70 bg-gradient-to-br from-slate-50 to-white dark:from-slate-900/90 dark:to-slate-950/80"
    )}>
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="relative">
            <div className="w-11 h-11 rounded-xl bg-blue-600 text-white flex items-center justify-center font-bold text-lg shadow-sm">
              <HardDrive size={22} />
            </div>
            {isConnected && (
              <span className="absolute -bottom-0.5 -right-0.5 flex h-3.5 w-3.5">
                <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-400 opacity-75"></span>
                <span className="relative inline-flex rounded-full h-3.5 w-3.5 bg-blue-500 border-2 border-white dark:border-slate-900"></span>
              </span>
            )}
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-bold text-sm text-foreground">Google Drive MCP Server (Official Hosted)</h3>
              <StatusBadge status={isConnected ? (isBlockedPreview ? 'TIMEOUT' : 'CONNECTED') : (loadingDrive ? 'RUNNING' : 'DISCONNECTED')} />
              {isBlockedPreview && (
                <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-amber-500/10 text-amber-700 dark:text-amber-400 border border-amber-500/20 flex items-center gap-1">
                  <AlertTriangle size={10} />
                  Developer Preview Required
                </span>
              )}
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Kết nối công cụ MCP Google Drive cho AI Agent qua <strong>Streamable HTTP</strong> & OAuth 2.0 Web Client.
            </p>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-2 flex-wrap sm:flex-nowrap">
          {isConnected ? (
            <>
              <button
                onClick={onNavigateToConnect || onConnect}
                title="Xem chi tiết và cấu hình kết nối Google Drive MCP"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-semibold transition-colors"
              >
                <ExternalLink size={13} />
                <span>Chi tiết kết nối</span>
              </button>
              <button
                onClick={onTestDrive}
                disabled={testingDrive}
                title="Kiểm tra kết nối tới Endpoint drivemcp.googleapis.com"
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
              >
                <RefreshCw size={12} className={testingDrive ? "animate-spin" : ""} />
                <span>{testingDrive ? 'Đang gọi MCP...' : 'Test Drive MCP'}</span>
              </button>
              <button
                onClick={onViewTools}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
              >
                <Wrench size={13} className="text-amber-500" />
                <span>Drive Tools ({driveToolsCount})</span>
              </button>
              <button
                onClick={onDisconnect}
                disabled={loadingDrive}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-rose-500/30 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/30 text-xs font-medium transition-colors"
              >
                <Unlink size={13} />
                <span>Ngắt</span>
              </button>
            </>
          ) : (
            <div className="flex items-center gap-2">
              <button
                onClick={onNavigateToConnect || onConnect}
                className="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-xl text-xs font-semibold shadow-xs transition-colors"
              >
                <Link2 size={14} />
                <span>Connect Google Drive MCP</span>
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Metadata Grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-5 gap-3 pt-3 border-t border-border/50 text-xs">
        {/* Google Account */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Globe size={11} /> Tài khoản Google:
          </span>
          <div className="font-semibold text-foreground truncate" title={driveConn?.google_email || 'Chưa liên kết'}>
            {driveConn?.google_email || 'Chưa liên kết'}
          </div>
          <p className="text-[10px] text-muted-foreground truncate">
            {isConnected ? 'OAuth 2.0 Web Client' : 'Chưa xác thực'}
          </p>
        </div>

        {/* Drive MCP Endpoint */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <HardDrive size={11} /> Official Endpoint:
          </span>
          <div className="font-mono text-foreground truncate text-[11px]" title="drivemcp.googleapis.com/mcp/v1">
            drivemcp.googleapis.com
          </div>
          <p className="text-[10px] text-muted-foreground font-mono truncate">
            streamable_http
          </p>
        </div>

        {/* Token Expiry */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Clock size={11} /> Thời hạn Access Token:
          </span>
          <div className="font-medium text-foreground text-[11px]">
            {driveConn?.token_expires_at
              ? new Date(driveConn.token_expires_at).toLocaleTimeString('vi-VN')
              : (isConnected ? '1 giờ (Auto-Refresh)' : '—')}
          </div>
          <p className="text-[10px] text-muted-foreground">
            {isConnected ? 'Tự động làm mới phiên' : '—'}
          </p>
        </div>

        {/* Drive MCP Status */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground flex items-center gap-1">
            <Shield size={11} /> Quyền Developer Preview:
          </span>
          <div className={cn("font-semibold text-[11px] flex items-center gap-1", isBlockedPreview ? "text-amber-600" : "text-foreground")}>
            <span className={cn("w-1.5 h-1.5 rounded-full", isBlockedPreview ? "bg-amber-500" : (isConnected ? "bg-blue-500" : "bg-slate-400"))} />
            <span>{isBlockedPreview ? 'Chưa cấp Early Access' : (isConnected ? 'Hoạt động / Active' : 'Chưa kết nối')}</span>
          </div>
          <p className="text-[10px] text-muted-foreground truncate">
            {isBlockedPreview ? 'developers.google.com/workspace/preview' : (isConnected ? '8 công cụ chính thức' : '—')}
          </p>
        </div>

        {/* Last Checked */}
        <div className="space-y-0.5">
          <span className="text-[11px] text-muted-foreground">Kiểm tra gần nhất:</span>
          <div className="text-[11px] font-medium text-foreground">
            {driveConn?.last_checked_at
              ? new Date(driveConn.last_checked_at).toLocaleTimeString('vi-VN')
              : (isConnected ? 'Vừa xong' : 'Chưa kiểm tra')}
          </div>
          <p className="text-[10px] text-muted-foreground">
            {driveConn?.last_successful_check_at ? `Thành công: ${new Date(driveConn.last_successful_check_at).toLocaleTimeString('vi-VN')}` : ''}
          </p>
        </div>
      </div>

      {/* Blocked Preview Warning Banner */}
      {isBlockedPreview && (
        <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-950 dark:text-amber-200 flex items-start gap-2.5">
          <AlertTriangle size={18} className="text-amber-600 dark:text-amber-400 shrink-0 mt-0.5" />
          <div className="space-y-1 flex-1 leading-relaxed">
            <p className="font-semibold text-[12px] text-amber-900 dark:text-amber-300">
              Google Drive MCP Server yêu cầu quyền Developer Preview (Early Access)
            </p>
            <p className="text-[11px] text-amber-800/90 dark:text-amber-300/80">
              Tài khoản Google và OAuth đã kết nối thành công. Tuy nhiên, endpoint <code>https://drivemcp.googleapis.com/mcp/v1</code> hiện trả về HTTP 403 do Google Cloud Project của bạn chưa được Google Workspace Developer Preview phê duyệt.
            </p>
            <p className="text-[11px] text-amber-800/90 dark:text-amber-300/80">
              👉 Hãy điền mẫu đăng ký Developer Preview tại: <a href="https://developers.google.com/workspace/preview" target="_blank" rel="noreferrer" className="underline font-semibold text-blue-600 dark:text-blue-400">developers.google.com/workspace/preview</a>. Trong thời gian chờ phê duyệt, tính năng Gmail API vẫn hoạt động 100% để gửi cảnh báo IoT và báo cáo tự động!
            </p>
          </div>
        </div>
      )}

      {/* Test Execution Output Banner */}
      {driveTestResult && (
        <div className="p-3.5 rounded-xl bg-slate-900 text-slate-100 space-y-2 text-xs font-mono shadow-inner">
          <div className="flex items-center justify-between text-[11px]">
            <span className="flex items-center gap-1.5 font-bold">
              <span className={cn(
                "w-2 h-2 rounded-full",
                driveTestResult.status === 'PASS' ? "bg-emerald-400" : (driveTestResult.status === 'BLOCKED_PREVIEW' ? "bg-amber-400" : "bg-rose-400")
              )} />
              Kết quả kiểm thử Google Drive MCP: {driveTestResult.status} ({driveTestResult.endpoint})
            </span>
            <span className="text-slate-400">Độ trễ: {driveTestResult.latency_ms}ms</span>
          </div>
          <div className="p-2.5 rounded-lg bg-slate-950 text-slate-300 max-h-36 overflow-y-auto text-[11px] whitespace-pre-wrap leading-relaxed">
            {driveTestResult.error ? `Lỗi chi tiết: ${driveTestResult.error}` : (driveTestResult.preview_status_message || JSON.stringify(driveTestResult.tools || driveTestResult, null, 2))}
          </div>
        </div>
      )}
    </div>
  );
};

export default function McpWorkspace() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('overview'); // overview | servers | tools | console | executions

  // Servers State
  const [servers, setServers] = useState([]);
  const [loadingServers, setLoadingServers] = useState(false);
  const [showServerModal, setShowServerModal] = useState(false);
  const [editingServer, setEditingServer] = useState(null);
  const [discoveringServerId, setDiscoveringServerId] = useState(null);
  const [serverFormData, setServerFormData] = useState({
    name: '',
    description: '',
    transport: 'stdio',
    endpoint_url: '',
    command: 'npx',
    args: [],
    env: []
  });

  // Tools State
  const [tools, setTools] = useState([]);
  const [loadingTools, setLoadingTools] = useState(false);
  const toolsRequestRef = useRef(0);
  const refreshToolsRef = useRef(null);
  const [toolSearch, setToolSearch] = useState('');
  const [toolSourceFilter, setToolSourceFilter] = useState('ALL'); // ALL | INTERNAL | EXTERNAL
  const [selectedToolDetail, setSelectedToolDetail] = useState(null);

  // Execution History State
  const [executions, setExecutions] = useState([]);
  const [executionsTotal, setExecutionsTotal] = useState(0);
  const [loadingExecutions, setLoadingExecutions] = useState(false);
  const [execFilterTool, setExecFilterTool] = useState('');
  const [execFilterStatus, setExecFilterStatus] = useState('');
  const [selectedExecDetail, setSelectedExecDetail] = useState(null);
  const [execViewMode, setExecViewMode] = useState('waterfall'); // 'waterfall' | 'table'

  // Execution Console State
  const [consoleSelectedTool, setConsoleSelectedTool] = useState(null);
  const [consoleArgsJson, setConsoleArgsJson] = useState('{}');
  const [consoleFarmId, setConsoleFarmId] = useState('');
  const [isExecuting, setIsExecuting] = useState(false);
  const [consoleResult, setConsoleResult] = useState(null);
  const [consoleResultTab, setConsoleResultTab] = useState('content'); // content | raw

  // Notion MCP State
  const [notionConn, setNotionConn] = useState(null);
  const [loadingNotion, setLoadingNotion] = useState(false);
  const [testingNotion, setTestingNotion] = useState(false);
  const [notionTestResult, setNotionTestResult] = useState(null);
  const [showNotionModal, setShowNotionModal] = useState(false);
  const [notionModalTab, setNotionModalTab] = useState('token'); // 'token' | 'oauth'
  const [notionTokenInput, setNotionTokenInput] = useState('');
  const [notionWorkspaceNameInput, setNotionWorkspaceNameInput] = useState('');
  const [connectingToken, setConnectingToken] = useState(false);
  const [oauthErrorNotice, setOauthErrorNotice] = useState(null);

  // Google Drive MCP State
  const [googleConn, setGoogleConn] = useState(null);
  const [loadingGoogle, setLoadingGoogle] = useState(false);
  const [testingGoogle, setTestingGoogle] = useState(false);
  const [googleTestResult, setGoogleTestResult] = useState(null);

  // Initial Fetch
  const fetchServers = async () => {
    setLoadingServers(true);
    try {
      const res = await api.get('/mcp/servers');
      setServers(res.items || res.data?.items || (Array.isArray(res) ? res : []));
    } catch (err) {
      toast.error('Lỗi tải danh sách MCP Servers');
    } finally {
      setLoadingServers(false);
    }
  };

  const fetchNotionStatus = async () => {
    setLoadingNotion(true);
    try {
      const res = await api.get('/mcp/notion/status');
      const connData = res.data;
      const isConnected = Boolean(connData && (connData.connected || connData.connection_status === 'CONNECTED'));
      setNotionConn(isConnected ? connData : null);
    } catch (err) {
      console.warn('Lỗi kiểm tra Notion status:', err);
    } finally {
      setLoadingNotion(false);
    }
  };

  const fetchGoogleStatus = async () => {
    setLoadingGoogle(true);
    try {
      const res = await api.get('/mcp/google-drive/status');
      setGoogleConn(res.data);
    } catch (err) {
      console.warn('Lỗi kiểm tra Google Drive MCP status:', err);
    } finally {
      setLoadingGoogle(false);
    }
  };

  const isHandlingOAuth = useRef(false);

  const handleOAuthCallback = async (code, state) => {
    if (isHandlingOAuth.current) return;
    isHandlingOAuth.current = true;

    // Distinguish Google OAuth from Notion OAuth
    if (consumeMcpOAuthProvider(state) === 'google-drive' || state?.startsWith('gauth_')) {
      setLoadingGoogle(true);
      const toastId = toast.loading('Đang xác thực Google Drive MCP OAuth 2.0...');
      try {
        const res = await api.post('/mcp/google-drive/callback', { code, state });
        toast.success(
          `Kết nối Google Drive MCP thành công! Tài khoản: ${res.data?.google_email || 'Google User'}`,
          { id: toastId }
        );
        notifyMcpToolsChanged();
        fetchGoogleStatus();
        fetchTools();
      } catch (err) {
        toast.error(err.message || 'Xác thực Google OAuth thất bại', { id: toastId });
      } finally {
        setLoadingGoogle(false);
        isHandlingOAuth.current = false;
      }
      return;
    }

    setLoadingNotion(true);
    const toastId = toast.loading('Đang xác thực OAuth PKCE và kết nối Notion MCP Server...');
    try {
      const res = await api.post('/mcp/notion/callback', { code, state });
      toast.success(
        `Kết nối Notion thành công! Đã phát hiện ${res.data?.tools_count || 0} công cụ.`,
        { id: toastId }
      );
      notifyMcpToolsChanged();
      fetchNotionStatus();
      fetchTools();
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Xác thực Notion thất bại', { id: toastId });
    } finally {
      setLoadingNotion(false);
      isHandlingOAuth.current = false;
    }
  };

  const handleConnectGoogleOAuth = async () => {
    setLoadingGoogle(true);
    try {
      const redirectUri = window.location.origin + window.location.pathname;
      const res = await api.post('/mcp/google-drive/authorize', { redirect_uri: redirectUri });
      if (res.data?.authorization_url) {
        rememberMcpOAuthProvider(res.data, 'google-drive');
        toast.loading('Đang chuyển hướng sang trang ủy quyền Google Drive...');
        window.location.href = res.data.authorization_url;
      }
    } catch (err) {
      toast.error(err.message || 'Lỗi khởi tạo Google OAuth. Vui lòng kiểm tra GOOGLE_CLIENT_ID trong .env');
    } finally {
      setLoadingGoogle(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    const confirm = window.confirm(
      'Bạn có chắc chắn muốn ngắt kết nối Google Drive MCP không?'
    );
    if (!confirm) return;

    setLoadingGoogle(true);
    try {
      await api.post('/mcp/google-drive/disconnect');
      toast.success('Đã ngắt kết nối Google Drive MCP');
      setGoogleConn(null);
      setGoogleTestResult(null);
      notifyMcpToolsChanged();
      fetchTools();
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Lỗi ngắt kết nối Google Drive');
    } finally {
      setLoadingGoogle(false);
    }
  };

  const handleTestGoogleDrive = async () => {
    setTestingGoogle(true);
    setGoogleTestResult(null);
    try {
      const res = await api.post('/mcp/google-drive/test', {
        tool_name: 'tools/list',
        arguments: {}
      });
      setGoogleTestResult(res.data);
      if (res.data?.status === 'PASS') {
        toast.success(`Google Drive MCP phản hồi thành công (${res.data.latency_ms}ms)`);
      } else if (res.data?.status === 'BLOCKED_PREVIEW') {
        toast('Google Drive MCP yêu cầu quyền Developer Preview', { icon: '🔒' });
      } else {
        toast.error(`Kiểm thử thất bại: ${res.data?.error || 'Lỗi'}`);
      }
      fetchGoogleStatus();
    } catch (err) {
      setGoogleTestResult({
        status: 'FAIL',
        error: err.message || 'Lỗi kiểm thử',
        latency_ms: 0,
      });
      toast.error(err.message || 'Lỗi kiểm thử Drive MCP');
    } finally {
      setTestingGoogle(false);
    }
  };

  const handleConnectNotion = () => {
    handleConnectNotionOAuth();
  };

  const handleConnectNotionToken = async (e) => {
    e.preventDefault();
    if (!notionTokenInput.trim()) {
      toast.error("Vui lòng nhập Notion Integration Secret");
      return;
    }
    setConnectingToken(true);
    const toastId = toast.loading("Đang xác thực Notion Token và khám phá tools...");
    try {
      const res = await api.post('/mcp/notion/connect-token', {
        token: notionTokenInput.trim(),
        workspace_name: notionWorkspaceNameInput.trim() || undefined,
      });
      toast.success(
        `Kết nối Notion Workspace thành công! Đã phát hiện ${res.data?.tools_count || 0} công cụ.`,
        { id: toastId }
      );
      setShowNotionModal(false);
      setNotionTokenInput('');
      setNotionWorkspaceNameInput('');
      notifyMcpToolsChanged();
      fetchNotionStatus();
      fetchTools();
      fetchServers();
    } catch (err) {
      toast.error(err.message || "Xác thực token thất bại", { id: toastId });
    } finally {
      setConnectingToken(false);
    }
  };

  const handleConnectNotionOAuth = async () => {
    setLoadingNotion(true);
    setOauthErrorNotice(null);
    try {
      const redirectUri = window.location.origin + window.location.pathname;
      const res = await api.post('/mcp/notion/authorize', {
        redirect_uri: redirectUri,
        mcp_server_url: 'https://mcp.notion.com/mcp'
      });
      if (res.data?.authorization_url) {
        rememberMcpOAuthProvider(res.data, 'notion');
        toast.loading('Đang chuyển hướng sang trang ủy quyền Notion...');
        window.location.href = res.data.authorization_url;
      }
    } catch (err) {
      const errMsg = err.message || 'Lỗi khởi tạo phiên OAuth';
      setOauthErrorNotice(errMsg);
      toast.error(errMsg);
    } finally {
      setLoadingNotion(false);
    }
  };

  const handleDisconnectNotion = async () => {
    const confirm = window.confirm(
      'Bạn có chắc chắn muốn ngắt kết nối Notion MCP không? Toàn bộ công cụ Notion sẽ không thể gọi từ Farm AI Agent.'
    );
    if (!confirm) return;

    setLoadingNotion(true);
    try {
      await api.post('/mcp/notion/disconnect');
      toast.success('Đã ngắt kết nối Notion Workspace');
      setNotionConn(null);
      setNotionTestResult(null);
      notifyMcpToolsChanged();
      fetchTools();
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Lỗi ngắt kết nối Notion');
    } finally {
      setLoadingNotion(false);
    }
  };

  const handleTestNotionConnection = async (toolName = 'notion-get-self', args = {}) => {
    setTestingNotion(true);
    setNotionTestResult(null);
    try {
      const res = await api.post('/mcp/notion/test', {
        tool_name: toolName,
        arguments: args
      });
      setNotionTestResult(res.data);
      if (res.data?.connection) {
        setNotionConn(res.data.connection);
      }
      if (res.data?.status === 'PASS') {
        toast.success(`Phiên kết nối Notion hợp lệ (${res.data.latency_ms}ms)`);
      } else {
        toast.error(`Kiểm thử thất bại: ${res.data?.error || 'Lỗi thực thi'}`);
      }
    } catch (err) {
      setNotionTestResult({
        status: 'FAIL',
        tool_called: toolName,
        latency_ms: 0,
        error: err.message || 'Lỗi kết nối'
      });
      toast.error(err.message || 'Lỗi kiểm thử Notion');
    } finally {
      setTestingNotion(false);
    }
  };

  const fetchTools = async () => {
    const request = ++toolsRequestRef.current;
    setLoadingTools(true);
    try {
      const toolList = await loadAllMcpTools(api);
      if (request !== toolsRequestRef.current) return;
      setTools(toolList);
      if (toolList.length > 0 && !consoleSelectedTool) {
        setConsoleSelectedTool(toolList[0]);
        initDefaultArgs(toolList[0]);
      }
    } catch (err) {
      if (request === toolsRequestRef.current) toast.error('Lỗi tải danh sách MCP Tools');
    } finally {
      if (request === toolsRequestRef.current) setLoadingTools(false);
    }
  };
  refreshToolsRef.current = fetchTools;

  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState !== 'hidden') refreshToolsRef.current?.();
    };
    const onStorage = event => { if (event.key === MCP_TOOLS_CHANGED) refresh(); };
    window.addEventListener(MCP_TOOLS_CHANGED, refresh);
    window.addEventListener('storage', onStorage);
    window.addEventListener('focus', refresh);
    document.addEventListener('visibilitychange', refresh);
    const timer = window.setInterval(refresh, 15000);
    return () => {
      ++toolsRequestRef.current;
      window.clearInterval(timer);
      window.removeEventListener(MCP_TOOLS_CHANGED, refresh);
      window.removeEventListener('storage', onStorage);
      window.removeEventListener('focus', refresh);
      document.removeEventListener('visibilitychange', refresh);
    };
  }, []);

  const fetchExecutions = async () => {
    setLoadingExecutions(true);
    try {
      let url = '/mcp/executions?page=1&page_size=30';
      if (execFilterTool) url += `&tool_name=${execFilterTool}`;
      if (execFilterStatus) url += `&status=${execFilterStatus}`;
      const res = await api.get(url);
      setExecutions(res.items || res.data?.items || (Array.isArray(res) ? res : []));
      setExecutionsTotal(res.total ?? res.data?.total ?? 0);
    } catch (err) {
      toast.error('Lỗi tải lịch sử thực thi');
    } finally {
      setLoadingExecutions(false);
    }
  };

  const refreshAll = () => {
    fetchServers();
    fetchTools();
    fetchExecutions();
    fetchNotionStatus();
    fetchGoogleStatus();
  };

  useEffect(() => {
    if (activeTab !== 'executions') return;
    fetchExecutions();
    const timer = window.setInterval(fetchExecutions, 5000);
    return () => window.clearInterval(timer);
  }, [activeTab, execFilterTool, execFilterStatus]);

  useEffect(() => {
    refreshAll();

    // Check OAuth Callback parameters (?code=...&state=...)
    const query = new URLSearchParams(window.location.search);
    const code = query.get('code');
    const state = query.get('state');
    if (code && state) {
      // Clean query params immediately so re-renders or page refreshes don't replay the same OAuth code
      window.history.replaceState({}, document.title, window.location.pathname);
      handleOAuthCallback(code, state);
    }
  }, []);

  // Initialize Default Args Helper
  const initDefaultArgs = (tool) => {
    if (!tool || !tool.input_schema) {
      setConsoleArgsJson('{}');
      return;
    }
    const props = tool.input_schema.properties || {};
    const defaults = {};
    Object.keys(props).forEach(k => {
      const prop = props[k];
      if (prop.default !== undefined) {
        defaults[k] = prop.default;
      } else if (prop.type === 'string') {
        defaults[k] = '';
      } else if (prop.type === 'number' || prop.type === 'integer') {
        defaults[k] = 0;
      } else if (prop.type === 'boolean') {
        defaults[k] = false;
      } else if (prop.type === 'array') {
        defaults[k] = [];
      } else {
        defaults[k] = null;
      }
    });
    setConsoleArgsJson(JSON.stringify(defaults, null, 2));
  };

  const handleSelectToolForConsole = (tool) => {
    setConsoleSelectedTool(tool);
    initDefaultArgs(tool);
    setConsoleResult(null);
    setActiveTab('console');
  };

  // Server Actions
  const handleToggleServer = async (server) => {
    try {
      const newStatus = !server.enabled;
      await api.patch(`/mcp/servers/${server.id}`, { enabled: newStatus });
      notifyMcpToolsChanged();
      toast.success(`Đã ${newStatus ? 'kích hoạt' : 'tắt'} máy chủ ${server.name}`);
      fetchServers();
      fetchTools();
    } catch (err) {
      toast.error(err.message || 'Lỗi cập nhật máy chủ');
    }
  };

  const handleDiscoverServer = async (serverId) => {
    setDiscoveringServerId(serverId);
    try {
      const res = await api.post(`/mcp/servers/${serverId}/discover`);
      toast.success(`Khám phá thành công ${res.data?.length || 0} công cụ từ MCP Server`);
      notifyMcpToolsChanged();
      fetchTools();
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Lỗi khám phá công cụ');
    } finally {
      setDiscoveringServerId(null);
    }
  };

  const handleSaveServer = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        name: serverFormData.name,
        description: serverFormData.description,
        transport: serverFormData.transport,
      };
      if (serverFormData.transport === 'stdio') {
        payload.command = serverFormData.command;
        payload.args = serverFormData.args.filter(a => a.trim() !== '');
        payload.env = serverFormData.env.reduce((acc, curr) => {
          if (curr.key && curr.key.trim()) acc[curr.key.trim()] = curr.value;
          return acc;
        }, {});
      } else {
        payload.endpoint_url = serverFormData.endpoint_url;
      }

      if (editingServer) {
        await api.patch(`/mcp/servers/${editingServer.id}`, payload);
        toast.success("Cập nhật máy chủ thành công");
      } else {
        await api.post('/mcp/servers', payload);
        toast.success("Đăng ký máy chủ mới thành công");
      }
      setShowServerModal(false);
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Có lỗi xảy ra khi lưu server');
    }
  };

  // Tool Actions
  const handleToggleTool = async (tool) => {
    try {
      const newStatus = !tool.enabled;
      await api.patch(`/mcp/tools/${tool.id}`, { enabled: newStatus });
      notifyMcpToolsChanged();
      toast.success(`Đã ${newStatus ? 'kích hoạt' : 'tắt'} công cụ ${tool.name}`);
      fetchTools();
    } catch (err) {
      toast.error(err.message || 'Lỗi cập nhật công cụ');
    }
  };

  // Console Execution Action
  const handleExecuteConsole = async () => {
    if (!consoleSelectedTool) {
      toast.error('Vui lòng chọn công cụ trước khi thực thi');
      return;
    }

    let parsedArgs = {};
    try {
      parsedArgs = JSON.parse(consoleArgsJson);
    } catch (err) {
      toast.error('Tham số Arguments phải là định dạng JSON hợp lệ');
      return;
    }

    // Safety Interlock check on Physical Actuation or Mutating Notion Tools
    const isMutatingNotion = consoleSelectedTool.side_effect || ['notion-create-pages', 'notion-update-page', 'notion-create-comment'].includes(consoleSelectedTool.remote_tool_name);
    if (consoleSelectedTool.name === 'device.control' || isMutatingNotion) {
      const warningMsg = isMutatingNotion
        ? `CẢNH BÁO AN TOÀN NOTION:\nCông cụ '${consoleSelectedTool.name}' có thể tạo hoặc sửa đổi dữ liệu trên Notion Workspace thật.\nBạn có chắc chắn muốn thực thi không?`
        : `CẢNH BÁO AN TOÀN IOT:\nCông cụ '${consoleSelectedTool.name}' có tác động vật lý lên thiết bị nông trại.\nBạn có chắc chắn muốn phát lệnh thực thi không?`;
      const confirmRun = window.confirm(warningMsg);
      if (!confirmRun) return;
    }

    setIsExecuting(true);
    setConsoleResult(null);
    try {
      const res = await api.post(`/mcp/tools/${consoleSelectedTool.name}/execute`, {
        arguments: parsedArgs,
        farm_id: consoleFarmId || undefined
      });
      setConsoleResult(res.data);
      toast.success(`Thực thi '${consoleSelectedTool.name}' thành công (${res.data.duration_ms}ms)`);
      fetchExecutions();
    } catch (err) {
      setConsoleResult({
        tool_name: consoleSelectedTool.name,
        status: 'FAILED',
        is_error: true,
        content: [{ type: 'text', text: err.message || 'Lỗi thực thi' }],
        duration_ms: 0,
        message: err.message
      });
      toast.error(err.message || 'Thực thi công cụ thất bại');
      fetchExecutions();
    } finally {
      setIsExecuting(false);
    }
  };

  // Tool Counts by Source (Internal, Google Drive, Notion, External)
  const toolCounts = useMemo(() => {
    const internal = tools.filter(isInternalTool).length;
    const gdrive = tools.filter(isGoogleDriveTool).length;
    const notion = tools.filter(isNotionTool).length;
    const external = tools.filter(isExternalTool).length;
    return { all: tools.length, internal, gdrive, notion, external };
  }, [tools]);

  // Filtered Tools
  const filteredTools = useMemo(() => {
    let list = tools;
    if (toolSourceFilter === 'INTERNAL') {
      list = list.filter(isInternalTool);
    } else if (toolSourceFilter === 'GDRIVE') {
      list = list.filter(isGoogleDriveTool);
    } else if (toolSourceFilter === 'NOTION') {
      list = list.filter(isNotionTool);
    } else if (toolSourceFilter === 'EXTERNAL') {
      list = list.filter(isExternalTool);
    }
    if (!toolSearch) return list;
    const q = toolSearch.toLowerCase();
    return list.filter(t => {
      const meta = getLocalizedTool(t);
      return (
        t.name.toLowerCase().includes(q) ||
        (t.remote_tool_name && t.remote_tool_name.toLowerCase().includes(q)) ||
        meta.displayName.toLowerCase().includes(q) ||
        meta.description.toLowerCase().includes(q) ||
        meta.category.toLowerCase().includes(q)
      );
    });
  }, [tools, toolSearch, toolSourceFilter]);

  const stats = useMemo(() => {
    const toolStats = mcpToolStats(tools);
    const activeServersCount = servers.filter(s => s.enabled).length;
    const successExecutions = executions.filter(e => e.status === 'SUCCESS').length;
    const rate = executions.length > 0 ? Math.round((successExecutions / executions.length) * 100) : 100;
    return {
      totalServers: servers.length,
      activeServers: activeServersCount,
      totalTools: toolStats.registered,
      activeTools: toolStats.available,
      totalExecutions: executions.length,
      successRate: rate,
    };
  }, [servers, tools, executions]);

  return (
    <div className="max-w-[1600px] mx-auto px-4 py-6 space-y-6">

      {/* Top Header */}
      <div className="agri-page-heading flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-primary/10 text-primary flex items-center justify-center font-bold">
              <Server size={20} />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight text-foreground flex items-center gap-2">
                Quản lý MCP (Model Context Protocol Workspace)
              </h1>
              <p className="text-xs text-muted-foreground mt-0.5">
                Trung tâm điều phối giao thức MCP, quản lý Server, Tool Registry và bảng điều khiển thực thi.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800 text-[11px] font-mono border border-border/50">
            <span className="w-2 h-2 rounded-full bg-emerald-500 motion-safe:animate-pulse" />
            <span className="text-muted-foreground">Protocol:</span>
            <span className="font-semibold text-foreground">{PROTOCOL_VERSION}</span>
            <span className="text-muted-foreground ml-1">SDK:</span>
            <span className="font-semibold text-primary">{SDK_VERSION}</span>
          </div>

          <button
            onClick={refreshAll}
            title="Làm mới toàn bộ dữ liệu"
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border/60 hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-medium transition-colors"
          >
            <RefreshCw size={14} className={loadingServers || loadingTools || loadingExecutions ? "motion-safe:animate-spin" : ""} />
            <span>Làm mới</span>
          </button>
        </div>
      </div>

      {/* Workspace Navigation Tabs */}
      <div className="agri-tabs flex flex-wrap items-center gap-1 text-xs font-medium">
        <button
          onClick={() => setActiveTab('overview')}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg transition-colors",
            activeTab === 'overview' ? "bg-white dark:bg-slate-800 text-primary font-bold shadow-xs" : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Layers size={15} /> Tổng quan (Overview)
        </button>
        <button
          onClick={() => setActiveTab('servers')}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg transition-colors",
            activeTab === 'servers' ? "bg-white dark:bg-slate-800 text-primary font-bold shadow-xs" : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Server size={15} /> Máy chủ MCP ({servers.length})
        </button>
        <button
          onClick={() => setActiveTab('tools')}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg transition-colors",
            activeTab === 'tools' ? "bg-white dark:bg-slate-800 text-primary font-bold shadow-xs" : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Wrench size={15} /> Công cụ ({tools.length})
        </button>
        <button
          onClick={() => setActiveTab('console')}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg transition-colors",
            activeTab === 'console' ? "bg-white dark:bg-slate-800 text-primary font-bold shadow-xs" : "text-muted-foreground hover:text-foreground"
          )}
        >
          <Terminal size={15} /> Bàn điều khiển (Execution Console)
        </button>
        <button
          onClick={() => setActiveTab('executions')}
          className={cn(
            "flex items-center gap-2 px-4 py-2 rounded-lg transition-colors",
            activeTab === 'executions' ? "bg-white dark:bg-slate-800 text-primary font-bold shadow-xs" : "text-muted-foreground hover:text-foreground"
          )}
        >
          <ListChecks size={15} /> Nhật ký Thực thi ({executionsTotal})
        </button>
      </div>

      {/* ========================================================================= */}
      {/* TAB 1: OVERVIEW */}
      {/* ========================================================================= */}
      {activeTab === 'overview' && (
        <div className="space-y-6">
          {/* KPI Cards */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-1">
              <span className="text-xs text-muted-foreground flex items-center gap-1.5"><Server size={14} className="text-primary" /> MCP Servers</span>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-foreground">{stats.activeServers}</span>
                <span className="text-xs text-muted-foreground">/ {stats.totalServers} đang hoạt động</span>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-1">
              <span className="text-xs text-muted-foreground flex items-center gap-1.5"><Wrench size={14} className="text-emerald-500" /> MCP Tools</span>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-foreground" aria-label="Số MCP Tools khả dụng">{stats.activeTools}</span>
                <span className="text-xs text-muted-foreground">khả dụng / {stats.totalTools} đã đăng ký</span>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-1">
              <span className="text-xs text-muted-foreground flex items-center gap-1.5"><ListChecks size={14} className="text-blue-500" /> Tổng số thực thi</span>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-foreground">{stats.totalExecutions}</span>
                <span className="text-xs text-muted-foreground">lần gọi gần nhất</span>
              </div>
            </div>

            <div className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-1">
              <span className="text-xs text-muted-foreground flex items-center gap-1.5"><CheckCircle2 size={14} className="text-emerald-500" /> Tỷ lệ thành công</span>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-foreground">{stats.successRate}%</span>
                <span className="text-xs text-emerald-600 dark:text-emerald-400">hoàn tất tốt</span>
              </div>
            </div>
          </div>

          {/* Featured Notion MCP Integration Card */}
          <NotionMcpCard
            notionConn={notionConn}
            loadingNotion={loadingNotion}
            testingNotion={testingNotion}
            notionTestResult={notionTestResult}
            onConnect={() => navigate('/app/mcp-connect/notion')}
            onNavigateToConnect={() => navigate('/app/mcp-connect/notion')}
            onOpenSettings={() => setShowNotionModal(true)}
            onDisconnect={handleDisconnectNotion}
            onTest={handleTestNotionConnection}
            onViewTools={() => {
              setToolSourceFilter('NOTION');
              setActiveTab('tools');
            }}
            notionToolsCount={toolCounts.notion}
          />

          {/* Featured Google Drive MCP Card */}
          <GoogleDriveMcpCard
            driveConn={googleConn}
            loadingDrive={loadingGoogle}
            testingDrive={testingGoogle}
            driveTestResult={googleTestResult}
            onConnect={() => navigate('/app/mcp-connect/google-drive')}
            onNavigateToConnect={() => navigate('/app/mcp-connect/google-drive')}
            onDisconnect={handleDisconnectGoogle}
            onTestDrive={handleTestGoogleDrive}
            onViewTools={() => {
              setToolSourceFilter('GDRIVE');
              setActiveTab('tools');
            }}
            driveToolsCount={toolCounts.gdrive}
          />

          {/* Architecture Status & Transports */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 p-5 rounded-2xl border border-border/60 bg-white dark:bg-slate-900/80 space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-bold flex items-center gap-2 text-foreground">
                  <Cpu size={16} className="text-primary" /> Trạng thái Kết nối MCP Servers
                </h3>
                <button onClick={() => setActiveTab('servers')} className="text-xs text-primary hover:underline flex items-center gap-1">
                  Quản lý máy chủ <ChevronRight size={14} />
                </button>
              </div>

              {servers.length === 0 ? (
                <div className="p-8 text-center text-xs text-muted-foreground border border-dashed border-border rounded-xl">
                  Chưa có máy chủ MCP nào được đăng ký.
                </div>
              ) : (
                <div className="divide-y divide-border/40">
                  {servers.map(server => (
                    <div key={server.id} className="py-3 flex items-center justify-between text-xs">
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-foreground">{server.name}</span>
                          <span className="px-1.5 py-0.5 rounded text-[10px] bg-slate-100 dark:bg-slate-800 font-mono text-muted-foreground">{server.transport}</span>
                          <StatusBadge status={server.connection_status || (server.enabled ? 'CONNECTED' : 'DISCONNECTED')} />
                        </div>
                        <p className="text-muted-foreground text-[11px] truncate max-w-md">{server.description || 'Máy chủ dịch vụ tích hợp Farm AIoT'}</p>
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => handleDiscoverServer(server.id)}
                          disabled={discoveringServerId === server.id}
                          className="px-2.5 py-1 rounded-lg border border-border/60 hover:bg-slate-100 dark:hover:bg-slate-800 text-[11px] font-medium"
                        >
                          {discoveringServerId === server.id ? 'Đang đồng bộ...' : 'Đồng bộ Tools'}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Architecture Card */}
            <div className="p-5 rounded-2xl border border-border/60 bg-white dark:bg-slate-900/80 space-y-4">
              <h3 className="text-sm font-bold flex items-center gap-2 text-foreground">
                <Shield size={16} className="text-emerald-500" /> Mô hình Hybrid Architecture
              </h3>
              <p className="text-xs text-muted-foreground leading-relaxed">
                Hệ thống áp dụng mô hình <strong>Hybrid Architecture</strong>:
              </p>
              <ul className="text-xs space-y-2 text-muted-foreground">
                <li className="flex items-start gap-2">
                  <CheckCircle2 size={14} className="text-emerald-500 shrink-0 mt-0.5" />
                  <span><strong>Internal Agent:</strong> Gọi trực tiếp qua Native Tool Registry với độ trễ cực thấp (&lt;5ms).</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 size={14} className="text-emerald-500 shrink-0 mt-0.5" />
                  <span><strong>MCP Gateway:</strong> Công bố chuẩn hóa MCP cho các External AI Clients qua STDIO/HTTP.</span>
                </li>
                <li className="flex items-start gap-2">
                  <CheckCircle2 size={14} className="text-emerald-500 shrink-0 mt-0.5" />
                  <span><strong>Safety Interlocks:</strong> Lệnh điều khiển máy bơm luôn bắt buộc qua xác thực 2 bước.</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 2: SERVERS */}
      {/* ========================================================================= */}
      {activeTab === 'servers' && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-xs text-muted-foreground">
              Danh sách các máy chủ MCP cung cấp công cụ và tài nguyên cho hệ thống.
            </p>
            <button
              onClick={() => {
                setEditingServer(null);
                setServerFormData({ name: '', description: '', transport: 'stdio', endpoint_url: '', command: 'npx', args: [], env: [] });
                setShowServerModal(true);
              }}
              className="flex items-center gap-1.5 bg-primary text-white hover:bg-primary-hover px-3.5 py-1.5 rounded-lg text-xs font-semibold shadow-xs transition-colors"
            >
              <Plus size={14} /> Thêm Server mới
            </button>
          </div>

          {/* Featured Official Notion & Google Drive Cards */}
          <div className="grid grid-cols-1 gap-4">
            <NotionMcpCard
              notionConn={notionConn}
              loadingNotion={loadingNotion}
              testingNotion={testingNotion}
              notionTestResult={notionTestResult}
              onConnect={() => navigate('/app/mcp-connect/notion')}
              onNavigateToConnect={() => navigate('/app/mcp-connect/notion')}
              onDisconnect={handleDisconnectNotion}
              onTest={handleTestNotionConnection}
              onViewTools={() => {
                setToolSourceFilter('NOTION');
                setActiveTab('tools');
              }}
              notionToolsCount={toolCounts.notion}
            />

            <GoogleDriveMcpCard
              driveConn={googleConn}
              loadingDrive={loadingGoogle}
              testingDrive={testingGoogle}
              driveTestResult={googleTestResult}
              onConnect={() => navigate('/app/mcp-connect/google-drive')}
              onNavigateToConnect={() => navigate('/app/mcp-connect/google-drive')}
              onDisconnect={handleDisconnectGoogle}
              onTestDrive={handleTestGoogleDrive}
              onViewTools={() => {
                setToolSourceFilter('GDRIVE');
                setActiveTab('tools');
              }}
              driveToolsCount={toolCounts.gdrive}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {servers.map(server => (
              <div key={server.id} className="p-4 rounded-xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-3 flex flex-col justify-between">
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-sm text-foreground flex items-center gap-1.5">
                      <Server size={15} className="text-primary" /> {server.name}
                    </span>
                    <StatusBadge status={server.connection_status || (server.enabled ? 'CONNECTED' : 'DISCONNECTED')} />
                  </div>
                  <p className="text-xs text-muted-foreground line-clamp-2">{server.description || 'Không có mô tả'}</p>
                  
                  <div className="pt-2 border-t border-border/40 text-[11px] font-mono space-y-1 text-muted-foreground">
                    <div>Transport: <span className="font-semibold text-foreground">{server.transport}</span></div>
                    {server.transport === 'stdio' ? (
                      <div className="truncate">Cmd: <span className="text-foreground">{server.command} {server.args?.join(' ')}</span></div>
                    ) : (
                      <div className="truncate">URL: <span className="text-foreground">{server.endpoint_url}</span></div>
                    )}
                  </div>
                </div>

                <div className="pt-3 border-t border-border/40 flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => handleToggleServer(server)}
                      className={cn(
                        "px-2.5 py-1 rounded text-xs font-medium transition-colors",
                        server.enabled ? "bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 text-muted-foreground" : "bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500/20"
                      )}
                    >
                      {server.enabled ? 'Tắt' : 'Bật'}
                    </button>

                    <button
                      onClick={() => handleDiscoverServer(server.id)}
                      disabled={discoveringServerId === server.id}
                      className="flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold bg-primary/10 text-primary hover:bg-primary/20"
                    >
                      <RefreshCw size={12} className={discoveringServerId === server.id ? "motion-safe:animate-spin" : ""} />
                      <span>Đồng bộ</span>
                    </button>
                  </div>

                  <Link
                    to={`/app/mcp-connect/${server.id}`}
                    className="flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground transition-colors"
                  >
                    <ExternalLink size={12} />
                    <span>Chi tiết & Kết nối</span>
                  </Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 3: TOOLS */}
      {/* ========================================================================= */}
      {activeTab === 'tools' && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
            {/* Source Classification Filter Pills */}
            <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-lg text-xs flex-wrap">
              <button
                onClick={() => setToolSourceFilter('ALL')}
                className={cn(
                  "px-3 py-1.5 rounded-md font-medium transition-colors",
                  toolSourceFilter === 'ALL'
                    ? "bg-white dark:bg-slate-700 text-foreground shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                Tất cả ({toolCounts.all})
              </button>
              <button
                onClick={() => setToolSourceFilter('INTERNAL')}
                className={cn(
                  "px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5",
                  toolSourceFilter === 'INTERNAL'
                    ? "bg-white dark:bg-slate-700 text-emerald-600 dark:text-emerald-400 shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Cpu size={13} className="text-emerald-500" />
                Nội bộ ({toolCounts.internal})
              </button>
              <button
                onClick={() => setToolSourceFilter('GDRIVE')}
                className={cn(
                  "px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5",
                  toolSourceFilter === 'GDRIVE'
                    ? "bg-white dark:bg-slate-700 text-blue-600 dark:text-blue-400 shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <HardDrive size={13} className="text-blue-500" />
                Google Drive ({toolCounts.gdrive})
              </button>
              <button
                onClick={() => setToolSourceFilter('NOTION')}
                className={cn(
                  "px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5",
                  toolSourceFilter === 'NOTION'
                    ? "bg-white dark:bg-slate-700 text-amber-600 dark:text-amber-400 shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <FileText size={13} className="text-amber-500" />
                Notion ({toolCounts.notion})
              </button>
              <button
                onClick={() => setToolSourceFilter('EXTERNAL')}
                className={cn(
                  "px-3 py-1.5 rounded-md font-medium transition-colors flex items-center gap-1.5",
                  toolSourceFilter === 'EXTERNAL'
                    ? "bg-white dark:bg-slate-700 text-purple-600 dark:text-purple-400 shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Globe size={13} className="text-purple-500" />
                Ngoại vi khác ({toolCounts.external})
              </button>
            </div>

            <div className="flex items-center gap-3 w-full sm:w-auto">
              <div className="relative flex-1 sm:w-72">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Tìm theo tên công cụ, mô tả tiếng Việt..."
                  value={toolSearch}
                  onChange={e => setToolSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-1.5 text-xs bg-white dark:bg-slate-900 border border-border/60 rounded-lg outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="text-xs text-muted-foreground whitespace-nowrap">
                Hiển thị <span className="font-semibold text-foreground">{filteredTools.length}</span> / {tools.length} công cụ
                <p className="mt-1">Khả dụng cho Trợ lý AI: {tools.filter(isMcpToolAvailable).length}</p>
              </div>
            </div>
          </div>

          {/* Connection-Aware Google Drive Banner */}
          {toolSourceFilter === 'GDRIVE' && (
            <div className={cn(
              "p-4 rounded-xl border transition-all text-xs flex flex-col md:flex-row md:items-center justify-between gap-3 shadow-xs",
              Boolean(googleConn && (googleConn.connected || googleConn.has_drive_access || googleConn.drive_status === 'CONNECTED' || googleConn.is_connected))
                ? "bg-gradient-to-r from-blue-50/70 via-white to-slate-50 border-blue-500/30 dark:from-blue-950/20 dark:via-slate-900 dark:to-slate-950"
                : (googleTestResult?.status === 'BLOCKED_PREVIEW' || googleConn?.drive_status === 'BLOCKED_PREVIEW')
                  ? "bg-amber-50/70 border-amber-500/30 dark:bg-amber-950/20"
                  : "bg-slate-50 border-border dark:bg-slate-900"
            )}>
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-blue-600 text-white flex items-center justify-center font-bold shrink-0 shadow-sm">
                  <HardDrive size={20} />
                </div>
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-bold text-foreground">Google Drive MCP Server (Official Hosted)</span>
                    <StatusBadge status={
                      Boolean(googleConn && (googleConn.connected || googleConn.has_drive_access || googleConn.drive_status === 'CONNECTED' || googleConn.is_connected))
                        ? ((googleTestResult?.status === 'BLOCKED_PREVIEW' || googleConn?.drive_status === 'BLOCKED_PREVIEW') ? 'BLOCKED_PREVIEW' : 'CONNECTED')
                        : 'DISCONNECTED'
                    } />
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
                      drivemcp.googleapis.com
                    </span>
                  </div>
                  <p className="text-muted-foreground mt-0.5">
                    {Boolean(googleConn && (googleConn.connected || googleConn.has_drive_access || googleConn.drive_status === 'CONNECTED' || googleConn.is_connected))
                      ? `Tài khoản liên kết: ${googleConn?.google_email || 'Google User'}. Tất cả ${toolCounts.gdrive} công cụ Google Drive độc lập sẵn sàng phục vụ Farm AI Agent.`
                      : 'Google Drive MCP chưa được kết nối. Vui lòng kết nối để AI Agent có thể truy cập, đọc và quản lý tệp trên Google Drive.'}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2 shrink-0 flex-wrap">
                {Boolean(googleConn && (googleConn.connected || googleConn.has_drive_access || googleConn.drive_status === 'CONNECTED' || googleConn.is_connected)) ? (
                  <>
                    <button
                      onClick={handleTestGoogleDrive}
                      disabled={testingGoogle}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold shadow-xs transition-colors disabled:opacity-50"
                    >
                      <RefreshCw size={12} className={testingGoogle ? "animate-spin" : ""} />
                      <span>{testingGoogle ? 'Đang gọi...' : 'Health Check'}</span>
                    </button>
                    <button
                      onClick={() => navigate('/app/mcp-connect/google-drive')}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-xs font-semibold transition-colors"
                    >
                      <ExternalLink size={13} />
                      <span>Quản lý kết nối</span>
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => navigate('/app/mcp-connect/google-drive')}
                    className="flex items-center gap-2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-xl text-xs font-semibold shadow-xs transition-colors"
                  >
                    <Link2 size={14} />
                    <span>Kết nối Google Drive ngay</span>
                  </button>
                )}
              </div>
            </div>
          )}

          {/* Tools Table */}
          <div className="border border-border/60 rounded-xl overflow-hidden bg-white dark:bg-slate-900/80 shadow-xs">
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-border/60 bg-slate-50 dark:bg-slate-800/50 text-muted-foreground font-semibold">
                    <th className="py-2.5 px-4">Tên Công cụ & Định danh</th>
                    <th className="py-2.5 px-3">Nguồn (Provider)</th>
                    <th className="py-2.5 px-4">Mô tả Chức năng</th>
                    <th className="py-2.5 px-3">Tác động</th>
                    <th className="py-2.5 px-3">Quyền yêu cầu</th>
                    <th className="py-2.5 px-3">Trạng thái</th>
                    <th className="py-2.5 px-4 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/40">
                  {filteredTools.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-muted-foreground">
                        Không tìm thấy công cụ MCP nào phù hợp với bộ lọc hiện tại.
                      </td>
                    </tr>
                  ) : (
                    filteredTools.map(tool => {
                      const meta = getLocalizedTool(tool);
                      const isStateChanging = meta.isMutating;
                      return (
                        <tr key={tool.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors">
                          <td className="py-3 px-4">
                            <div className="space-y-1">
                              <div className="font-semibold text-foreground text-sm flex items-center gap-1.5">
                                <span>{meta.displayName}</span>
                              </div>
                              <div className="flex items-center gap-1.5 flex-wrap">
                                <span className="font-mono text-[10px] text-muted-foreground bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded border border-border/50" title="Machine-readable Tool Identifier (không thay đổi contract)">
                                  {tool.name}
                                </span>
                                <span className="text-[10px] text-muted-foreground">
                                  • {meta.category}
                                </span>
                              </div>
                            </div>
                          </td>
                          <td className="py-3 px-3 whitespace-nowrap">
                            {meta.isGoogleDrive ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-blue-500/10 text-blue-700 dark:text-blue-300 border border-blue-500/20">
                                <HardDrive size={11} className="text-blue-500" /> Google Drive MCP
                              </span>
                            ) : meta.isNotion ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-amber-500/10 text-amber-700 dark:text-amber-300 border border-amber-500/20">
                                <FileText size={11} className="text-amber-500" /> Notion MCP
                              </span>
                            ) : meta.isInternal ? (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 border border-emerald-500/20">
                                <Cpu size={11} className="text-emerald-500" /> Nội bộ (Core)
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-purple-500/10 text-purple-600 dark:text-purple-400 border border-purple-500/20">
                                <Globe size={11} className="text-purple-500" /> Ngoại vi khác
                              </span>
                            )}
                          </td>
                          <td className="py-3 px-4 text-muted-foreground max-w-sm" title={meta.description}>
                            <p className="line-clamp-2 leading-relaxed">{meta.description}</p>
                          </td>
                          <td className="py-3 px-3 whitespace-nowrap">
                            <span className={cn(
                              "inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold border",
                              isStateChanging
                                ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
                                : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                            )}>
                              {isStateChanging ? 'Có tác động ghi' : 'Chỉ đọc'}
                            </span>
                          </td>
                          <td className="py-3 px-3 font-mono text-[11px] text-muted-foreground whitespace-nowrap">
                            {tool.required_permission || 'Công khai'}
                          </td>
                          <td className="py-3 px-3 whitespace-nowrap">
                            <span className={cn(
                              "px-2 py-0.5 rounded-full text-[10px] font-bold",
                              tool.enabled ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" : "bg-slate-200 dark:bg-slate-700 text-slate-500"
                            )}>
                              {tool.enabled ? 'HOẠT ĐỘNG' : 'ĐÃ TẮT'}
                            </span>
                            <p className="mt-1 text-[10px] text-muted-foreground" title={tool.availability_reason || ''}>
                              {tool.agent_available ? 'Có trong Trợ lý AI' : (tool.availability_reason || 'Không khả dụng cho Trợ lý AI')}
                            </p>
                          </td>
                          <td className="py-3 px-4 text-right space-x-1.5 whitespace-nowrap">
                            <button
                              onClick={() => setSelectedToolDetail(tool)}
                              title="Xem chi tiết thuộc tính và tham số công cụ"
                              className="px-2.5 py-1 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-foreground font-medium text-[11px] transition-colors inline-flex items-center gap-1"
                            >
                              <Eye size={12} className="text-muted-foreground" /> Xem chi tiết
                            </button>
                            <button
                              onClick={() => handleSelectToolForConsole(tool)}
                              title="Kiểm thử công cụ trong Bàn điều khiển Thực thi"
                              className="px-2.5 py-1 rounded bg-primary/10 text-primary hover:bg-primary/20 font-medium text-[11px] transition-colors inline-flex items-center gap-1"
                            >
                              <Terminal size={11} /> Thực thi
                            </button>
                            <button
                              onClick={() => handleToggleTool(tool)}
                              className={cn(
                                "px-2 py-1 rounded border text-[11px] transition-colors",
                                tool.enabled ? "border-border hover:bg-rose-50 text-rose-600" : "border-emerald-500/30 text-emerald-600 hover:bg-emerald-50"
                              )}
                            >
                              {tool.enabled ? 'Tắt' : 'Bật'}
                            </button>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 4: EXECUTION CONSOLE */}
      {/* ========================================================================= */}
      {activeTab === 'console' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left Panel: Tool Selection & Argument Input */}
          <div className="lg:col-span-5 p-5 rounded-2xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-4">
            <h3 className="text-sm font-bold flex items-center gap-2 text-foreground">
              <Terminal size={16} className="text-primary" /> Thiết lập Thực thi Tool
            </h3>

            <div>
              <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Chọn Công cụ MCP</label>
              <select
                value={consoleSelectedTool?.name || ''}
                onChange={e => {
                  const t = tools.find(x => x.name === e.target.value);
                  if (t) {
                    setConsoleSelectedTool(t);
                    initDefaultArgs(t);
                  }
                }}
                className="w-full bg-slate-50 dark:bg-slate-800 border border-border/70 rounded-xl px-3 py-2 text-xs font-mono outline-none focus:ring-1 focus:ring-primary"
              >
                {tools.map(t => {
                  const meta = getLocalizedTool(t);
                  return (
                    <option key={t.id} value={t.name}>
                      {meta.displayName} ({t.name}) - {t.enabled ? 'Khả dụng' : 'Đã tắt'}
                    </option>
                  );
                })}
              </select>
            </div>

            {consoleSelectedTool && (() => {
              const meta = getLocalizedTool(consoleSelectedTool);
              return (
                <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/40 text-xs space-y-2">
                  <div className="font-semibold text-foreground">{meta.displayName}</div>
                  <div className="text-muted-foreground leading-relaxed">{meta.description}</div>
                  {meta.capability && (
                    <p className="text-[11px] text-muted-foreground/90 italic border-t border-border/30 pt-1.5">
                      💡 {meta.capability}
                    </p>
                  )}
                  <div className="flex flex-wrap gap-2 text-[10px] pt-1">
                    <span className="px-2 py-0.5 rounded font-semibold font-mono bg-primary/10 text-primary border border-primary/20">
                      Nguồn: {meta.provider}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-200 dark:bg-slate-700 text-foreground font-mono">
                      Quyền: {consoleSelectedTool.required_permission || 'Công khai'}
                    </span>
                    <span className={cn(
                      "px-2 py-0.5 rounded font-semibold border",
                      meta.isMutating ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20 font-bold" : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                    )}>
                      {meta.isMutating ? 'Có tác động ghi' : 'Chỉ đọc (Read-only)'}
                    </span>
                  </div>
                </div>
              );
            })()}

            <div>
              <div className="flex items-center justify-between mb-1.5">
                <label className="text-xs font-semibold text-muted-foreground">Arguments (JSON Payload)</label>
                <button
                  onClick={() => consoleSelectedTool && initDefaultArgs(consoleSelectedTool)}
                  className="text-[10px] text-primary hover:underline"
                >
                  Reset Template
                </button>
              </div>
              <textarea
                rows={9}
                value={consoleArgsJson}
                onChange={e => setConsoleArgsJson(e.target.value)}
                className="w-full font-mono text-xs p-3 bg-slate-900 text-slate-100 rounded-xl border border-slate-700 outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <div className="pt-2">
              <button
                onClick={handleExecuteConsole}
                disabled={isExecuting || !consoleSelectedTool}
                className="w-full py-2.5 px-4 rounded-xl bg-primary text-white hover:bg-primary-hover font-semibold text-xs shadow-md shadow-primary/20 flex items-center justify-center gap-2 transition-colors disabled:opacity-50"
              >
                {isExecuting ? (
                  <>
                    <RefreshCw size={14} className="motion-safe:animate-spin" />
                    <span>Đang thực thi công cụ...</span>
                  </>
                ) : (
                  <>
                    <Play size={14} />
                    <span>Thực thi Công cụ (Execute Tool)</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Right Panel: Output & Inspector */}
          <div className="lg:col-span-7 p-5 rounded-2xl border border-border/60 bg-white dark:bg-slate-900/80 shadow-xs space-y-4 flex flex-col">
            <div className="flex items-center justify-between border-b border-border/40 pb-3">
              <h3 className="text-sm font-bold flex items-center gap-2 text-foreground">
                <Code2 size={16} className="text-primary" /> Kết quả Thực thi (Execution Result)
              </h3>

              {consoleResult && (
                <div className="flex items-center gap-2">
                  <StatusBadge status={consoleResult.status} />
                  <span className="text-xs font-mono text-muted-foreground bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded">
                    {consoleResult.duration_ms}ms
                  </span>
                </div>
              )}
            </div>

            {!consoleResult && !isExecuting && (
              <div className="flex-1 flex flex-col items-center justify-center p-12 text-center text-muted-foreground space-y-2">
                <Terminal size={36} className="opacity-25" />
                <p className="text-xs">Chưa có lệnh nào được thực thi. Chọn công cụ và bấm 'Thực thi'.</p>
              </div>
            )}

            {isExecuting && (
              <div className="flex-1 flex flex-col items-center justify-center p-12 text-center text-muted-foreground space-y-3">
                <RefreshCw size={28} className="motion-safe:animate-spin text-primary" />
                <p className="text-xs font-medium">Đang gửi request qua Tool Registry và chờ kết quả...</p>
              </div>
            )}

            {consoleResult && (
              <div className="flex-1 flex flex-col space-y-3">
                <div className="flex items-center gap-2 border-b border-border/40 pb-2 text-xs">
                  <button
                    onClick={() => setConsoleResultTab('content')}
                    className={cn(
                      "px-3 py-1 rounded-lg font-medium transition-colors",
                      consoleResultTab === 'content' ? "bg-primary/10 text-primary font-bold" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    Structured Content
                  </button>
                  <button
                    onClick={() => setConsoleResultTab('raw')}
                    className={cn(
                      "px-3 py-1 rounded-lg font-medium transition-colors",
                      consoleResultTab === 'raw' ? "bg-primary/10 text-primary font-bold" : "text-muted-foreground hover:text-foreground"
                    )}
                  >
                    Raw Response JSON
                  </button>
                </div>

                {consoleResultTab === 'content' ? (
                  <div className="flex-1 overflow-y-auto p-3.5 bg-slate-900 text-slate-100 rounded-xl font-mono text-xs whitespace-pre-wrap leading-relaxed max-h-[460px] custom-scrollbar">
                    {consoleResult.content?.map((item, i) => item.text).join('\n') || consoleResult.message || 'Không có dữ liệu text trả về'}
                  </div>
                ) : (
                  <pre className="flex-1 overflow-y-auto p-3.5 bg-slate-900 text-emerald-400 rounded-xl font-mono text-xs leading-relaxed max-h-[460px] custom-scrollbar">
                    {JSON.stringify(consoleResult, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 5: EXECUTION HISTORY */}
      {/* ========================================================================= */}
      {activeTab === 'executions' && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-3 items-start sm:items-center justify-between">
            <div className="flex items-center gap-2">
              <select
                value={execFilterStatus}
                onChange={e => setExecFilterStatus(e.target.value)}
                className="bg-white dark:bg-slate-900 border border-border/60 rounded-lg px-3 py-1.5 text-xs outline-none"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="SUCCESS">SUCCESS</option>
                <option value="FAILED">FAILED</option>
                <option value="TIMEOUT">TIMEOUT</option>
              </select>

              {/* View Mode Toggle */}
              <div className="flex items-center bg-slate-100 dark:bg-slate-800 p-0.5 rounded-lg border border-border/50 text-xs">
                <button
                  type="button"
                  onClick={() => setExecViewMode('waterfall')}
                  className={`px-2.5 py-1 rounded-md font-medium transition flex items-center gap-1.5 ${
                    execViewMode === 'waterfall'
                      ? 'bg-white dark:bg-slate-900 text-primary font-bold shadow-2xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <Activity size={13} /> Biểu đồ Waterfall (Gantt)
                </button>
                <button
                  type="button"
                  onClick={() => setExecViewMode('table')}
                  className={`px-2.5 py-1 rounded-md font-medium transition flex items-center gap-1.5 ${
                    execViewMode === 'table'
                      ? 'bg-white dark:bg-slate-900 text-primary font-bold shadow-2xs'
                      : 'text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <Table size={13} /> Bảng Audit
                </button>
              </div>
            </div>

            <span className="text-xs text-muted-foreground">
              Tổng số <span className="font-semibold text-foreground">{executionsTotal}</span> bản ghi audit · tự cập nhật mỗi 5 giây
            </span>
          </div>

          {execViewMode === 'waterfall' ? (
            <LatencyWaterfallChart
              traceData={executions}
              title="Biểu đồ Gantt Phân bổ Độ trễ MCP Server"
              subtitle="Trực quan hóa thời gian thực thi, điểm nghẽn và tiến trình từng bước gọi MCP"
            />
          ) : (
            <div className="border border-border/60 rounded-xl overflow-hidden bg-white dark:bg-slate-900/80 shadow-xs">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border/60 bg-slate-50 dark:bg-slate-800/50 text-muted-foreground font-semibold">
                  <th className="py-2.5 px-4">Thời gian</th>
                  <th className="py-2.5 px-4">Tên Công cụ</th>
                  <th className="py-2.5 px-3">Trạng thái</th>
                  <th className="py-2.5 px-3">Thời gian chạy</th>
                  <th className="py-2.5 px-4">Chi tiết kết quả</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {executions.map(exec => {
                  const dateStr = exec.started_at ? new Date(exec.started_at * 1000).toLocaleString('vi-VN') : '-';
                  return (
                    <tr key={exec.id || exec.execution_id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40">
                      <td className="py-3 px-4 font-mono text-[11px] text-muted-foreground">{dateStr}</td>
                      <td className="py-3 px-4 font-mono font-semibold text-foreground">{exec.tool_name}</td>
                      <td className="py-3 px-3"><StatusBadge status={exec.status} /></td>
                      <td className="py-3 px-3 font-mono text-muted-foreground">{exec.duration_ms ?? '-'}ms</td>
                      <td className="py-3 px-4 text-muted-foreground max-w-xs truncate" title={exec.error_message || JSON.stringify(exec.output_data)}>
                        {exec.error_message ? <span className="text-rose-500">{exec.error_message}</span> : (exec.output_data?.result || JSON.stringify(exec.output_data || {}))}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          )}
        </div>
      )}

      {/* Modal Add / Edit Server */}
      {showServerModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-xs">
          <div className="bg-white dark:bg-slate-900 border border-border rounded-2xl p-6 max-w-lg w-full space-y-4 shadow-xl">
            <h3 className="text-base font-bold text-foreground">
              {editingServer ? 'Chỉnh sửa MCP Server' : 'Đăng ký MCP Server Mới'}
            </h3>

            <form onSubmit={handleSaveServer} className="space-y-3 text-xs">
              <div>
                <label className="block font-medium text-muted-foreground mb-1">Tên máy chủ</label>
                <input
                  type="text"
                  required
                  value={serverFormData.name}
                  onChange={e => setServerFormData({ ...serverFormData, name: e.target.value })}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-xs"
                />
              </div>

              <div>
                <label className="block font-medium text-muted-foreground mb-1">Mô tả</label>
                <input
                  type="text"
                  value={serverFormData.description}
                  onChange={e => setServerFormData({ ...serverFormData, description: e.target.value })}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-xs"
                />
              </div>

              <div>
                <label className="block font-medium text-muted-foreground mb-1">Giao thức truyền vận (Transport)</label>
                <select
                  value={serverFormData.transport}
                  onChange={e => setServerFormData({ ...serverFormData, transport: e.target.value })}
                  className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-xs"
                >
                  <option value="stdio">STDIO (Standard Input/Output Process)</option>
                  <option value="streamable_http">Streamable HTTP (Remote Server Endpoint)</option>
                  <option value="sse">SSE / HTTP Remote Endpoint</option>
                </select>
              </div>

              {serverFormData.transport === 'stdio' ? (
                <div>
                  <label className="block font-medium text-muted-foreground mb-1">Lệnh thực thi (Command)</label>
                  <input
                    type="text"
                    required
                    value={serverFormData.command}
                    onChange={e => setServerFormData({ ...serverFormData, command: e.target.value })}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-xs font-mono"
                  />
                </div>
              ) : (
                <div>
                  <label className="block font-medium text-muted-foreground mb-1">Endpoint URL (SSE)</label>
                  <input
                    type="url"
                    required
                    value={serverFormData.endpoint_url}
                    onChange={e => setServerFormData({ ...serverFormData, endpoint_url: e.target.value })}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-lg px-3 py-2 text-xs font-mono"
                  />
                </div>
              )}

              <div className="pt-4 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowServerModal(false)}
                  className="px-4 py-2 rounded-lg border border-border text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  className="px-4 py-2 rounded-lg bg-primary text-white font-semibold"
                >
                  Lưu máy chủ
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Connect Notion Workspace */}
      {showNotionModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs animate-in fade-in duration-150">
          <div className="bg-white dark:bg-slate-900 border border-border rounded-2xl max-w-lg w-full shadow-2xl overflow-hidden space-y-0">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-border flex items-center justify-between bg-slate-50/50 dark:bg-slate-800/40">
              <div className="flex items-center gap-3">
                <div className="w-8 h-8 rounded-lg bg-slate-950 text-white dark:bg-white dark:text-slate-950 flex items-center justify-center font-bold text-sm font-serif">
                  N
                </div>
                <div>
                  <h3 className="text-sm font-bold text-foreground">Kết nối Notion Workspace</h3>
                  <p className="text-[11px] text-muted-foreground">Tích hợp Hosted MCP Server qua Streamable HTTP</p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setShowNotionModal(false)}
                className="w-7 h-7 rounded-lg flex items-center justify-center text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 text-sm"
              >
                ✕
              </button>
            </div>

            {/* Modal Tabs */}
            <div className="flex border-b border-border text-xs px-6 pt-2 bg-slate-50/30 dark:bg-slate-800/20 gap-4">
              <button
                type="button"
                onClick={() => setNotionModalTab('oauth')}
                className={cn(
                  "pb-2.5 font-semibold flex items-center gap-1.5 border-b-2 transition-colors",
                  notionModalTab === 'oauth'
                    ? "border-primary text-primary"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                )}
              >
                <Shield size={13} />
                <span>OAuth 2.0 PKCE (Khuyên dùng)</span>
                <span className="px-1.5 py-0.2 rounded text-[10px] bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-bold">1-Click</span>
              </button>
              <button
                type="button"
                onClick={() => setNotionModalTab('token')}
                className={cn(
                  "pb-2.5 font-semibold flex items-center gap-1.5 border-b-2 transition-colors",
                  notionModalTab === 'token'
                    ? "border-primary text-primary"
                    : "border-transparent text-muted-foreground hover:text-foreground"
                )}
              >
                <Key size={13} />
                <span>Nhập Token tĩnh</span>
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-6">
              {notionModalTab === 'oauth' ? (
                <div className="space-y-4 text-xs">
                  <div className="p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/80 text-[11px] space-y-2 text-muted-foreground">
                    <div className="font-semibold text-foreground flex items-center gap-1.5">
                      <Sparkles size={13} className="text-primary" />
                      <span>Cấu hình Notion MCP Client (Streamable HTTP):</span>
                    </div>
                    <pre className="p-2.5 rounded-lg bg-slate-900 text-slate-100 font-mono text-[11px] overflow-x-auto">
{`{
  "mcpServers": {
    "notion": {
      "url": "https://mcp.notion.com/mcp"
    }
  }
}`}
                    </pre>
                    <p className="leading-relaxed">
                      Hệ thống tự động sử dụng giao thức <strong>RFC 7591 (Dynamic Client Registration)</strong> kết hợp <strong>RFC 7636 (PKCE)</strong>. Bạn <strong>không cần cấu hình bất kỳ Client ID hay Client Secret</strong> nào trong file .env!
                    </p>
                  </div>

                  <div className="pt-2 flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowNotionModal(false)}
                      className="px-4 py-2 rounded-xl border border-border text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 font-medium"
                    >
                      Đóng
                    </button>
                    <button
                      type="button"
                      onClick={handleConnectNotionOAuth}
                      disabled={loadingNotion}
                      className="px-4 py-2 rounded-xl bg-slate-950 text-white dark:bg-white dark:text-slate-950 font-semibold shadow-xs hover:opacity-90 disabled:opacity-50 flex items-center gap-1.5"
                    >
                      {loadingNotion ? (
                        <>
                          <RefreshCw size={13} className="animate-spin" />
                          <span>Đang chuyển hướng...</span>
                        </>
                      ) : (
                        <>
                          <ExternalLink size={13} />
                          <span>Đăng nhập & Cấp quyền với Notion</span>
                        </>
                      )}
                    </button>
                  </div>
                </div>
              ) : (
                <form onSubmit={handleConnectNotionToken} className="space-y-4 text-xs">
                  <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/80 text-[11px] space-y-1.5 text-muted-foreground">
                    <div className="font-semibold text-foreground flex items-center gap-1.5">
                      <Info size={13} className="text-primary" />
                      <span>Các bước lấy Token:</span>
                    </div>
                    <ol className="list-decimal list-inside space-y-1 pl-1">
                      <li>Truy cập <a href="https://www.notion.so/profile/integrations" target="_blank" rel="noreferrer" className="text-primary font-medium underline inline-flex items-center gap-0.5">notion.so/profile/integrations <ExternalLink size={10} /></a> và bấm <strong>+ New integration</strong>.</li>
                      <li>Sao chép <strong>Internal Integration Secret</strong> (`ntn_...` hoặc `secret_...`).</li>
                      <li>Vào Notion &rarr; Mở trang cần cấp quyền &rarr; <code className="bg-slate-200 dark:bg-slate-700 px-1 rounded font-mono">...</code> &rarr; <strong>Connect to</strong> &rarr; Chọn Integration vừa tạo.</li>
                    </ol>
                  </div>

                  <div>
                    <label className="block font-semibold text-foreground mb-1">
                      Notion Integration Secret <span className="text-rose-500">*</span>
                    </label>
                    <div className="relative">
                      <input
                        type="password"
                        required
                        placeholder="ntn_... hoặc secret_..."
                        value={notionTokenInput}
                        onChange={e => setNotionTokenInput(e.target.value)}
                        className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3 py-2.5 text-xs font-mono focus:ring-2 focus:ring-primary/20 focus:border-primary outline-hidden"
                      />
                      <Lock size={13} className="absolute right-3 top-3 text-muted-foreground" />
                    </div>
                  </div>

                  <div>
                    <label className="block font-semibold text-foreground mb-1">
                      Tên gợi nhớ Workspace <span className="text-muted-foreground font-normal">(tùy chọn)</span>
                    </label>
                    <input
                      type="text"
                      placeholder="VD: Nông trại Dứa Tiền Giang"
                      value={notionWorkspaceNameInput}
                      onChange={e => setNotionWorkspaceNameInput(e.target.value)}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3 py-2 text-xs focus:ring-2 focus:ring-primary/20 focus:border-primary outline-hidden"
                    />
                  </div>

                  <div className="pt-2 flex justify-end gap-2">
                    <button
                      type="button"
                      onClick={() => setShowNotionModal(false)}
                      className="px-4 py-2 rounded-xl border border-border text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 font-medium"
                    >
                      Hủy
                    </button>
                    <button
                      type="submit"
                      disabled={connectingToken || !notionTokenInput.trim()}
                      className="px-4 py-2 rounded-xl bg-slate-950 text-white dark:bg-white dark:text-slate-950 font-semibold shadow-xs hover:opacity-90 disabled:opacity-50 flex items-center gap-1.5"
                    >
                      {connectingToken ? (
                        <>
                          <RefreshCw size={13} className="animate-spin" />
                          <span>Đang xác thực...</span>
                        </>
                      ) : (
                        <>
                          <Link2 size={13} />
                          <span>Lưu & Kết nối</span>
                        </>
                      )}
                    </button>
                  </div>
                </form>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ========================================================================= */}
      {/* TOOL DETAIL MODAL */}
      {/* ========================================================================= */}
      <AnimatePresence>
        {selectedToolDetail && (() => {
          const meta = getLocalizedTool(selectedToolDetail);
          const properties = selectedToolDetail.input_schema?.properties || {};
          const requiredProps = selectedToolDetail.input_schema?.required || [];

          return (
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm"
              onClick={() => setSelectedToolDetail(null)}
            >
              <motion.div
                initial={{ scale: 0.95, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                exit={{ scale: 0.95, opacity: 0 }}
                className="glass-card bg-white dark:bg-slate-900 border border-border/80 w-full max-w-3xl max-h-[85vh] flex flex-col p-0 overflow-hidden rounded-2xl shadow-2xl"
                onClick={e => e.stopPropagation()}
              >
                {/* Header */}
                <div className="flex items-center justify-between p-5 border-b border-border/50 bg-slate-50/50 dark:bg-slate-800/40">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-bold text-base text-foreground flex items-center gap-2">
                        <Wrench size={18} className="text-primary" />
                        {meta.displayName}
                      </h3>
                      <span className="font-mono text-xs px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-muted-foreground border border-border/60" title="Định danh Machine-readable API">
                        {selectedToolDetail.name}
                      </span>
                      <span className={cn(
                        "px-2 py-0.5 rounded-full text-[10px] font-bold",
                        selectedToolDetail.enabled ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" : "bg-slate-200 dark:bg-slate-700 text-slate-500"
                      )}>
                        {selectedToolDetail.enabled ? 'HOẠT ĐỘNG' : 'ĐÃ TẮT'}
                      </span>
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Nhà cung cấp: <strong className="text-foreground">{meta.provider}</strong> • Phân loại: <strong className="text-foreground">{meta.category}</strong>
                    </p>
                  </div>
                  <button
                    onClick={() => setSelectedToolDetail(null)}
                    className="text-muted-foreground hover:text-foreground p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  >
                    <XCircle size={20} />
                  </button>
                </div>

                {/* Modal Content */}
                <div className="p-6 overflow-y-auto space-y-5 text-xs custom-scrollbar">
                  {/* Description */}
                  <div className="space-y-1.5">
                    <h4 className="font-bold text-foreground text-xs uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                      <FileText size={13} className="text-primary" /> Mô tả chức năng
                    </h4>
                    <p className="text-foreground leading-relaxed bg-slate-50 dark:bg-slate-800/60 p-3 rounded-xl border border-border/40 text-xs">
                      {meta.description}
                    </p>
                  </div>

                  {/* Capability */}
                  <div className="space-y-1.5">
                    <h4 className="font-bold text-foreground text-xs uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                      <Sparkles size={13} className="text-amber-500" /> Năng lực & Ứng dụng Nông học
                    </h4>
                    <p className="text-muted-foreground leading-relaxed bg-slate-50 dark:bg-slate-800/60 p-3 rounded-xl border border-border/40 text-xs">
                      {meta.capability}
                    </p>
                  </div>

                  {/* Technical Metadata Grid */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border/40 space-y-0.5">
                      <span className="text-[11px] text-muted-foreground">Tác động dữ liệu:</span>
                      <div className="font-semibold text-foreground">
                        {meta.isMutating ? 'Có tác động ghi' : 'Chỉ đọc'}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border/40 space-y-0.5">
                      <span className="text-[11px] text-muted-foreground">Quyền yêu cầu:</span>
                      <div className="font-semibold font-mono text-foreground truncate">
                        {selectedToolDetail.required_permission || 'Công khai'}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border/40 space-y-0.5">
                      <span className="text-[11px] text-muted-foreground">Server ID:</span>
                      <div className="font-semibold font-mono text-foreground truncate">
                        {selectedToolDetail.server_id || 'internal'}
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border/40 space-y-0.5">
                      <span className="text-[11px] text-muted-foreground">Xác nhận 2 bước:</span>
                      <div className="font-semibold text-foreground">
                        {selectedToolDetail.requires_confirmation ? 'Bắt buộc xác thực' : 'Tự động'}
                      </div>
                    </div>
                  </div>

                  {/* Input Schema Parameters */}
                  <div className="space-y-2">
                    <h4 className="font-bold text-foreground text-xs uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                      <Code2 size={13} className="text-blue-500" /> Tham số Đầu vào (Input Schema)
                    </h4>

                    {Object.keys(properties).length === 0 ? (
                      <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-border/40 text-muted-foreground text-center">
                        Công cụ này không yêu cầu tham số đầu vào (arguments: {}).
                      </div>
                    ) : (
                      <div className="border border-border/60 rounded-xl overflow-hidden divide-y divide-border/40">
                        {Object.entries(properties).map(([paramName, paramDef]) => {
                          const isReq = requiredProps.includes(paramName);
                          return (
                            <div key={paramName} className="p-3 bg-white dark:bg-slate-900/60 space-y-1">
                              <div className="flex items-center justify-between">
                                <div className="flex items-center gap-2">
                                  <span className="font-mono font-bold text-primary text-xs">{paramName}</span>
                                  <span className="font-mono text-[10px] px-1.5 py-0.2 rounded bg-slate-100 dark:bg-slate-800 text-muted-foreground border">
                                    {paramDef.type || 'any'}
                                  </span>
                                </div>
                                {isReq ? (
                                  <span className="text-[10px] font-semibold text-rose-600 bg-rose-500/10 px-2 py-0.5 rounded-full border border-rose-500/20">
                                    Bắt buộc
                                  </span>
                                ) : (
                                  <span className="text-[10px] text-muted-foreground">Tùy chọn</span>
                                )}
                              </div>
                              {paramDef.description && (
                                <p className="text-muted-foreground text-[11px] leading-relaxed">{paramDef.description}</p>
                              )}
                              {paramDef.enum && (
                                <div className="text-[10px] font-mono text-muted-foreground">
                                  Giá trị cho phép: [{paramDef.enum.join(', ')}]
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>

                  {/* Raw JSON Schema viewer */}
                  <div className="space-y-1.5">
                    <span className="text-[11px] font-semibold text-muted-foreground">Lược đồ JSON Schema thô (Machine-readable Contract):</span>
                    <pre className="p-3 rounded-xl bg-slate-950 text-slate-300 font-mono text-[11px] overflow-x-auto max-h-40 custom-scrollbar">
                      {JSON.stringify(selectedToolDetail.input_schema || {}, null, 2)}
                    </pre>
                  </div>
                </div>

                {/* Footer Actions */}
                <div className="p-4 border-t border-border/50 bg-slate-50/50 dark:bg-slate-800/40 flex items-center justify-between gap-3">
                  <span className="text-[11px] text-muted-foreground truncate">
                    Tên API: <code className="font-mono font-bold text-foreground">{selectedToolDetail.name}</code>
                  </span>
                  <div className="flex items-center gap-2 shrink-0">
                    <button
                      type="button"
                      onClick={() => setSelectedToolDetail(null)}
                      className="px-4 py-2 rounded-xl border border-border text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 font-medium transition-colors"
                    >
                      Đóng
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        const t = selectedToolDetail;
                        setSelectedToolDetail(null);
                        handleSelectToolForConsole(t);
                      }}
                      className="px-4 py-2 rounded-xl bg-primary text-white hover:bg-primary-hover font-semibold shadow-xs flex items-center gap-1.5 transition-colors"
                    >
                      <Terminal size={13} />
                      <span>Mở trong Bàn điều khiển Thực thi</span>
                    </button>
                  </div>
                </div>
              </motion.div>
            </motion.div>
          );
        })()}
      </AnimatePresence>

    </div>
  );
}
