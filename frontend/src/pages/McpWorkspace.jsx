import React, { useState, useEffect, useMemo } from 'react';
import {
  Server, Wrench, ListChecks, Play, RefreshCw, Plus, Search,
  CheckCircle2, XCircle, Clock, AlertTriangle, Shield, Terminal,
  Globe, Power, Eye, Filter, Code2, ArrowUpRight, Cpu, Layers,
  ChevronRight, Sparkles, Send, Check, AlertCircle, Copy
} from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import toast from 'react-hot-toast';
import api from '../lib/api';
import { cn } from '../lib/utils';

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
    PENDING: <Clock size={13} />,
    DISCONNECTED: <Power size={13} />,
  };

  const normalized = status ? status.toUpperCase() : 'PENDING';
  const style = styles[normalized] || styles.PENDING;
  const icon = icons[normalized] || icons.PENDING;

  return (
    <span className={cn("inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border", style)}>
      {icon}
      <span>{normalized}</span>
    </span>
  );
};

export default function McpWorkspace() {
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
  const [toolSearch, setToolSearch] = useState('');
  const [toolSourceFilter, setToolSourceFilter] = useState('ALL'); // ALL | INTERNAL | EXTERNAL
  const [selectedToolDetail, setSelectedToolDetail] = useState(null);

  // Execution History State
  const [executions, setExecutions] = useState([]);
  const [loadingExecutions, setLoadingExecutions] = useState(false);
  const [execFilterTool, setExecFilterTool] = useState('');
  const [execFilterStatus, setExecFilterStatus] = useState('');
  const [selectedExecDetail, setSelectedExecDetail] = useState(null);

  // Execution Console State
  const [consoleSelectedTool, setConsoleSelectedTool] = useState(null);
  const [consoleArgsJson, setConsoleArgsJson] = useState('{}');
  const [consoleFarmId, setConsoleFarmId] = useState('');
  const [isExecuting, setIsExecuting] = useState(false);
  const [consoleResult, setConsoleResult] = useState(null);
  const [consoleResultTab, setConsoleResultTab] = useState('content'); // content | raw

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

  const fetchTools = async () => {
    setLoadingTools(true);
    try {
      const res = await api.get('/mcp/tools?page=1&page_size=100');
      const toolList = res.items || res.data?.items || (Array.isArray(res) ? res : []);
      setTools(toolList);
      if (toolList.length > 0 && !consoleSelectedTool) {
        setConsoleSelectedTool(toolList[0]);
        initDefaultArgs(toolList[0]);
      }
    } catch (err) {
      toast.error('Lỗi tải danh sách MCP Tools');
    } finally {
      setLoadingTools(false);
    }
  };

  const fetchExecutions = async () => {
    setLoadingExecutions(true);
    try {
      let url = '/mcp/executions?page=1&page_size=30';
      if (execFilterTool) url += `&tool_name=${execFilterTool}`;
      if (execFilterStatus) url += `&status=${execFilterStatus}`;
      const res = await api.get(url);
      setExecutions(res.items || res.data?.items || (Array.isArray(res) ? res : []));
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
  };

  useEffect(() => {
    refreshAll();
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
      toast.success(`Đã ${newStatus ? 'kích hoạt' : 'tắt'} máy chủ ${server.name}`);
      fetchServers();
    } catch (err) {
      toast.error(err.message || 'Lỗi cập nhật máy chủ');
    }
  };

  const handleDiscoverServer = async (serverId) => {
    setDiscoveringServerId(serverId);
    try {
      const res = await api.post(`/mcp/servers/${serverId}/discover`);
      toast.success(`Khám phá thành công ${res.data?.length || 0} công cụ từ MCP Server`);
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

    // Safety Interlock check on Physical Actuation
    if (consoleSelectedTool.name === 'device.control' || consoleSelectedTool.side_effect) {
      const confirmRun = window.confirm(
        `CẢNH BÁO AN TOÀN IOT:\nCông cụ '${consoleSelectedTool.name}' có tác động vật lý lên thiết bị nông trại.\nBạn có chắc chắn muốn phát lệnh thực thi không?`
      );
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

  // Tool Counts by Source
  const toolCounts = useMemo(() => {
    const internal = tools.filter(t => (t.source_type || 'INTERNAL').toUpperCase() === 'INTERNAL' && !t.server_id).length;
    const external = tools.filter(t => (t.source_type || '').toUpperCase() === 'REMOTE' || (t.source_type || '').toUpperCase() === 'EXTERNAL' || !!t.server_id).length;
    return { all: tools.length, internal, external };
  }, [tools]);

  // Filtered Tools
  const filteredTools = useMemo(() => {
    let list = tools;
    if (toolSourceFilter === 'INTERNAL') {
      list = list.filter(t => (t.source_type || 'INTERNAL').toUpperCase() === 'INTERNAL' && !t.server_id);
    } else if (toolSourceFilter === 'EXTERNAL') {
      list = list.filter(t => (t.source_type || '').toUpperCase() === 'REMOTE' || (t.source_type || '').toUpperCase() === 'EXTERNAL' || !!t.server_id);
    }
    if (!toolSearch) return list;
    const q = toolSearch.toLowerCase();
    return list.filter(t => t.name.toLowerCase().includes(q) || (t.description && t.description.toLowerCase().includes(q)));
  }, [tools, toolSearch, toolSourceFilter]);

  const stats = useMemo(() => {
    const activeToolsCount = tools.filter(t => t.enabled).length;
    const activeServersCount = servers.filter(s => s.enabled).length;
    const successExecutions = executions.filter(e => e.status === 'SUCCESS').length;
    const rate = executions.length > 0 ? Math.round((successExecutions / executions.length) * 100) : 100;
    return {
      totalServers: servers.length,
      activeServers: activeServersCount,
      totalTools: tools.length,
      activeTools: activeToolsCount,
      totalExecutions: executions.length,
      successRate: rate,
    };
  }, [servers, tools, executions]);

  return (
    <div className="max-w-[1600px] mx-auto px-4 py-6 space-y-6">

      {/* Top Header */}
      <div className="flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between pb-4 border-b border-border/50">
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
      <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-900 p-1 rounded-xl border border-border/50 w-fit text-xs font-medium">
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
          <ListChecks size={15} /> Nhật ký Thực thi ({executions.length})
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
                <span className="text-2xl font-bold text-foreground">{stats.activeTools}</span>
                <span className="text-xs text-muted-foreground">/ {stats.totalTools} khả dụng</span>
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

                <div className="pt-3 border-t border-border/40 flex items-center justify-between">
                  <button
                    onClick={() => handleToggleServer(server)}
                    className={cn(
                      "px-2.5 py-1 rounded text-xs font-medium transition-colors",
                      server.enabled ? "bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 text-muted-foreground" : "bg-emerald-500/10 text-emerald-600 hover:bg-emerald-500/20"
                    )}
                  >
                    {server.enabled ? 'Tắt server' : 'Kích hoạt'}
                  </button>

                  <button
                    onClick={() => handleDiscoverServer(server.id)}
                    disabled={discoveringServerId === server.id}
                    className="flex items-center gap-1 px-2.5 py-1 rounded text-xs font-semibold bg-primary/10 text-primary hover:bg-primary/20"
                  >
                    <RefreshCw size={12} className={discoveringServerId === server.id ? "motion-safe:animate-spin" : ""} />
                    <span>Đồng bộ Tools</span>
                  </button>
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
            <div className="flex items-center gap-1 p-1 bg-slate-100 dark:bg-slate-800/80 rounded-lg text-xs">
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
                    ? "bg-white dark:bg-slate-700 text-blue-600 dark:text-blue-400 shadow-xs font-semibold"
                    : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Cpu size={13} className="text-blue-500" />
                Nội bộ ({toolCounts.internal})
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
                Ngoại vi / MCP ({toolCounts.external})
              </button>
            </div>

            <div className="flex items-center gap-3 w-full sm:w-auto">
              <div className="relative flex-1 sm:w-64">
                <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Tìm kiếm công cụ MCP..."
                  value={toolSearch}
                  onChange={e => setToolSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-1.5 text-xs bg-white dark:bg-slate-900 border border-border/60 rounded-lg outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="text-xs text-muted-foreground whitespace-nowrap">
                Hiển thị <span className="font-semibold text-foreground">{filteredTools.length}</span> / {tools.length}
              </div>
            </div>
          </div>

          <div className="border border-border/60 rounded-xl overflow-hidden bg-white dark:bg-slate-900/80 shadow-xs">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-border/60 bg-slate-50 dark:bg-slate-800/50 text-muted-foreground font-semibold">
                  <th className="py-2.5 px-4">Tên Công cụ</th>
                  <th className="py-2.5 px-3">Nguồn</th>
                  <th className="py-2.5 px-4">Mô tả</th>
                  <th className="py-2.5 px-3">Tác động</th>
                  <th className="py-2.5 px-3">Quyền yêu cầu</th>
                  <th className="py-2.5 px-3">Trạng thái</th>
                  <th className="py-2.5 px-4 text-right">Thao tác</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/40">
                {filteredTools.map(tool => {
                  const isStateChanging = tool.side_effect || tool.name.startsWith('device.') || tool.name.startsWith('iot.');
                  const isExternal = (tool.source_type || '').toUpperCase() === 'REMOTE' || (tool.source_type || '').toUpperCase() === 'EXTERNAL' || !!tool.server_id;
                  return (
                    <tr key={tool.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors">
                      <td className="py-3 px-4 font-mono font-semibold text-foreground">
                        {tool.name}
                      </td>
                      <td className="py-3 px-3">
                        {isExternal ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-purple-500/10 text-purple-600 dark:text-purple-400 border border-purple-500/20">
                            <Globe size={10} /> Ngoại vi
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20">
                            <Cpu size={10} /> Nội bộ
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-muted-foreground max-w-xs truncate" title={tool.description}>
                        {tool.description || '-'}
                      </td>
                      <td className="py-3 px-3">
                        <span className={cn(
                          "inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-semibold border",
                          isStateChanging
                            ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20"
                            : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                        )}>
                          {isStateChanging ? 'Có tác động' : 'Chỉ đọc'}
                        </span>
                      </td>
                      <td className="py-3 px-3 font-mono text-[11px] text-muted-foreground">
                        {tool.required_permission || 'Công khai'}
                      </td>
                      <td className="py-3 px-3">
                        <span className={cn(
                          "px-2 py-0.5 rounded-full text-[10px] font-bold",
                          tool.enabled ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400" : "bg-slate-200 dark:bg-slate-700 text-slate-500"
                        )}>
                          {tool.enabled ? 'ACTIVE' : 'DISABLED'}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right space-x-2">
                        <button
                          onClick={() => handleSelectToolForConsole(tool)}
                          className="px-2.5 py-1 rounded bg-primary/10 text-primary hover:bg-primary/20 font-medium text-[11px] transition-colors inline-flex items-center gap-1"
                        >
                          <Terminal size={11} /> Test Console
                        </button>
                        <button
                          onClick={() => handleToggleTool(tool)}
                          className="px-2 py-1 rounded border border-border hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground text-[11px]"
                        >
                          {tool.enabled ? 'Tắt' : 'Bật'}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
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
                {tools.map(t => (
                  <option key={t.id} value={t.name}>{t.name} ({t.enabled ? 'Active' : 'Disabled'})</option>
                ))}
              </select>
            </div>

            {consoleSelectedTool && (
              <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/40 text-xs space-y-2">
                <div className="font-medium text-foreground">{consoleSelectedTool.description}</div>
                <div className="flex flex-wrap gap-2 text-[10px]">
                  <span className={cn(
                    "px-2 py-0.5 rounded font-semibold font-mono",
                    ((consoleSelectedTool.source_type || '').toUpperCase() === 'REMOTE' || !!consoleSelectedTool.server_id)
                      ? "bg-purple-500/10 text-purple-600 dark:text-purple-400 border border-purple-500/20"
                      : "bg-blue-500/10 text-blue-600 dark:text-blue-400 border border-blue-500/20"
                  )}>
                    Nguồn: {((consoleSelectedTool.source_type || '').toUpperCase() === 'REMOTE' || !!consoleSelectedTool.server_id) ? 'MCP Ngoại vi' : 'Nội bộ'}
                  </span>
                  <span className="px-2 py-0.5 rounded bg-primary/10 text-primary font-mono border border-primary/20">
                    Quyền: {consoleSelectedTool.required_permission || 'Công khai'}
                  </span>
                  <span className={cn(
                    "px-2 py-0.5 rounded font-semibold border",
                    consoleSelectedTool.side_effect ? "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/20 font-bold" : "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border-emerald-500/20"
                  )}>
                    {consoleSelectedTool.side_effect ? 'Có tác động (State-changing)' : 'Chỉ đọc (Read-only)'}
                  </span>
                </div>
              </div>
            )}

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
            </div>

            <span className="text-xs text-muted-foreground">
              Tổng số <span className="font-semibold text-foreground">{executions.length}</span> bản ghi audit
            </span>
          </div>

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

    </div>
  );
}
