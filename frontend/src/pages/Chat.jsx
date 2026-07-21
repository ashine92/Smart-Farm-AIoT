import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Send, Bot, User, Sparkles, Plus, Trash2, Square, MessageSquare, Clock, X, Menu, Paperclip, Mic, Image as ImageIcon, CheckCircle2, ChevronRight, ChevronDown } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { motion, AnimatePresence } from 'framer-motion';
import { cn } from '../lib/utils';
import ChatToolInfoPopover from '../components/ChatToolInfoPopover';

const WELCOME_MESSAGE = {
  role: 'assistant',
  content: 'Xin chào! Tôi là trợ lý AI của Trang trại Thông minh. Tôi có thể hỗ trợ bạn các công việc sau:\n\n* 🌱 **Giám sát môi trường:** Phân tích dữ liệu cảm biến nhiệt độ, độ ẩm, ánh sáng.\n* 🐛 **Phát hiện sâu bệnh:** Phân tích hình ảnh để chuẩn đoán bệnh trên cây xà lách.\n* ⚙️ **Quản lý thiết bị:** Nhận diện và điều khiển máy bơm, quạt gió tự động.\n* 📊 **Đưa ra khuyến nghị:** Gợi ý lịch tưới tiêu và cách xử lý khi có cảnh báo bất thường.\n\nHôm nay tôi có thể giúp gì cho bạn?',
  agent: 'farm_agent'
};

// ---------------------------------------------------------------------------
// Content Cleaning Utilities
// ---------------------------------------------------------------------------

function cleanAssistantContent(raw) {
  if (!raw) return '';
  let text = raw;
  text = text.replace(/```(?:tool_call|json)\s*[\s\S]*?```/g, '');
  text = text.replace(/\{[^{}]*"tool"\s*:\s*"[^"]*"[^{}]*\}/g, '');
  text = text.replace(/"arguments"\s*:\s*\{[^}]*\}/g, '');
  text = text.replace(/\*?\(⏱️[^)]*\)\*?/g, '');
  text = text.replace(/⚙️\s*\*\*Đang gọi:.*?\*\*/g, '');
  text = text.replace(/✅\s*\*\*Đã có kết quả.*?\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*/g, '');
  text = text.replace(/⏹\s*\*\*Đã dừng suy luận.*?\*\*/g, '');
  text = text.replace(/\[Agent requested tool creation for:.*?\]/g, '');
  text = text.replace(/\[ACTION_REQUIRED\]:[^\n]*/g, '');
  text = text.replace(/\[AGENT_TRACE\][\s\S]*?\[\/AGENT_TRACE\]/g, '');
  text = text.replace(/\n{3,}/g, '\n\n');
  text = text.trim();
  return text;
}

function extractTraceFromContent(raw) {
  if (!raw) return { content: '', trace: null };
  const traceMatch = raw.match(/\[AGENT_TRACE\]([\s\S]*?)\[\/AGENT_TRACE\]/);
  let trace = null;
  if (traceMatch) {
    try { trace = JSON.parse(traceMatch[1]); } catch { }
  }
  return { content: cleanAssistantContent(raw), trace };
}

const TOOL_DISPLAY_NAMES = {
  'weather.get_current': '🌤️ Thời tiết hiện tại',
  'weather.get_forecast': '📅 Dự báo thời tiết',
  'thingsboard.get_telemetry': '📊 Dữ liệu cảm biến',
  'thingsboard.send_command': '⚙️ Điều khiển thiết bị',
  'thingsboard.get_devices': '📱 Danh sách thiết bị',
  'database.query_sensors': '🗄️ Truy vấn cảm biến DB',
  'database.get_devices': '🗄️ Truy vấn thiết bị DB',
  'database.get_alarms': '🚨 Lịch sử cảnh báo',
  'knowledge.search': '📚 Tìm kiếm kiến thức',
  'notification.send': '📧 Gửi thông báo',
  'filesystem.write_report': '📝 Viết báo cáo',
  'filesystem.read_file': '📂 Đọc tệp',
  'filesystem.list_reports': '📂 Danh sách báo cáo',
  'web_search.search': '🔍 Tìm kiếm web',
};

