import React, { useState, useRef, useEffect, useCallback } from 'react';
import { Send, Bot, User, Sparkles, Leaf, Plus, Trash2, Square, MessageSquare, Clock, ChevronLeft, ChevronRight, X, Menu } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { motion, AnimatePresence } from 'framer-motion';

const WELCOME_MESSAGE = {
  role: 'assistant',
  content: 'Xin chào! Tôi là trợ lý AI của Trang trại Thông minh. Tôi có thể hỗ trợ bạn các công việc sau:\n\n* 🌱 **Giám sát môi trường:** Phân tích dữ liệu cảm biến nhiệt độ, độ ẩm, ánh sáng.\n* 🐛 **Phát hiện sâu bệnh:** Phân tích hình ảnh để chuẩn đoán bệnh trên cây xà lách.\n* ⚙️ **Quản lý thiết bị:** Nhận diện và điều khiển máy bơm, quạt gió tự động.\n* 📊 **Đưa ra khuyến nghị:** Gợi ý lịch tưới tiêu và cách xử lý khi có cảnh báo bất thường.\n\nHôm nay tôi có thể giúp gì cho bạn?',
  agent: 'farm_agent'
};

// ---------------------------------------------------------------------------
// Content Cleaning Utilities
// ---------------------------------------------------------------------------

/**
 * Remove all internal/tool/debug noise from AI content so the user
 * only sees the natural-language answer.
 */
function cleanAssistantContent(raw) {
  if (!raw) return '';

  let text = raw;

  // 1. Remove ```tool_call ... ``` blocks (the JSON tool invocation the LLM emits)
  text = text.replace(/```(?:tool_call|json)\s*[\s\S]*?```/g, '');

  // 2. Remove raw JSON objects that look like tool calls  {"tool": "...", "arguments": ...}
  text = text.replace(/\{[^{}]*"tool"\s*:\s*"[^"]*"[^{}]*\}/g, '');

  // 3. Remove standalone "arguments": {} or similar fragments
  text = text.replace(/"arguments"\s*:\s*\{[^}]*\}/g, '');

  // 4. Remove timing metadata lines like  *(⏱️ TTFT: 12.6s | Vòng 1/3)*  or  *(⏱️ Tổng: 4.2s)*
  text = text.replace(/\*?\(⏱️[^)]*\)\*?/g, '');

  // 5. Remove status lines emitted by the agent loop
  text = text.replace(/⚙️\s*\*\*Đang gọi:.*?\*\*/g, '');
  text = text.replace(/✅\s*\*\*Đã có kết quả.*?\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Công cụ.*?thử lại\.\.\.\*\*/g, '');
  text = text.replace(/⚠️\s*\*\*Phát hiện lặp.*?suy luận\.\*\*/g, '');
  text = text.replace(/⏹\s*\*\*Đã dừng suy luận.*?\*\*/g, '');
  text = text.replace(/\[Agent requested tool creation for:.*?\]/g, '');

  // 6. Remove [ACTION_REQUIRED] lines (handled separately by the overlay)
  text = text.replace(/\[ACTION_REQUIRED\]:[^\n]*/g, '');

  // 7. Remove [AGENT_TRACE] blocks (rendered separately by the UI)
  text = text.replace(/\[AGENT_TRACE\][\s\S]*?\[\/AGENT_TRACE\]/g, '');

  // 8. Collapse excessive blank lines (3+ newlines → 2)
  text = text.replace(/\n{3,}/g, '\n\n');

  // 9. Trim leading/trailing whitespace
  text = text.trim();

  return text;
}

/**
 * Extract [AGENT_TRACE] JSON from content (if present).
 * Returns { content: cleanedText, trace: parsedArray | null }
 */
function extractTraceFromContent(raw) {
  if (!raw) return { content: '', trace: null };

  const traceMatch = raw.match(/\[AGENT_TRACE\]([\s\S]*?)\[\/AGENT_TRACE\]/);
  let trace = null;
  if (traceMatch) {
    try {
      trace = JSON.parse(traceMatch[1]);
    } catch { /* ignore parse errors */ }
  }

  return { content: cleanAssistantContent(raw), trace };
}