function detectStatusMessage(chunk) {
  if (/⚙️\s*\*\*Đang gọi/.test(chunk)) {
    const match = chunk.match(/`([^`]+)`/);
    return { statusText: `🔄 Đang lấy dữ liệu từ ${match ? match[1] : ''}...` };
  }
  if (/✅\s*\*\*Đã có kết quả/.test(chunk)) {
    return { statusText: '🧠 Đang phân tích kết quả...' };
  }
  if (/⚠️\s*\*\*Công cụ/.test(chunk)) {
    return { statusText: '⚠️ Đang thử phương pháp khác...' };
  }
  return null;
}

function stripUnclosedToolBlocks(text) {
  if (!text) return '';
  const fences = text.match(/```/g);
  if (fences && fences.length % 2 !== 0) {
    const lastFenceIdx = text.lastIndexOf('```');
    text = text.substring(0, lastFenceIdx);
  }
  const lastOpen = text.lastIndexOf('{');
  const lastClose = text.lastIndexOf('}');
  if (lastOpen > lastClose) {
    const fragment = text.substring(lastOpen);
    if (/"tool"/.test(fragment) || /^\{\s*$/.test(fragment) || /"arguments"/.test(fragment)) {
      text = text.substring(0, lastOpen);
    }
  }
  const traceOpen = text.lastIndexOf('[AGENT_TRACE]');
  const traceClose = text.lastIndexOf('[/AGENT_TRACE]');
  if (traceOpen > traceClose) {
    text = text.substring(0, traceOpen);
  }
  return text;
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function Chat() {
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [loadingSessions, setLoadingSessions] = useState(true);

  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [toolStatus, setToolStatus] = useState('');
  
  const messagesEndRef = useRef(null);
  const readerRef = useRef(null);
  const [scrollTick, setScrollTick] = useState(0);

  const [llmStatus, setLlmStatus] = useState({ provider: 'ollama', model: 'qwen2.5', available_providers: [] });
  const [actionRequired, setActionRequired] = useState(null);
  const [toolApproval, setToolApproval] = useState(null);
  const [isBuildingTool, setIsBuildingTool] = useState(false);

  const token = localStorage.getItem('accessToken');
  const authHeaders = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => { scrollToBottom(); }, [messages.length, scrollToBottom]);
  useEffect(() => { scrollToBottom(); }, [scrollTick, scrollToBottom]);

  const fetchLLMStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/llm/status', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setLlmStatus(data);
      }
    } catch (e) { }
  }, []);

  useEffect(() => {
    fetchLLMStatus();
    const handleLlmSwitch = (e) => setLlmStatus(prev => ({ ...prev, provider: e.detail.provider, model: e.detail.model }));
    window.addEventListener('llm_switched', handleLlmSwitch);
    return () => window.removeEventListener('llm_switched', handleLlmSwitch);
  }, [fetchLLMStatus]);

  const fetchSessions = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setSessions(data.data || []);
      }
    } catch (e) { } finally {
      setLoadingSessions(false);
    }
  }, []);

  const loadSession = useCallback(async (sessionId) => {
    setActiveSessionId(sessionId);
    try {
      const res = await fetch(`/api/v1/chat/sessions/${sessionId}`, { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        const session = data.data;
        if (session.messages && session.messages.length > 0) {
          const cleaned = session.messages
            .filter(m => m.role === 'user' || m.role === 'assistant')
            .map(m => {
              if (m.role === 'assistant') {
                const { content, trace } = extractTraceFromContent(m.content);
                return { role: m.role, content, agent: 'farm_agent', trace };
              }
              return { role: m.role, content: m.content || '' };
            })
            .filter(m => m.content.length > 0);
          setMessages(cleaned.length > 0 ? cleaned : [WELCOME_MESSAGE]);
        } else {
          setMessages([WELCOME_MESSAGE]);
        }
      }
    } catch (e) { }
  }, []);

  const createNewSession = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ title: 'Cuộc trò chuyện mới' }),
      });
      if (res.ok) {
        const data = await res.json();
        setActiveSessionId(data.data.id);
        setMessages([WELCOME_MESSAGE]);
        await fetchSessions();
      }
    } catch (e) { }
  }, [fetchSessions]);

  const deleteSession = useCallback(async (sessionId, e) => {
    e.stopPropagation();
    if (!confirm('Xóa cuộc trò chuyện này?')) return;
    try {
      await fetch(`/api/v1/chat/sessions/${sessionId}`, { method: 'DELETE', headers: authHeaders });
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([WELCOME_MESSAGE]);
      }
      await fetchSessions();
    } catch (e) { }
  }, [activeSessionId, fetchSessions]);

  useEffect(() => { fetchSessions(); }, [fetchSessions]);

  const handleStop = async () => {
    if (readerRef.current) {
      try { await readerRef.current.cancel(); } catch {}
      readerRef.current = null;
    }
    if (activeSessionId) {
      try {
        await fetch('/api/v1/chat/stop', {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ session_id: activeSessionId }),
        });
      } catch {}
    }
    setIsStreaming(false);
    setIsTyping(false);
    setToolStatus('');
  };

  const handleSend = async () => {
    if (!input.trim() || isStreaming) return;
    const userMsg = { role: 'user', content: input };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsTyping(true);
    setIsStreaming(true);
    setToolStatus('');

    let sessionId = activeSessionId;
    if (!sessionId) {
      try {
        const res = await fetch('/api/v1/chat/sessions', {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({ title: input.slice(0, 50) }),
        });
        if (res.ok) {
          const data = await res.json();
          sessionId = data.data.id;
          setActiveSessionId(sessionId);
          fetchSessions();
        }
      } catch {}
    }

    try {
      if (!token) { window.location.href = '/login'; return; }
      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ message: userMsg.content, session_id: sessionId }),
      });
      if (response.status === 401) {
        localStorage.removeItem('accessToken');
        window.location.href = '/login';
        return;
      }
      if (!response.ok) throw new Error('Network response was not ok');

      const reader = response.body.getReader();
      readerRef.current = reader;
      const decoder = new TextDecoder('utf-8');
      let rawAccumulator = '';
      let assistantAdded = false;

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        const lines = chunk.split('\n\n');

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const dataStr = line.substring(6);
            if (dataStr === '[DONE]') break;
            try {
              const data = JSON.parse(dataStr);
              if (data.error) continue;
              if (data.content) {
                if (data.content.includes('[ACTION_REQUIRED]:')) {
                  setActionRequired({ task: data.content.split('[ACTION_REQUIRED]:')[1].trim() });
                }
                const status = detectStatusMessage(data.content);
                if (status) { setToolStatus(status.statusText); setIsTyping(true); }

                rawAccumulator += data.content;
                let displayContent = cleanAssistantContent(rawAccumulator);
                displayContent = stripUnclosedToolBlocks(displayContent).trim();

                if (!displayContent) continue;
                setIsTyping(false);
                setToolStatus('');

                if (!assistantAdded) {
                  assistantAdded = true;
                  setMessages(prev => [...prev, { role: 'assistant', content: displayContent, agent: 'farm_agent' }]);
                } else {
                  setMessages(prev => {
                    const newMsgs = [...prev];
                    newMsgs[newMsgs.length - 1].content = displayContent;
                    return newMsgs;
                  });
                }
                setScrollTick(t => t + 1);
              }
            } catch (e) { }
          }
        }
      }
      readerRef.current = null;
      if (!assistantAdded) {
        setMessages(prev => [...prev, { role: 'assistant', content: '✅ Đã xử lý xong.', agent: 'farm_agent' }]);
      }
      setMessages(prev => {
        const newMsgs = [...prev];
        const lastIdx = newMsgs.length - 1;
        if (newMsgs[lastIdx]?.role === 'assistant') {
          const { content, trace } = extractTraceFromContent(rawAccumulator);
          newMsgs[lastIdx] = { ...newMsgs[lastIdx], content: content || newMsgs[lastIdx].content, trace: trace || newMsgs[lastIdx].trace };
        }
        return newMsgs;
      });
      fetchSessions();
    } catch (error) {
      setMessages(prev => [...prev, { role: 'assistant', content: '❌ Xin lỗi, kết nối thất bại.', agent: 'system' }]);
    } finally {
      setIsStreaming(false);
      setIsTyping(false);
      setToolStatus('');
    }
  };

  const handleBuildTool = async () => {
    if (!actionRequired) return;
    setIsBuildingTool(true);
    setActionRequired(null);
    try {
      const res = await fetch('/api/v1/chat/tools/generate', {
        method: 'POST', headers: authHeaders, body: JSON.stringify({ task: actionRequired.task }),
      });
      if (res.ok) setToolApproval(await res.json());
    } catch (e) { } finally { setIsBuildingTool(false); }
  };

  const handleApproveTool = async () => {
    if (!toolApproval) return;
    setIsBuildingTool(true);
    try {
      const res = await fetch('/api/v1/chat/tools/approve', {
        method: 'POST', headers: authHeaders, body: JSON.stringify(toolApproval),
      });
      if (res.ok) { alert('Thành công!'); setToolApproval(null); }
    } catch (e) { } finally { setIsBuildingTool(false); }
  };

  const quickActions = [
    { text: '🌤 Weather', full: 'Thời tiết hôm nay thế nào?' },
    { text: '🌱 Plant Health', full: 'Cây xà lách của tôi thế nào?' },
    { text: '📈 Sensor Analysis', full: 'Tóm tắt dữ liệu cảm biến' },
    { text: '💧 Irrigation', full: 'Khi nào cần tưới nước?' }
  ];

  const providerColor = llmStatus.provider === 'azure' ? 'text-primary' : 'text-amber-500';
  const providerLabel = llmStatus.provider === 'azure' ? `Azure (${llmStatus.model})` : `Ollama (${llmStatus.model})`;

  return (
    <div className="flex h-[calc(100vh-72px)] overflow-hidden w-full max-w-[1600px] mx-auto bg-background">
      
      {/* Sidebar (ChatGPT Style) */}
      <AnimatePresence initial={false}>
        {sidebarOpen && (
          <motion.div
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: 280, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ type: "spring", bounce: 0, duration: 0.3 }}
            className="h-full border-r border-border/50 bg-slate-50 dark:bg-slate-900 flex flex-col flex-shrink-0"
          >
            <div className="p-3">
              <button
                onClick={createNewSession}
                className="w-full flex items-center justify-between p-2.5 rounded-lg bg-white dark:bg-slate-800 border border-border/50 hover:bg-slate-50 dark:hover:bg-slate-700 transition-colors shadow-sm font-medium text-sm text-foreground"
              >
                <div className="flex items-center gap-2"><Plus size={16} /> New chat</div>
                <div className="w-5 h-5 rounded flex items-center justify-center bg-slate-100 dark:bg-slate-900 text-muted-foreground"><MessageSquare size={12} /></div>
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-3 pb-3 space-y-6">
              <div>
                <div className="text-xs font-semibold text-muted-foreground px-2 mb-2">Recent</div>
                {loadingSessions ? (
                  <div className="px-2 text-sm text-muted-foreground">Loading...</div>
                ) : sessions.length === 0 ? (
                  <div className="px-2 text-sm text-muted-foreground">No conversations</div>
                ) : (
                  sessions.map(session => (
                    <div
                      key={session.id}
                      onClick={() => loadSession(session.id)}
                      className={cn(
                        "group flex items-center justify-between p-2 rounded-lg cursor-pointer transition-colors text-sm",
                        activeSessionId === session.id ? "bg-slate-200 dark:bg-slate-800 font-medium" : "hover:bg-slate-100 dark:hover:bg-slate-800/50"
                      )}
                    >
                      <div className="truncate pr-2">{session.title || 'New Conversation'}</div>
                      <button
                        onClick={(e) => deleteSession(session.id, e)}
                        className="opacity-0 group-hover:opacity-100 p-1 text-muted-foreground hover:text-danger rounded transition-opacity"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
            
            {/* Model Selector Info Bottom */}
            <div className="p-4 border-t border-border/50 text-xs font-medium text-muted-foreground flex items-center justify-between">
              <span className="flex items-center gap-2"><Sparkles size={14} className={providerColor} /> {providerLabel}</span>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col min-w-0 relative bg-background">
        
        {/* Header inside chat */}
        <div className="h-14 shrink-0 border-b border-border/50 flex items-center justify-between px-4 bg-background/80 backdrop-blur-md sticky top-0 z-10">
          <div className="flex items-center gap-3">
            {!sidebarOpen && (
              <button onClick={() => setSidebarOpen(true)} className="p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md text-muted-foreground">
                <Menu size={18} />
              </button>
            )}
            <div className="font-semibold flex items-center gap-2">Farm AI Assistant</div>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto w-full scroll-smooth custom-scrollbar p-4">
          <div className="max-w-3xl mx-auto w-full flex flex-col gap-6 pt-4">
            <AnimatePresence>
              {messages.map((msg, i) => {
                if (!msg.content || msg.content.trim().length === 0) return null;
                const isUser = msg.role === 'user';

                return (
                  <motion.div 
                    key={i} 
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className={cn(
                      "flex gap-4 p-4 w-full max-w-[85%] rounded-[24px] shadow-sm",
                      isUser ? "ml-auto flex-row-reverse bg-primary/10 dark:bg-primary/20 text-foreground" : "mr-auto bg-white dark:bg-slate-800 border border-border/50"
                    )}
                  >
                    {/* Avatar */}
                    <div className="flex-shrink-0 mt-1">
                      {isUser ? (
                        <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-800 flex items-center justify-center text-muted-foreground font-semibold text-sm">
                          NA
                        </div>
                      ) : (
                        <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-sm">
                          <Bot size={18} />
                        </div>
                      )}
                    </div>

                    {/* Content */}
                    <div className="flex-1 min-w-0 space-y-2">
                      <div className={cn("font-semibold text-sm", isUser ? "text-right" : "")}>
                        {isUser ? 'You' : 'Farm AI'}
                      </div>
                      
                      <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                      </div>

                      {/* Trace details if assistant */}
                      {!isUser && (
                        <details className="mt-4 group border border-border/50 bg-white dark:bg-slate-900 rounded-xl shadow-sm relative z-10">
                          <summary className="cursor-pointer text-sm font-medium text-muted-foreground p-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 flex items-center gap-2 outline-none rounded-xl">
                            <ChevronRight size={16} className="group-open:rotate-90 transition-transform" />
                            <span className="flex items-center gap-2">
                              <Sparkles size={14} className="text-primary" /> 
                              View AI Thought Process {(msg.trace && msg.trace.length > 0) ? `(${msg.trace.length} steps)` : ''}
                            </span>
                          </summary>
                          <div className="p-3 pt-0 border-t border-border/50 flex flex-col gap-2 bg-slate-50 dark:bg-slate-900/50 rounded-b-xl mt-1">
                            {(!msg.trace || msg.trace.length === 0) ? (
                              <div className="text-xs text-muted-foreground italic">No internal reasoning data exposed by this model.</div>
                            ) : (
                              msg.trace.map((t, idx) => (
                                <div key={idx} className="flex items-center gap-3 text-xs">
                                  {t.status === 'error' ? (
                                    <div className="w-5 h-5 rounded-full bg-danger/10 text-danger flex items-center justify-center"><X size={12} /></div>
                                  ) : (
                                    <div className="w-5 h-5 rounded-full bg-success/10 text-success flex items-center justify-center"><CheckCircle2 size={12} /></div>
                                  )}
                                  <ChatToolInfoPopover toolId={t.tool}>
                                    <span className="text-muted-foreground font-mono text-xs cursor-pointer">{TOOL_DISPLAY_NAMES[t.tool] || t.tool}</span>
                                  </ChatToolInfoPopover>
                                </div>
                              ))
                            )}
                          </div>
                        </details>
                      )}
                    </div>
                  </motion.div>
                );
              })}

              {/* Typing Indicator */}
              {(isTyping || toolStatus) && (
                <motion.div 
                  initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
                  className="flex gap-4 p-4 w-full max-w-[85%] mr-auto rounded-[24px] shadow-sm bg-white dark:bg-slate-800 border border-border/50"
                >
                  <div className="flex-shrink-0 mt-1">
                    <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-sm animate-pulse">
                      <Bot size={18} />
                    </div>
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="font-semibold text-sm mb-2">Farm AI</div>
                    <div className="flex items-center gap-3 text-sm text-muted-foreground font-medium bg-white dark:bg-slate-900 border border-border/50 w-fit px-4 py-2 rounded-full shadow-sm">
                      <div className="w-4 h-4 rounded-full border-2 border-primary border-t-transparent animate-spin" />
                      {toolStatus || 'Thinking...'}
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            {/* Tool builder prompts */}
            {actionRequired && (
              <div className="mx-4 mt-6 p-4 rounded-xl border border-warning/50 bg-warning/5">
                <h3 className="font-bold text-warning flex items-center gap-2 mb-2"><AlertTriangle size={18} /> Action Required</h3>
                <p className="text-sm text-foreground mb-4">AI needs a new capability to: <strong>{actionRequired.task}</strong></p>
                <div className="flex gap-3">
                  <button onClick={handleBuildTool} disabled={isBuildingTool} className="px-4 py-2 bg-warning text-white rounded-lg text-sm font-medium hover:bg-amber-600 transition-colors shadow-sm shadow-warning/20">
                    {isBuildingTool ? 'Generating code...' : 'Auto-build Tool'}
                  </button>
                  <button onClick={() => setActionRequired(null)} className="px-4 py-2 bg-slate-200 dark:bg-slate-800 text-foreground rounded-lg text-sm font-medium hover:bg-slate-300 dark:hover:bg-slate-700 transition-colors">Skip</button>
                </div>
              </div>
            )}
            
            {/* Quick Actions (moved to inside message list) */}
            {messages.length <= 1 && !actionRequired && !toolApproval && (
              <div className="flex flex-wrap gap-2 mt-2 justify-start">
                {quickActions.map((action, i) => (
                  <button
                    key={i}
                    className="px-4 py-2 bg-white dark:bg-slate-800 border border-border/80 rounded-full text-xs font-medium text-muted-foreground hover:text-foreground hover:border-primary/50 hover:bg-primary/5 transition-all shadow-sm"
                    onClick={() => setInput(action.full)}
                  >
                    {action.text}
                  </button>
                ))}
              </div>
            )}
            
            <div ref={messagesEndRef} className="h-4 shrink-0" />
          </div>
        </div>

        {/* Input Area (Fixed at bottom natively via flex) */}
        <div className="shrink-0 w-full bg-background border-t border-border/50 p-4 pb-6 sm:pb-4">
          <div className="max-w-3xl mx-auto w-full relative">

            {/* Main Input Box */}
            <div className="bg-white dark:bg-slate-900 border border-border/80 rounded-[24px] shadow-lg shadow-black/5 p-2 flex items-end gap-2 focus-within:border-primary/50 focus-within:ring-4 focus-within:ring-primary/10 transition-all">
              <div className="flex gap-1 pb-1 pl-2">
                <button className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors"><Paperclip size={18} /></button>
                <button className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors"><ImageIcon size={18} /></button>
              </div>
              
              <textarea
                className="flex-1 max-h-48 min-h-[44px] bg-transparent border-0 resize-none py-3 px-2 text-[15px] focus:outline-none focus:ring-0 custom-scrollbar leading-relaxed"
                placeholder="Ask about farm data, device status, or request analysis..."
                value={input}
                onChange={e => setInput(e.target.value)}
                onKeyDown={e => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (!isStreaming) handleSend();
                  }
                }}
                disabled={isStreaming}
                rows={1}
                style={{ overflowY: input.split('\n').length > 1 ? 'auto' : 'hidden' }}
              />

              <div className="pb-1 pr-1 flex items-center gap-1">
                {isStreaming ? (
                  <button onClick={handleStop} className="p-2.5 bg-danger text-white rounded-full hover:bg-red-600 transition-colors shadow-sm">
                    <Square size={16} fill="currentColor" />
                  </button>
                ) : (
                  <button onClick={handleSend} disabled={!input.trim()} className={cn("p-2.5 rounded-full transition-all", input.trim() ? "bg-primary text-white shadow-md hover:scale-105" : "bg-slate-100 dark:bg-slate-800 text-muted-foreground")}>
                    <Send size={16} className={input.trim() ? "ml-0.5" : ""} />
                  </button>
                )}
              </div>
            </div>
            
            <div className="text-center mt-3 text-[11px] text-muted-foreground">
              Farm AI can make mistakes. Verify critical actions before execution.
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