/** Friendly Vietnamese names for known tools */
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

/**
 * Detect if a streaming chunk is a complete "status" message from the backend
 * (these arrive as full SSE events, not character-by-character).
 * Returns null for normal content, or { statusText } for tool status.
 */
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

/**
 * Strip unclosed tool-call blocks that are still being streamed.
 * This catches partial ``` fences and partial JSON tool objects
 * that cleanAssistantContent can't match because they're incomplete.
 */
function stripUnclosedToolBlocks(text) {
  if (!text) return '';

  // 1. Unclosed ``` code fence — hide everything from the last unmatched ```
  const fences = text.match(/```/g);
  if (fences && fences.length % 2 !== 0) {
    const lastFenceIdx = text.lastIndexOf('```');
    text = text.substring(0, lastFenceIdx);
  }

  // 2. Trailing partial JSON that looks like a tool call
  //    e.g. the LLM is streaming {"tool": "weather... and it's not closed yet
  const lastOpen = text.lastIndexOf('{');
  const lastClose = text.lastIndexOf('}');
  if (lastOpen > lastClose) {
    const fragment = text.substring(lastOpen);
    // Only strip if it looks like a tool call (contains "tool" or is very short/empty)
    if (/"tool"/.test(fragment) || /^\{\s*$/.test(fragment) || /"arguments"/.test(fragment)) {
      text = text.substring(0, lastOpen);
    }
  }

  // 3. Partial [AGENT_TRACE] block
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
  // --- Session state ---
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [loadingSessions, setLoadingSessions] = useState(true);

  // --- Chat state ---
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [toolStatus, setToolStatus] = useState(''); // e.g. "Đang lấy dữ liệu thời tiết..."
  const messagesEndRef = useRef(null);
  const readerRef = useRef(null);
  const scrollTickRef = useRef(0); // bumped on every stream append to trigger scroll

  // --- LLM state ---
  const [llmStatus, setLlmStatus] = useState({ provider: 'ollama', model: 'qwen2.5', available_providers: [] });

  // --- Tool Builder state ---
  const [actionRequired, setActionRequired] = useState(null);
  const [toolApproval, setToolApproval] = useState(null);
  const [isBuildingTool, setIsBuildingTool] = useState(false);

  const token = localStorage.getItem('accessToken');
  const authHeaders = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  // --- Scroll to bottom ---
  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  // Scroll when messages array changes (new message added)
  useEffect(() => {
    scrollToBottom();
  }, [messages.length, scrollToBottom]);

  // Scroll during streaming (scrollTickRef is bumped on each chunk)
  const [scrollTick, setScrollTick] = useState(0);
  useEffect(() => {
    scrollToBottom();
  }, [scrollTick, scrollToBottom]);

  // --- Fetch LLM status ---
  const fetchLLMStatus = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/llm/status', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setLlmStatus(data);
      }
    } catch (e) {
      console.error('Failed to fetch LLM status:', e);
    }
  }, []);

  // Listen for LLM switches from Settings modal
  useEffect(() => {
    fetchLLMStatus();

    const handleLlmSwitch = (e) => {
      setLlmStatus(prev => ({ ...prev, provider: e.detail.provider, model: e.detail.model }));
    };
    window.addEventListener('llm_switched', handleLlmSwitch);
    return () => window.removeEventListener('llm_switched', handleLlmSwitch);
  }, [fetchLLMStatus]);

  // --- Fetch sessions ---
  const fetchSessions = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setSessions(data.data || []);
      }
    } catch (e) {
      console.error('Failed to fetch sessions:', e);
    } finally {
      setLoadingSessions(false);
    }
  }, []);

  // --- Load session messages ---
  const loadSession = useCallback(async (sessionId) => {
    setActiveSessionId(sessionId);
    try {
      const res = await fetch(`/api/v1/chat/sessions/${sessionId}`, { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        const session = data.data;
        if (session.messages && session.messages.length > 0) {
          // Filter: only show user + assistant messages, clean assistant content
          const cleaned = session.messages
            .filter(m => m.role === 'user' || m.role === 'assistant')
            .map(m => {
              if (m.role === 'assistant') {
                const { content, trace } = extractTraceFromContent(m.content);
                return { role: m.role, content, agent: 'farm_agent', trace };
              }
              return { role: m.role, content: m.content || '' };
            })
            .filter(m => m.content.length > 0); // drop empty-after-clean messages

          setMessages(cleaned.length > 0 ? cleaned : [WELCOME_MESSAGE]);
        } else {
          setMessages([WELCOME_MESSAGE]);
        }
      }
    } catch (e) {
      console.error('Failed to load session:', e);
    }
  }, []);

  // --- Create new session ---
  const createNewSession = useCallback(async () => {
    try {
      const res = await fetch('/api/v1/chat/sessions', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ title: 'Cuộc trò chuyện mới' }),
      });
      if (res.ok) {
        const data = await res.json();
        const newSession = data.data;
        setActiveSessionId(newSession.id);
        setMessages([WELCOME_MESSAGE]);
        await fetchSessions();
      }
    } catch (e) {
      console.error('Failed to create session:', e);
    }
  }, [fetchSessions]);

  // --- Delete session ---
  const deleteSession = useCallback(async (sessionId, e) => {
    e.stopPropagation();
    if (!confirm('Xóa cuộc trò chuyện này?')) return;
    try {
      await fetch(`/api/v1/chat/sessions/${sessionId}`, {
        method: 'DELETE',
        headers: authHeaders,
      });
      if (activeSessionId === sessionId) {
        setActiveSessionId(null);
        setMessages([WELCOME_MESSAGE]);
      }
      await fetchSessions();
    } catch (e) {
      console.error('Failed to delete session:', e);
    }
  }, [activeSessionId, fetchSessions]);

  // --- Init ---
  useEffect(() => {
    fetchSessions();
  }, [fetchSessions]);

  // --- Stop generation ---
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

  // --- Send message ---
  const handleSend = async () => {
    if (!input.trim() || isStreaming) return;

    const userMsg = { role: 'user', content: input };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setIsTyping(true);
    setIsStreaming(true);
    setToolStatus('');

    // Auto-create session if none active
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
      if (!token) {
        window.location.href = '/login';
        return;
      }

      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({
          message: userMsg.content,
          session_id: sessionId,
        }),
      });

      if (response.status === 401) {
        localStorage.removeItem('accessToken');
        window.location.href = '/login';
        return;
      }

      if (!response.ok) {
        const errorText = await response.text();
        console.error("HTTP Error:", response.status, errorText);
        throw new Error('Network response was not ok: ' + errorText);
      }

      const reader = response.body.getReader();
      readerRef.current = reader;
      const decoder = new TextDecoder('utf-8');

      // Accumulate ALL raw chunks. On every chunk, we clean the full
      // accumulated text and REPLACE (not append) the displayed message.
      // This ensures partially-streamed tool-call JSON is never visible.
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
              if (data.error) {
                console.error("Stream error:", data.error);
                continue;
              }
              if (data.content) {
                // Check for action required signal
                if (data.content.includes('[ACTION_REQUIRED]:')) {
                  const taskDesc = data.content.split('[ACTION_REQUIRED]:')[1].trim();
                  setActionRequired({ task: taskDesc });
                }

                // Detect complete status messages (these arrive as full SSE events)
                const status = detectStatusMessage(data.content);
                if (status) {
                  setToolStatus(status.statusText);
                  setIsTyping(true);
                }

                // Always accumulate the raw content
                rawAccumulator += data.content;

                // Clean the FULL accumulated text
                let displayContent = cleanAssistantContent(rawAccumulator);
                // Also strip unclosed tool blocks (still being streamed)
                displayContent = stripUnclosedToolBlocks(displayContent);
                displayContent = displayContent.trim();

                // If nothing visible after cleaning → keep typing indicator
                if (!displayContent) {
                  continue;
                }

                // We have visible content → show it
                setIsTyping(false);
                setToolStatus('');

                if (!assistantAdded) {
                  assistantAdded = true;
                  setMessages(prev => [...prev, { role: 'assistant', content: displayContent, agent: 'farm_agent' }]);
                } else {
                  // REPLACE the content (not append) with the full cleaned text
                  setMessages(prev => {
                    const newMessages = [...prev];
                    const lastIdx = newMessages.length - 1;
                    newMessages[lastIdx] = { ...newMessages[lastIdx], content: displayContent };
                    return newMessages;
                  });
                }
                // Trigger scroll
                setScrollTick(t => t + 1);
              }
            } catch (e) {
              console.error("Error parsing JSON chunk:", e, dataStr);
            }
          }
        }
      }

      readerRef.current = null;

      // If we never got any visible content, add an empty-state message
      if (!assistantAdded) {
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: '✅ Đã xử lý xong.',
          agent: 'farm_agent',
        }]);
      }

      // Final clean of the last assistant message (catch any remaining noise + extract trace)
      setMessages(prev => {
        const newMessages = [...prev];
        const lastIdx = newMessages.length - 1;
        if (newMessages[lastIdx]?.role === 'assistant') {
          const { content, trace } = extractTraceFromContent(rawAccumulator);
          newMessages[lastIdx] = {
            ...newMessages[lastIdx],
            content: content || newMessages[lastIdx].content, // Fallback if clean gives empty
            trace: trace || newMessages[lastIdx].trace
          };
        }
        return newMessages;
      });

      // Refresh sessions list
      fetchSessions();

    } catch (error) {
      console.error('Error fetching AI response:', error);
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: '❌ Xin lỗi, tôi không thể kết nối tới máy chủ AI lúc này. Vui lòng kiểm tra lại!',
        agent: 'system'
      }]);
    } finally {
      setIsStreaming(false);
      setIsTyping(false);
      setToolStatus('');
    }
  };

  // --- Tool Builder Handlers ---
  const handleBuildTool = async () => {
    if (!actionRequired) return;
    setIsBuildingTool(true);
    setActionRequired(null);
    try {
      const res = await fetch('/api/v1/chat/tools/generate', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({ task: actionRequired.task }),
      });
      if (res.ok) {
        const data = await res.json();
        setToolApproval(data);
      } else {
        alert('Có lỗi khi tạo tool!');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsBuildingTool(false);
    }
  };

  const handleApproveTool = async () => {
    if (!toolApproval) return;
    setIsBuildingTool(true);
    try {
      const res = await fetch('/api/v1/chat/tools/approve', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify(toolApproval),
      });
      if (res.ok) {
        alert('Đã đăng ký công cụ thành công! Vui lòng hỏi lại câu hỏi.');
        setToolApproval(null);
      } else {
        alert('Lỗi đăng ký tool');
      }
    } catch (e) {
      console.error(e);
    } finally {
      setIsBuildingTool(false);
    }
  };

  const quickActions = [
    'Cây xà lách của tôi thế nào?',
    'Tóm tắt dữ liệu cảm biến',
    'Khi nào cần tưới nước?',
    'Thời tiết hôm nay thế nào?',
  ];

  const providerColor = llmStatus.provider === 'azure' ? 'var(--color-primary)' : 'var(--color-accent-amber)';
  const providerLabel = llmStatus.provider === 'azure'
    ? `☁️ ${llmStatus.model}`
    : `🖥️ ${llmStatus.model}`;

  return (
    <>
      <div style={{ display: 'flex', height: '100%', gap: 0, position: 'relative' }}>
        {/* --- Session Sidebar --- */}
        <div style={{
          width: sidebarOpen ? 280 : 0,
          minWidth: sidebarOpen ? 280 : 0,
          opacity: sidebarOpen ? 1 : 0,
          overflow: 'hidden',
          transition: 'all 0.3s ease',
          borderRight: sidebarOpen ? '1px solid var(--border-color)' : 'none',
          display: 'flex',
          flexDirection: 'column',
          background: 'var(--bg-secondary)',
        }}>
          {/* Sidebar Header */}
          <div style={{
            padding: '16px',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}>
            <span style={{ fontWeight: 700, fontSize: 14 }}>💬 Lịch sử chat</span>
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                className="btn btn-primary"
                style={{ padding: '6px 12px', fontSize: 12, display: 'flex', alignItems: 'center', gap: 4 }}
                onClick={createNewSession}
                id="new-session-btn"
                title="Tạo phiên mới"
              >
                <Plus size={14} /> Mới
              </button>
              <button
                className="btn btn-secondary"
                style={{ padding: '6px 8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
                onClick={() => setSidebarOpen(false)}
                title="Đóng lịch sử"
              >
                <X size={14} />
              </button>
            </div>
          </div>

          {/* Session List */}
          <div style={{ flex: 1, overflowY: 'auto', padding: '8px' }}>
            {loadingSessions ? (
              <div style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Đang tải...
              </div>
            ) : sessions.length === 0 ? (
              <div style={{ padding: 16, textAlign: 'center', color: 'var(--text-muted)', fontSize: 13 }}>
                Chưa có cuộc trò chuyện nào
              </div>
            ) : (
              sessions.map(session => (
                <div
                  key={session.id}
                  onClick={() => loadSession(session.id)}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 'var(--radius-md)',
                    cursor: 'pointer',
                    marginBottom: 4,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    background: activeSessionId === session.id
                      ? 'var(--bg-input)'
                      : 'transparent',
                    border: activeSessionId === session.id
                      ? '1px solid var(--color-primary)'
                      : '1px solid transparent',
                    transition: 'all 0.15s ease',
                  }}
                  className="session-item"
                >
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{
                      fontSize: 13,
                      fontWeight: activeSessionId === session.id ? 600 : 400,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}>
                      <MessageSquare size={12} style={{ marginRight: 6, opacity: 0.6 }} />
                      {session.title || 'Cuộc trò chuyện'}
                    </div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 2, display: 'flex', alignItems: 'center', gap: 4 }}>
                      <Clock size={10} />
                      {session.created_at ? new Date(session.created_at).toLocaleDateString('vi-VN') : ''}
                      {session.message_count != null && ` · ${session.message_count} tin`}
                    </div>
                  </div>
                  <button
                    onClick={(e) => deleteSession(session.id, e)}
                    style={{
                      background: 'none',
                      border: 'none',
                      cursor: 'pointer',
                      color: 'var(--text-muted)',
                      padding: 4,
                      borderRadius: 4,
                      opacity: 0.5,
                      transition: 'opacity 0.15s',
                    }}
                    title="Xóa"
                    onMouseEnter={e => e.target.style.opacity = 1}
                    onMouseLeave={e => e.target.style.opacity = 0.5}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>



        {/* --- Main Chat Area --- */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0, position: 'relative' }}>
          {/* Chat Header with Model Badge */}
          <div style={{
            padding: '12px 20px',
            borderBottom: '1px solid var(--border-color)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: 'var(--bg-card)',
            flexShrink: 0,
          }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <button
                className="btn-icon"
                style={{ width: 32, height: 32, background: 'var(--bg-input)', color: 'var(--text-secondary)' }}
                onClick={() => setSidebarOpen(!sidebarOpen)}
                title={sidebarOpen ? "Ẩn lịch sử" : "Hiện lịch sử"}
              >
                <Menu size={16} />
              </button>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span style={{ fontSize: 18 }}>🤖</span>
                <span style={{ fontWeight: 600, fontSize: 15 }}>Trợ lý AI Nông trại</span>
              </div>
            </div>
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '4px 10px',
              borderRadius: 'var(--radius-md)',
              background: `${providerColor}18`,
              border: `1px solid ${providerColor}40`,
              fontSize: 12,
              fontWeight: 600,
              color: providerColor,
            }} title={`Provider: ${llmStatus.provider}`}>
              <span style={{
                width: 7, height: 7,
                borderRadius: '50%',
                background: providerColor,
                display: 'inline-block',
                animation: isStreaming ? 'pulse 1.4s infinite' : 'none',
              }} />
              {providerLabel}
            </div>
          </div>

          {/* Messages */}
          <div className="chat-messages" style={{ flex: 1, overflowY: 'auto', padding: '20px' }}>
            <AnimatePresence>
            {messages.map((msg, i) => {
              // Skip messages with empty content
              if (!msg.content || msg.content.trim().length === 0) return null;

              return (
                <motion.div 
                  key={i} 
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.3 }}
                  className={`chat-message ${msg.role}`}
                >
                  {msg.role === 'assistant' && (
                    <div style={{
                      display: 'flex', alignItems: 'center', gap: 6,
                      marginBottom: 6, fontSize: 11,
                      color: 'var(--color-primary-light)', fontWeight: 600,
                    }}>
                      <Sparkles size={12} /> {msg.agent || 'farm_agent'}
                    </div>
                  )}
                  <div className="chat-markdown">
                    <ReactMarkdown>{msg.content}</ReactMarkdown>
                  </div>
                  
                  {/* Agent Activity Timeline */}
                  {msg.trace && msg.trace.length > 0 && (
                    <details style={{
                      marginTop: 12,
                      padding: '8px 12px',
                      background: 'var(--bg-input)',
                      borderRadius: 'var(--radius-md)',
                      fontSize: 13,
                      border: '1px solid var(--border-color)',
                      userSelect: 'none',
                    }}>
                      <summary style={{ cursor: 'pointer', color: 'var(--text-secondary)', fontWeight: 600, outline: 'none', display: 'flex', alignItems: 'center', gap: 6 }}>
                        <span style={{ fontSize: 14 }}>⚡</span> Quá trình phân tích ({msg.trace.length} bước)
                      </summary>
                      <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 8, paddingLeft: 8 }}>
                        {msg.trace.map((t, idx) => (
                          <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                            {t.status === 'error' ? (
                              <span style={{ color: 'var(--color-danger)' }}>❌</span>
                            ) : (
                              <span style={{ color: 'var(--color-primary)' }}>✓</span>
                            )}
                            <span style={{ color: 'var(--text-secondary)' }}>
                              {TOOL_DISPLAY_NAMES[t.tool] || t.tool}
                            </span>
                          </div>
                        ))}
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 4 }}>
                          <span style={{ color: 'var(--color-primary)' }}>✓</span>
                          <span style={{ color: 'var(--text-secondary)' }}>Hoàn thành tổng hợp</span>
                        </div>
                      </div>
                    </details>
                  )}
                </motion.div>
              );
            })}

            {/* Typing / Tool Status indicator */}
            {(isTyping || toolStatus) && (
              <motion.div 
                initial={{ opacity: 0, scale: 0.95 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                className="chat-message assistant" 
                style={{ 
                  display: 'flex', alignItems: 'center', gap: 12, 
                  background: 'linear-gradient(90deg, rgba(16,185,129,0.1), rgba(0,184,255,0.1))', 
                  border: '1px solid var(--color-primary-glow)',
                  boxShadow: '0 0 15px rgba(16,185,129,0.15)'
                }}
              >
                <div style={{
                  width: 16, height: 16, borderRadius: '50%',
                  background: 'conic-gradient(from 0deg, var(--color-primary), var(--color-accent-cyan), var(--color-primary))',
                  animation: 'spin-slow 2s linear infinite'
                }} />
                <span style={{ fontSize: 13, color: 'var(--text-primary)', fontWeight: 600 }}>
                  {toolStatus || '🧠 AI đang suy luận...'}
                </span>
              </motion.div>
            )}
            </AnimatePresence>

            <div ref={messagesEndRef} />
          </div>

          {/* Tool Builder Overlays */}
          {actionRequired && (
            <div style={{
              margin: '0 20px 12px', padding: '16px', background: 'var(--color-primary-faded, rgba(34,197,94,0.1))',
              border: '1px solid var(--color-primary)', borderRadius: 'var(--radius-lg)',
              flexShrink: 0,
            }}>
              <h3 style={{ margin: '0 0 8px 0', fontSize: 16 }}>⚠️ Yêu cầu kỹ năng mới</h3>
              <p style={{ fontSize: 14, margin: '0 0 16px 0', color: 'var(--text-color)' }}>
                AI cần công cụ để: <strong>{actionRequired.task}</strong>
              </p>
              <div style={{ display: 'flex', gap: 12 }}>
                <button className="btn btn-primary" onClick={handleBuildTool} disabled={isBuildingTool}>
                  {isBuildingTool ? 'Đang viết code...' : '🛠️ Tự động tìm hiểu và viết công cụ'}
                </button>
                <button className="btn btn-secondary" onClick={() => setActionRequired(null)}>
                  💬 Bỏ qua
                </button>
              </div>
            </div>
          )}

          {toolApproval && (
            <div style={{
              margin: '0 20px 12px', padding: '16px', background: 'var(--bg-secondary)',
              border: '1px solid var(--border-color)', borderRadius: 'var(--radius-lg)',
              flexShrink: 0,
            }}>
              <h3 style={{ margin: '0 0 8px 0', fontSize: 16 }}>Đã tạo công cụ: {toolApproval.tool_name}</h3>
              <pre style={{
                background: '#1e1e1e', color: '#d4d4d4', padding: '12px',
                borderRadius: '6px', overflowX: 'auto', fontSize: 13, maxHeight: '300px'
              }}>
                <code>{toolApproval.code}</code>
              </pre>
              <div style={{ display: 'flex', gap: 12, marginTop: 16 }}>
                <button className="btn btn-primary" onClick={handleApproveTool} disabled={isBuildingTool}>
                  {isBuildingTool ? 'Đang lưu...' : '✅ Phê duyệt & Đăng ký'}
                </button>
                <button className="btn btn-secondary" onClick={() => setToolApproval(null)}>
                  ❌ Hủy
                </button>
              </div>
            </div>
          )}

          {/* Quick Actions */}
          {messages.length <= 1 && !actionRequired && !toolApproval && (
            <div style={{ padding: '0 20px 12px', display: 'flex', gap: 8, flexWrap: 'wrap', flexShrink: 0 }}>
              {quickActions.map((action, i) => (
                <button
                  key={i}
                  className="btn btn-secondary"
                  style={{ fontSize: 13, padding: '8px 14px' }}
                  onClick={() => { setInput(action); }}
                  id={`quick-action-${i}`}
                >
                  {action}
                </button>
              ))}
            </div>
          )}

          {/* Input Bar */}
          <div className="chat-input-container" style={{
            display: 'flex', alignItems: 'center', gap: 8,
            padding: '12px 16px', borderTop: '1px solid var(--border-color)',
            background: 'var(--bg-card)', flexShrink: 0,
          }}>
            <input
              className="chat-input"
              placeholder="Hỏi về trang trại xà lách, cảm biến, hoặc yêu cầu phân tích..."
              value={input}
              onChange={e => setInput(e.target.value)}
              onKeyDown={e => e.key === 'Enter' && !isStreaming && handleSend()}
              disabled={isStreaming}
              id="chat-input"
              style={{ flex: 1 }}
            />
            {isStreaming ? (
              <button
                className="btn-icon"
                onClick={handleStop}
                id="chat-stop"
                title="Dừng suy luận"
                style={{
                  background: 'var(--color-accent-rose, #f43f5e)',
                  color: '#fff',
                  border: 'none',
                  borderRadius: 'var(--radius-md)',
                  width: 40,
                  height: 40,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                  animation: 'pulse 2s infinite',
                }}
              >
                <Square size={18} />
              </button>
            ) : (
              <button className="btn-icon" onClick={handleSend} disabled={!input.trim()} id="chat-send">
                <Send size={18} />
              </button>
            )}
          </div>
        </div>
      </div>

      <style>{`
        @keyframes pulse {
          0%, 80%, 100% { transform: scale(0.6); opacity: 0.4; }
          40% { transform: scale(1); opacity: 1; }
        }
        .session-item:hover {
          background: var(--bg-hover, rgba(255,255,255,0.05)) !important;
        }
      `}</style>
    </>
  );
}
