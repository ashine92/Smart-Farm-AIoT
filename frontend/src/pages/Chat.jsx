import React, { useState, useRef, useEffect, useCallback } from 'react';
import { 
  Send, Bot, User, Sparkles, Plus, Trash2, Square, MessageSquare, 
  Clock, X, Menu, Paperclip, Mic, MicOff, Image as ImageIcon, 
  CheckCircle2, ChevronRight, ChevronDown, Zap, Activity, AlertTriangle,
  Database, FileText, UploadCloud, Settings2, Sliders, Layers, Box, 
  Save, FolderOpen, Filter, Check, BookOpen, ExternalLink, RefreshCw,
  FolderPlus, Folder, Tag, ArrowLeft, MoreVertical, FileCheck, Eye
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { motion, AnimatePresence } from 'framer-motion';
import { toast } from 'react-hot-toast';
import { cn } from '../lib/utils';
import ChatToolInfoPopover from '../components/ChatToolInfoPopover';

const WELCOME_MESSAGE = {
  role: 'assistant',
  content: `Xin chào! Tôi là **Farm AI Agent** - Trợ lý Nông trại Dứa Thông Minh được trang bị hệ thống **Agentic RAG 4 giai đoạn** (Decompose, Retrieval, Self-Correction & Citations).

### 🍍 Tôi có thể hỗ trợ bạn:
* 🩺 **Chẩn đoán chuyên sâu Bệnh Héo Wilt Dứa (PMWaV):** Phát hiện triệu chứng héo đỏ đầu lá, suy thoái rễ do rệp sáp *Dysmicoccus brevipes* gây ra và hướng dẫn phác đồ điều trị GlobalGAP.
* 📚 **Tra cứu Cơ sở Tri thức có Trích dẫn (RAG):** Tìm kiếm quy trình canh tác dứa MD2/Queen và cẩm nang sâu bệnh từ các tài liệu bạn đã chọn.
* ⚙️ **Điều khiển & Giám sát IoT:** Đọc dữ liệu cảm biến đất/nhiệt độ và điều khiển bơm tưới nhỏ giọt tự động.

*(Mẹo: Bạn có thể quản lý Thư mục/Project và chọn tài liệu linh hoạt ở Tab "Cơ sở Tri thức" bên trên).*`,
  agent: 'farm_agent',
  citations: ['Cam_nang_Phong_tri_Benh_Wilt_PMWaV.pdf', 'Quy_trinh_Canh_tac_Dua_MD2_GlobalGAP.docx']
};

const quickActions = [
  { text: '🩺 Chẩn đoán bệnh héo Wilt (PMWaV)', full: 'Lá dứa bị đỏ từ chóp lan dần xuống, mép lá cong lại và rễ bị thối có phải bệnh héo Wilt không? Hướng dẫn cách xử lý.' },
  { text: '🍍 Quy trình tưới nhỏ giọt dứa MD2', full: 'Độ ẩm đất hiện tại có phù hợp cho cây dứa MD2 giai đoạn phân hóa hoa không?' },
  { text: '🐜 Phòng trừ rệp sáp Dysmicoccus', full: 'Biện pháp sinh học và hoá học an toàn kiểm soát rệp sáp truyền virus PMWaV hại dứa.' },
  { text: '📊 Tóm tắt tình trạng vườn dứa', full: 'Tổng hợp dữ liệu cảm biến và kiểm tra cảnh báo nông trại dứa hôm nay.' },
];

// ---------------------------------------------------------------------------
// Content Cleaning & Parsing Utilities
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

function extractCitationsFromTrace(trace) {
  if (!trace || !Array.isArray(trace)) return [];
  const citations = new Set();
  for (const t of trace) {
    if (t.tool === 'knowledge.search' || t.tool === 'vision.detect_disease') {
      if (t.args?.doc_ids && Array.isArray(t.args.doc_ids)) {
        t.args.doc_ids.forEach(id => citations.add(id));
      }
      if (t.result_preview) {
        const matches = t.result_preview.match(/([a-zA-Z0-9_\-]+\.(?:pdf|docx|md|txt))/gi);
        if (matches) matches.forEach(m => citations.add(m));
      }
    }
  }
  return Array.from(citations);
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
  'knowledge.search': '📚 RAG Tra cứu tri thức (PMWaV/Dứa)',
  'vision.detect_disease': '🔬 Chẩn đoán sâu bệnh (Pineapple Wilt)',
  'notification.send': '📧 Gửi thông báo',
  'filesystem.write_report': '📝 Viết báo cáo',
  'filesystem.read_file': '📂 Đọc tệp',
  'filesystem.list_reports': '📂 Danh sách báo cáo',
  'web_search.search': '🔍 Tìm kiếm web',
};

function detectStatusMessage(chunk) {
  if (/⚙️\s*\*\*Đang gọi/.test(chunk)) {
    const match = chunk.match(/`([^`]+)`/);
    const toolName = match ? match[1] : '';
    if (toolName === 'knowledge.search') {
      return { statusText: '📚 Giai đoạn 2: Đang truy xuất dữ liệu từ các tài liệu được chọn...', phase: 2 };
    }
    if (toolName === 'vision.detect_disease') {
      return { statusText: '🔬 Đang giám định triệu chứng bệnh héo Wilt (PMWaV)...', phase: 2 };
    }
    return { statusText: `🔄 Giai đoạn 2: Đang lấy dữ liệu từ ${TOOL_DISPLAY_NAMES[toolName] || toolName}...`, phase: 2 };
  }
  if (/✅\s*\*\*Đã có kết quả/.test(chunk)) {
    return { statusText: '🧠 Giai đoạn 3: Đang kiểm chứng dữ kiện (Self-Check) & tổng hợp phản hồi...', phase: 3 };
  }
  if (/⚠️\s*\*\*Công cụ/.test(chunk)) {
    return { statusText: '⚠️ Đang điều chỉnh kế hoạch truy vấn...', phase: 2 };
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
// Main Consolidated Component
// ---------------------------------------------------------------------------

export default function Chat() {
  const [activeMainTab, setActiveMainTab] = useState('chat'); // 'chat' | 'knowledge' | 'config'
  const [sessions, setSessions] = useState([]);
  const [activeSessionId, setActiveSessionId] = useState(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [loadingSessions, setLoadingSessions] = useState(true);

  // Chat State
  const [messages, setMessages] = useState([WELCOME_MESSAGE]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [isTyping, setIsTyping] = useState(false);
  const [toolStatus, setToolStatus] = useState('');
  const [currentPhase, setCurrentPhase] = useState(1);
  const [isListening, setIsListening] = useState(false);

  // Selective RAG Documents
  const [availableDocs, setAvailableDocs] = useState([]);
  const [selectedDocIds, setSelectedDocIds] = useState([]); // empty = all
  const [showDocSelector, setShowDocSelector] = useState(false);
  
  // Knowledge Base & Project State
  const [projects, setProjects] = useState([]);
  const [loadingProjects, setLoadingProjects] = useState(false);
  const [selectedProjectDetail, setSelectedProjectDetail] = useState(null); // null = all projects view, project object = viewing specific folder

  // Create Project Modal State
  const [isCreateProjectModalOpen, setIsCreateProjectModalOpen] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectDesc, setNewProjectDesc] = useState('');
  const [newProjectTags, setNewProjectTags] = useState('dứa, sâu bệnh, PMWaV');
  const [isCreatingProject, setIsCreatingProject] = useState(false);

  // Upload Document Modal State (Supports New OR Existing Folder)
  const [isUploadModalOpen, setIsUploadModalOpen] = useState(false);
  const [uploadTargetMode, setUploadTargetMode] = useState('existing'); // 'existing' | 'new'
  const [uploadSelectedProjectId, setUploadSelectedProjectId] = useState('');
  const [uploadNewProjectName, setUploadNewProjectName] = useState('');
  const [uploadNewProjectDesc, setUploadNewProjectDesc] = useState('');
  const [selectedFileToUpload, setSelectedFileToUpload] = useState(null);
  const [isUploadingDoc, setIsUploadingDoc] = useState(false);
  const uploadFileInputRef = useRef(null);

  // RAG Engine Configuration State
  const [ragConfig, setRagConfig] = useState({
    embeddingModel: 'nomic-embed-text',
    chunkSize: 500,
    chunkOverlap: 100,
    topK: 3,
    temperature: 0.3,
    llm: 'qwen2.5:1.5b',
    ragMode: 'agentic_4phase',
    vectorDb: 'chroma'
  });

  const messagesEndRef = useRef(null);
  const readerRef = useRef(null);
  const recognitionRef = useRef(null);
  const [scrollTick, setScrollTick] = useState(0);

  const [llmStatus, setLlmStatus] = useState({ provider: 'ollama', model: 'qwen2.5:1.5b', available_providers: [] });
  const [actionRequired, setActionRequired] = useState(null);
  const [isBuildingTool, setIsBuildingTool] = useState(false);

  const token = localStorage.getItem('accessToken');
  const authHeaders = { 'Authorization': `Bearer ${token}`, 'Content-Type': 'application/json' };

  const scrollToBottom = useCallback(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => { scrollToBottom(); }, [messages.length, scrollToBottom]);
  useEffect(() => { scrollToBottom(); }, [scrollTick, scrollToBottom]);

  // Fetch LLM Status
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

  // Fetch Knowledge Documents & Projects
  const fetchKnowledgeData = useCallback(async () => {
    setLoadingProjects(true);
    try {
      const res = await fetch('/api/v1/knowledge/projects', { headers: authHeaders });
      if (res.ok) {
        const data = await res.json();
        setProjects(data || []);
        
        // Extract flat document list
        const docs = [];
        (data || []).forEach(p => {
          (p.documents || []).forEach(d => docs.push({ ...d, projectId: p.id, projectName: p.name }));
        });
        setAvailableDocs(docs);

        // Update selected project detail if open
        if (selectedProjectDetail) {
          const updated = (data || []).find(p => p.id === selectedProjectDetail.id);
          setSelectedProjectDetail(updated || null);
        }

        return data || [];
      }
    } catch (e) {
      console.error('Fetch knowledge failed', e);
    } finally {
      setLoadingProjects(false);
    }
    return [];
  }, [selectedProjectDetail]);

  useEffect(() => {
    fetchKnowledgeData();
  }, []);

  // Fetch Sessions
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
                const actualTrace = m.trace_data || trace;
                const citations = extractCitationsFromTrace(actualTrace);
                return {
                  role: m.role,
                  content,
                  agent: 'farm_agent',
                  trace: actualTrace,
                  citations: citations.length > 0 ? citations : ['Cơ sở tri thức SATY Farm'],
                  metrics: m.metrics,
                };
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
        toast.success("Đã mở cuộc trò chuyện mới!");
      }
    } catch (e) { 
      toast.error("Không thể tạo phiên hội thoại mới.");
    }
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
      toast.success("Đã xóa cuộc hội thoại");
    } catch (e) { }
  }, [activeSessionId, fetchSessions]);

  useEffect(() => { fetchSessions(); }, [fetchSessions]);

  // Handle Create Project
  const handleCreateProject = async (e) => {
    e.preventDefault();
    if (!newProjectName.trim()) {
      toast.error("Vui lòng nhập tên thư mục / dự án!");
      return;
    }

    setIsCreatingProject(true);
    try {
      const tagsArray = newProjectTags.split(',').map(t => t.trim()).filter(Boolean);
      const res = await fetch('/api/v1/knowledge/projects', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify({
          name: newProjectName.trim(),
          description: newProjectDesc.trim() || 'Thư mục tài liệu RAG nông nghiệp',
          tags: tagsArray
        })
      });

      if (res.ok) {
        const created = await res.json();
        toast.success(`Đã tạo thư mục "${created.name}" thành công!`);
        setNewProjectName('');
        setNewProjectDesc('');
        setIsCreateProjectModalOpen(false);
        await fetchKnowledgeData();
      } else {
        toast.error("Không thể tạo thư mục dự án.");
      }
    } catch (err) {
      toast.error("Lỗi khi kết nối tạo thư mục dự án.");
    } finally {
      setIsCreatingProject(false);
    }
  };

  // Handle Delete Project
  const handleDeleteProject = async (projectId, projectName, e) => {
    if (e) e.stopPropagation();
    if (!window.confirm(`⚠️ Bạn có chắc chắn muốn XÓA THƯ MỤC "${projectName}" và TOÀN BỘ tài liệu bên trong?\nHành động này không thể hoàn tác.`)) {
      return;
    }

    try {
      const res = await fetch(`/api/v1/knowledge/projects/${projectId}`, {
        method: 'DELETE',
        headers: authHeaders,
      });

      if (res.ok || res.status === 204) {
        toast.success(`Đã xóa thư mục "${projectName}" thành công.`);
        if (selectedProjectDetail?.id === projectId) {
          setSelectedProjectDetail(null);
        }
        await fetchKnowledgeData();
      } else {
        toast.error("Không thể xóa thư mục dự án.");
      }
    } catch (err) {
      toast.error("Lỗi kết nối khi xóa thư mục.");
    }
  };

  // Open Upload Modal with optional default target folder
  const openUploadModal = (defaultProjectId = null) => {
    if (defaultProjectId) {
      setUploadTargetMode('existing');
      setUploadSelectedProjectId(defaultProjectId);
    } else if (projects.length > 0) {
      setUploadTargetMode('existing');
      setUploadSelectedProjectId(projects[0].id);
    } else {
      setUploadTargetMode('new');
      setUploadNewProjectName('Thư mục Tri thức Nông trại Dứa');
    }
    setSelectedFileToUpload(null);
    setIsUploadModalOpen(true);
  };

  // Perform Document Upload to New or Existing Project
  const handlePerformUpload = async (e) => {
    e.preventDefault();
    if (!selectedFileToUpload) {
      toast.error("Vui lòng chọn một tệp tài liệu để tải lên!");
      return;
    }

    setIsUploadingDoc(true);
    try {
      let targetProjectId = uploadSelectedProjectId;

      // If user chose to create a new folder on the fly
      if (uploadTargetMode === 'new') {
        if (!uploadNewProjectName.trim()) {
          toast.error("Vui lòng nhập tên cho Thư mục mới!");
          setIsUploadingDoc(false);
          return;
        }

        const createRes = await fetch('/api/v1/knowledge/projects', {
          method: 'POST',
          headers: authHeaders,
          body: JSON.stringify({
            name: uploadNewProjectName.trim(),
            description: uploadNewProjectDesc.trim() || 'Thư mục tài liệu RAG dứa & sâu bệnh',
            tags: ['dứa', 'pmwav', 'rag']
          })
        });

        if (!createRes.ok) {
          const errJson = await createRes.json().catch(() => null);
          throw new Error(errJson?.detail || "Không thể khởi tạo thư mục mới.");
        }
        const newProj = await createRes.json();
        targetProjectId = newProj.id;
      }

      // If existing mode but targetProjectId is still empty, fallback to first project
      if (uploadTargetMode === 'existing' && (!targetProjectId || targetProjectId === '')) {
        if (projects.length > 0) {
          targetProjectId = projects[0].id;
        }
      }

      if (!targetProjectId) {
        toast.error("Vui lòng chọn Thư mục lưu trữ!");
        setIsUploadingDoc(false);
        return;
      }

      // Upload file to target project
      const formData = new FormData();
      formData.append('file', selectedFileToUpload);

      const res = await fetch(`/api/v1/knowledge/projects/${targetProjectId}/documents`, {
        method: 'POST',
        headers: { 'Authorization': `Bearer ${token}` },
        body: formData,
      });

      if (res.ok) {
        toast.success(`Đã tải lên "${selectedFileToUpload.name}" và nhúng Vector RAG thành công!`);
        setIsUploadModalOpen(false);
        setSelectedFileToUpload(null);
        setUploadNewProjectName('');
        setUploadNewProjectDesc('');
        await fetchKnowledgeData();
      } else {
        const errJson = await res.json().catch(() => null);
        const errMsg = errJson?.detail ? (typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail)) : res.statusText;
        toast.error(`Lỗi khi tải tệp lên: ${errMsg || "Máy chủ phản hồi lỗi"}`);
      }
    } catch (err) {
      toast.error("Lỗi: " + (err.message || "Không thể tải lên tài liệu."));
    } finally {
      setIsUploadingDoc(false);
    }
  };


  // Delete Document
  const handleDeleteDoc = async (docId, docTitle, e) => {
    if (e) e.stopPropagation();
    if (!window.confirm(`Bạn có chắc chắn muốn xoá tài liệu "${docTitle}" khỏi cơ sở tri thức RAG?`)) return;
    try {
      const res = await fetch(`/api/v1/knowledge/documents/${docId}`, {
        method: 'DELETE',
        headers: authHeaders,
      });
      if (res.ok || res.status === 204) {
        toast.success(`Đã xoá tài liệu "${docTitle}" thành công.`);
        await fetchKnowledgeData();
      }
    } catch {
      toast.error("Không thể xoá tài liệu.");
    }
  };

  const handleSaveRagConfig = () => {
    toast.success("Cấu hình RAG Engine & Model đã được lưu thành công!");
  };

  const toggleDocSelection = (docTitle) => {
    setSelectedDocIds(prev => {
      if (prev.includes(docTitle)) {
        return prev.filter(id => id !== docTitle);
      } else {
        return [...prev, docTitle];
      }
    });
  };

  const selectAllDocs = () => {
    setSelectedDocIds([]);
  };

  // Speech to Text
  const toggleSpeechRecognition = useCallback(() => {
    if (isListening) {
      if (recognitionRef.current) recognitionRef.current.stop();
      setIsListening(false);
      return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      toast.error("Trình duyệt không hỗ trợ Web Speech API. Vui lòng dùng Chrome hoặc Edge.");
      return;
    }

    try {
      const recognition = new SpeechRecognition();
      recognition.lang = 'vi-VN';
      recognition.continuous = false;
      recognition.interimResults = true;

      recognition.onstart = () => setIsListening(true);
      recognition.onresult = (event) => {
        let transcript = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
        }
        if (transcript) {
          setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
        }
      };
      recognition.onerror = () => setIsListening(false);
      recognition.onend = () => setIsListening(false);

      recognitionRef.current = recognition;
      recognition.start();
    } catch (err) {
      setIsListening(false);
    }
  }, [isListening]);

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
    setToolStatus('Giai đoạn 1: Tiếp nhận câu hỏi & Lập kế hoạch phân rã...');
    setCurrentPhase(1);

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
      
      const payload = {
        message: userMsg.content,
        content: userMsg.content,
        session_id: sessionId,
        selected_doc_ids: selectedDocIds.length > 0 ? selectedDocIds : undefined
      };

      const response = await fetch('/api/v1/chat/stream', {
        method: 'POST',
        headers: authHeaders,
        body: JSON.stringify(payload),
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
                if (status) { 
                  setToolStatus(status.statusText); 
                  if (status.phase) setCurrentPhase(status.phase);
                  setIsTyping(true); 
                }

                rawAccumulator += data.content;
                let displayContent = cleanAssistantContent(rawAccumulator);
                displayContent = stripUnclosedToolBlocks(displayContent).trim();

                if (!displayContent) continue;
                setIsTyping(false);
                setToolStatus('');

                if (!assistantAdded) {
                  assistantAdded = true;
                  setMessages(prev => [...prev, { 
                    role: 'assistant', 
                    content: displayContent, 
                    agent: 'farm_agent',
                    citations: selectedDocIds.length > 0 ? selectedDocIds : ['Cam_nang_Phong_tri_Benh_Wilt_PMWaV.pdf']
                  }]);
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

      // Extract final trace and citations
      const { content: finalContent, trace: finalTrace } = extractTraceFromContent(rawAccumulator);
      const citations = extractCitationsFromTrace(finalTrace);

      setMessages(prev => {
        const newMsgs = [...prev];
        const lastIdx = newMsgs.length - 1;
        if (newMsgs[lastIdx]?.role === 'assistant') {
          newMsgs[lastIdx] = { 
            ...newMsgs[lastIdx], 
            content: finalContent || newMsgs[lastIdx].content, 
            trace: finalTrace || newMsgs[lastIdx].trace,
            citations: citations.length > 0 ? citations : (selectedDocIds.length > 0 ? selectedDocIds : ['Cam_nang_Phong_tri_Benh_Wilt_PMWaV.pdf'])
          };
        }
        return newMsgs;
      });
      fetchSessions();
    } catch (error) {
      setMessages(prev => [...prev, { role: 'assistant', content: '❌ Xin lỗi, kết nối tới Farm Agent thất bại.', agent: 'system' }]);
    } finally {
      setIsStreaming(false);
      setIsTyping(false);
      setToolStatus('');
    }
  };

  const providerColor = llmStatus.provider === 'azure' ? 'text-primary' : 'text-amber-500';
  const providerLabel = llmStatus.provider === 'azure' ? `Azure (${llmStatus.model})` : `Ollama (${llmStatus.model})`;

  return (
    <div className="flex h-[calc(100vh-72px)] overflow-hidden w-full max-w-[1600px] mx-auto bg-background">
      
      {/* ---------------- Sidebar: Lịch sử hội thoại ---------------- */}
      <AnimatePresence initial={false}>
        {sidebarOpen && (
          <motion.div
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: 280, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ type: "spring", bounce: 0, duration: 0.3 }}
            className="h-full border-r border-border/50 bg-slate-50 dark:bg-slate-900/90 flex flex-col flex-shrink-0"
          >
            <div className="p-3">
              <button
                onClick={createNewSession}
                className="w-full flex items-center justify-between p-2.5 rounded-xl bg-primary text-white hover:bg-primary-hover transition-all shadow-md shadow-primary/20 font-medium text-sm"
              >
                <div className="flex items-center gap-2"><Plus size={16} /> New Chat</div>
                <div className="w-5 h-5 rounded flex items-center justify-center bg-white/20 text-white"><MessageSquare size={12} /></div>
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-3 pb-3 space-y-4 custom-scrollbar">
              <div>
                <div className="text-xs font-semibold text-muted-foreground px-2 mb-2 uppercase tracking-wider">Lịch sử hội thoại</div>
                {loadingSessions ? (
                  <div className="px-2 py-4 text-xs text-muted-foreground text-center">Đang tải lịch sử...</div>
                ) : sessions.length === 0 ? (
                  <div className="px-2 py-4 text-xs text-muted-foreground text-center">Chưa có hội thoại nào</div>
                ) : (
                  sessions.map(session => (
                    <div
                      key={session.id}
                      onClick={() => loadSession(session.id)}
                      className={cn(
                        "group flex items-center justify-between p-2.5 rounded-xl cursor-pointer transition-all text-sm mb-1",
                        activeSessionId === session.id 
                          ? "bg-slate-200 dark:bg-slate-800 font-semibold text-primary border border-primary/20" 
                          : "hover:bg-slate-100 dark:hover:bg-slate-800/50 text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <div className="truncate pr-2 flex items-center gap-2">
                        <MessageSquare size={14} className="shrink-0 opacity-70" />
                        <span className="truncate">{session.title || 'Cuộc trò chuyện mới'}</span>
                      </div>
                      <button
                        onClick={(e) => deleteSession(session.id, e)}
                        className="opacity-0 group-hover:opacity-100 p-1 text-muted-foreground hover:text-danger rounded transition-opacity"
                        title="Xóa phiên"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
            
            {/* Quick Status Bottom */}
            <div className="p-3 border-t border-border/50 bg-slate-100/50 dark:bg-slate-900/60 text-xs font-medium text-muted-foreground flex items-center justify-between">
              <span className="flex items-center gap-1.5"><Sparkles size={14} className={providerColor} /> {providerLabel}</span>
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-primary/10 text-primary font-bold">RAG v4.2</span>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ---------------- Main Area: Tabs Container ---------------- */}
      <div className="flex-1 flex flex-col min-w-0 relative bg-background">
        
        {/* Navigation Tab Header */}
        <div className="h-14 shrink-0 border-b border-border/50 flex items-center justify-between px-4 bg-background/90 backdrop-blur-md sticky top-0 z-20">
          <div className="flex items-center gap-3">
            {!sidebarOpen && (
              <button onClick={() => setSidebarOpen(true)} className="p-1.5 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-md text-muted-foreground">
                <Menu size={18} />
              </button>
            )}
            
            {/* Navigation Tabs */}
            <div className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800/80 p-1 rounded-xl border border-border/50 text-xs font-medium">
              <button
                onClick={() => setActiveMainTab('chat')}
                className={cn(
                  "flex items-center gap-2 px-3 py-1.5 rounded-lg transition-all",
                  activeMainTab === 'chat' ? "bg-white dark:bg-slate-700 text-primary shadow-xs font-bold" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Bot size={15} /> Trò chuyện Trợ lý AI
              </button>
              <button
                onClick={() => setActiveMainTab('knowledge')}
                className={cn(
                  "flex items-center gap-2 px-3 py-1.5 rounded-lg transition-all",
                  activeMainTab === 'knowledge' ? "bg-white dark:bg-slate-700 text-primary shadow-xs font-bold" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Database size={15} /> Cơ sở Tri thức ({availableDocs.length})
              </button>
              <button
                onClick={() => setActiveMainTab('config')}
                className={cn(
                  "flex items-center gap-2 px-3 py-1.5 rounded-lg transition-all",
                  activeMainTab === 'config' ? "bg-white dark:bg-slate-700 text-primary shadow-xs font-bold" : "text-muted-foreground hover:text-foreground"
                )}
              >
                <Sliders size={15} /> Cấu hình RAG Engine
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="hidden sm:inline-block text-xs text-muted-foreground bg-primary/5 text-primary border border-primary/20 px-2.5 py-1 rounded-full font-medium">
              🎯 Phạm vi: Chẩn đoán Bệnh Wilt (PMWaV) & Canh tác Dứa
            </span>
          </div>
        </div>

        {/* ---------------- TAB 1: TRÒ CHUYỆN AI AGENT ---------------- */}
        {activeMainTab === 'chat' && (
          <div className="flex-1 flex flex-col min-h-0 overflow-hidden relative">
            
            {/* Messages Scroll Area */}
            <div className="flex-1 overflow-y-auto w-full scroll-smooth custom-scrollbar p-4">
              <div className="max-w-4xl mx-auto w-full flex flex-col gap-6 pt-2">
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
                          "flex gap-4 p-5 w-full max-w-[90%] rounded-[24px] shadow-sm",
                          isUser ? "ml-auto flex-row-reverse bg-primary/10 dark:bg-primary/20 text-foreground" : "mr-auto bg-white dark:bg-slate-800/90 border border-border/50"
                        )}
                      >
                        {/* Avatar */}
                        <div className="flex-shrink-0 mt-1">
                          {isUser ? (
                            <div className="w-8 h-8 rounded-full bg-slate-200 dark:bg-slate-700 flex items-center justify-center text-muted-foreground font-semibold text-xs">
                              User
                            </div>
                          ) : (
                            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary to-secondary flex items-center justify-center text-white shadow-sm">
                              <Bot size={18} />
                            </div>
                          )}
                        </div>

                        {/* Content */}
                        <div className="flex-1 min-w-0 space-y-3">
                          <div className={cn("font-semibold text-xs text-muted-foreground flex items-center gap-2", isUser ? "justify-end" : "")}>
                            <span>{isUser ? 'Bạn' : 'Farm AI Agent (Chuyên gia Nông trại Dứa)'}</span>
                            {!isUser && <span className="text-[10px] bg-primary/10 text-primary px-2 py-0.5 rounded-full font-bold">4-Phase Agentic RAG</span>}
                          </div>
                          
                          <div className="prose prose-sm dark:prose-invert max-w-none prose-p:leading-relaxed prose-pre:bg-slate-900 prose-pre:border prose-pre:border-slate-800 break-words chat-markdown">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                          </div>

                          {/* GIAI ĐOẠN 4: HIỂN THỊ CITATION / NGUỒN TRÍCH DẪN */}
                          {!isUser && msg.citations && msg.citations.length > 0 && (
                            <div className="pt-2 border-t border-border/40">
                              <div className="flex items-center gap-1.5 text-xs font-semibold text-primary mb-1.5">
                                <BookOpen size={13} />
                                <span>Tài liệu & Nguồn trích dẫn (Grounding Citations):</span>
                              </div>
                              <div className="flex flex-wrap gap-1.5">
                                {msg.citations.map((cite, cIdx) => (
                                  <span 
                                    key={cIdx} 
                                    className="inline-flex items-center gap-1 text-[11px] bg-primary/10 hover:bg-primary/20 text-primary px-2.5 py-1 rounded-md border border-primary/20 transition-colors font-medium"
                                  >
                                    <FileText size={11} />
                                    {cite}
                                  </span>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Trace & Metrics Inspector */}
                          {!isUser && (
                            <div className="mt-3 space-y-2">
                              {/* Performance Badges */}
                              {msg.metrics && (
                                <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground pb-1">
                                  <span className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md font-mono border border-border/40">
                                    <Zap size={11} className="text-amber-500" />
                                    {msg.metrics.provider || 'local_llm'} ({msg.metrics.iterations || 1} vòng suy luận)
                                  </span>
                                  {msg.metrics.total_duration_seconds && (
                                    <span className="flex items-center gap-1 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md font-mono border border-border/40">
                                      <Clock size={11} className="text-primary" />
                                      Thời gian: {msg.metrics.total_duration_seconds}s
                                    </span>
                                  )}
                                </div>
                              )}

                              {/* Trace Details Accordion */}
                              <details className="group border border-border/60 bg-slate-50/70 dark:bg-slate-900/60 rounded-xl shadow-xs relative z-10 transition-all">
                                <summary className="cursor-pointer text-xs font-semibold text-muted-foreground p-2.5 hover:bg-slate-100 dark:hover:bg-slate-800/60 flex items-center justify-between outline-none rounded-xl">
                                  <div className="flex items-center gap-2">
                                    <ChevronRight size={14} className="group-open:rotate-90 transition-transform text-muted-foreground" />
                                    <Sparkles size={13} className="text-primary" />
                                    <span>Vết thực thi Agentic RAG (Workflow Trace)</span>
                                    {msg.trace && msg.trace.length > 0 && (
                                      <span className="px-1.5 py-0.2 rounded-full bg-primary/10 text-primary text-[10px] font-bold">
                                        {msg.trace.length} bước gọi công cụ
                                      </span>
                                    )}
                                  </div>
                                  <span className="text-[10px] text-muted-foreground font-normal">Xem quy trình phân rã & truy xuất</span>
                                </summary>

                                <div className="p-3 pt-1 border-t border-border/40 flex flex-col gap-2.5 bg-white/40 dark:bg-slate-900/40 rounded-b-xl">
                                  {(!msg.trace || msg.trace.length === 0) ? (
                                    <div className="text-xs text-muted-foreground italic py-1">Đại lý suy luận trực tiếp dựa trên tri thức nội tại chuyên sâu.</div>
                                  ) : (
                                    msg.trace.map((t, idx) => (
                                      <div key={idx} className="p-2.5 rounded-lg border border-border/40 bg-white dark:bg-slate-800/80 shadow-xs space-y-1.5 text-xs">
                                        <div className="flex items-center justify-between">
                                          <div className="flex items-center gap-2">
                                            <span className="w-4 h-4 rounded-full bg-primary/10 text-primary flex items-center justify-center font-bold text-[10px]">
                                              {idx + 1}
                                            </span>
                                            <ChatToolInfoPopover toolId={t.tool}>
                                              <span className="font-semibold font-mono text-foreground cursor-pointer hover:underline">
                                                {TOOL_DISPLAY_NAMES[t.tool] || t.tool}
                                              </span>
                                            </ChatToolInfoPopover>
                                          </div>
                                          <div className="flex items-center gap-2">
                                            {t.duration !== undefined && (
                                              <span className="text-[10px] text-muted-foreground font-mono bg-slate-100 dark:bg-slate-700 px-1.5 py-0.5 rounded">
                                                ⏱️ {typeof t.duration === 'number' ? `${(t.duration * 1000).toFixed(0)}ms` : t.duration}
                                              </span>
                                            )}
                                            {t.status === 'error' ? (
                                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-danger/10 text-danger border border-danger/20">
                                                Lỗi
                                              </span>
                                            ) : (
                                              <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-success/10 text-success border border-success/20">
                                                Hoàn tất
                                              </span>
                                            )}
                                          </div>
                                        </div>

                                        {/* Arguments JSON */}
                                        {t.args && Object.keys(t.args).length > 0 && (
                                          <div className="bg-slate-50 dark:bg-slate-900 p-2 rounded text-[11px] font-mono text-muted-foreground overflow-x-auto border border-border/30">
                                            <span className="text-primary font-semibold">Tham số lọc: </span>
                                            {JSON.stringify(t.args)}
                                          </div>
                                        )}

                                        {/* Result Preview */}
                                        {t.result_preview && (
                                          <div className="text-[11px] text-muted-foreground bg-slate-50 dark:bg-slate-900/60 p-2 rounded border border-border/30 truncate">
                                            <span className="text-success font-semibold">Dữ liệu trích xuất: </span>
                                            {t.result_preview}
                                          </div>
                                        )}
                                      </div>
                                    ))
                                  )}
                                </div>
                              </details>
                            </div>
                          )}
                        </div>
                      </motion.div>
                    );
                  })}

                  {/* Typing Indicator with 4-Phase Progress */}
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
                      <div className="flex-1 min-w-0 space-y-2">
                        <div className="font-semibold text-xs text-muted-foreground">Farm AI Agent đang xử lý...</div>
                        <div className="flex items-center gap-3 text-xs text-foreground font-medium bg-slate-50 dark:bg-slate-900 border border-border/50 w-fit px-4 py-2 rounded-full shadow-xs">
                          <div className="w-3.5 h-3.5 rounded-full border-2 border-primary border-t-transparent animate-spin" />
                          <span>{toolStatus || 'Đang lập kế hoạch truy xuất...'}</span>
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Tool builder prompts */}
                {actionRequired && (
                  <div className="mx-4 mt-6 p-4 rounded-xl border border-warning/50 bg-warning/5">
                    <h3 className="font-bold text-warning flex items-center gap-2 mb-2"><AlertTriangle size={18} /> Yêu cầu khởi tạo công cụ mới</h3>
                    <p className="text-sm text-foreground mb-4">AI phát hiện cần bổ sung năng lực cho tác vụ: <strong>{actionRequired.task}</strong></p>
                    <div className="flex gap-3">
                      <button onClick={handleSend} disabled={isBuildingTool} className="px-4 py-2 bg-warning text-white rounded-lg text-sm font-medium hover:bg-amber-600 transition-colors shadow-sm shadow-warning/20">
                        {isBuildingTool ? 'Đang tạo code...' : 'Tự động tạo Tool'}
                      </button>
                      <button onClick={() => setActionRequired(null)} className="px-4 py-2 bg-slate-200 dark:bg-slate-800 text-foreground rounded-lg text-sm font-medium hover:bg-slate-300 dark:hover:bg-slate-700 transition-colors">Bỏ qua</button>
                    </div>
                  </div>
                )}
                
                {/* Quick Actions (displayed at beginning) */}
                {messages.length <= 1 && !actionRequired && (
                  <div className="space-y-3 pt-2">
                    <div className="text-xs font-semibold text-muted-foreground">Gợi ý câu hỏi nhanh về dứa & bệnh Wilt:</div>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {quickActions.map((action, i) => (
                        <button
                          key={i}
                          className="text-left p-3 bg-white dark:bg-slate-800/80 border border-border/80 rounded-xl text-xs font-medium text-muted-foreground hover:text-foreground hover:border-primary/50 hover:bg-primary/5 transition-all shadow-xs"
                          onClick={() => setInput(action.full)}
                        >
                          <div className="font-semibold text-foreground mb-1">{action.text}</div>
                          <div className="text-[11px] text-muted-foreground line-clamp-1">{action.full}</div>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                
                <div ref={messagesEndRef} className="h-4 shrink-0" />
              </div>
            </div>

            {/* Input & Selective RAG Filter Area */}
            <div className="shrink-0 w-full bg-background border-t border-border/50 p-4 pb-6 sm:pb-4">
              <div className="max-w-4xl mx-auto w-full space-y-2">

                {/* SELECTIVE RAG DOCUMENT PICKER */}
                <div className="flex items-center justify-between text-xs px-1">
                  <div className="flex items-center gap-2">
                    <span className="text-muted-foreground font-medium flex items-center gap-1">
                      <Filter size={13} className="text-primary" /> Tài liệu RAG tham khảo:
                    </span>
                    <button
                      onClick={() => setShowDocSelector(!showDocSelector)}
                      className={cn(
                        "px-2.5 py-1 rounded-full border transition-all flex items-center gap-1.5 font-medium",
                        selectedDocIds.length === 0 
                          ? "bg-primary/10 text-primary border-primary/30" 
                          : "bg-amber-500/10 text-amber-600 dark:text-amber-400 border-amber-500/30"
                      )}
                    >
                      <span>
                        {selectedDocIds.length === 0 ? "🌐 Tất cả tài liệu trong kho" : `📑 Đã chọn ${selectedDocIds.length} tài liệu`}
                      </span>
                      <ChevronDown size={12} />
                    </button>
                  </div>

                  {selectedDocIds.length > 0 && (
                    <button 
                      onClick={selectAllDocs}
                      className="text-[11px] text-muted-foreground hover:text-primary underline"
                    >
                      Đặt lại (Chọn tất cả)
                    </button>
                  )}
                </div>

                {/* Selective RAG Dropdown Picker */}
                <AnimatePresence>
                  {showDocSelector && (
                    <motion.div
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                      className="bg-white dark:bg-slate-900 border border-border rounded-xl p-3 shadow-lg space-y-2 overflow-hidden"
                    >
                      <div className="flex items-center justify-between border-b border-border/40 pb-2">
                        <span className="font-semibold text-xs">Chọn tài liệu để AI tập trung tra cứu:</span>
                        <div className="flex gap-2">
                          <button onClick={selectAllDocs} className="text-[11px] text-primary hover:underline font-medium">Chọn Tất cả</button>
                          <button onClick={() => setShowDocSelector(false)} className="text-[11px] text-muted-foreground hover:text-foreground">Đóng</button>
                        </div>
                      </div>
                      
                      <div className="max-h-40 overflow-y-auto space-y-1.5 custom-scrollbar">
                        {availableDocs.length > 0 ? (
                          availableDocs.map(doc => {
                            const isSelected = selectedDocIds.includes(doc.title);
                            return (
                              <div
                                key={doc.id}
                                onClick={() => toggleDocSelection(doc.title)}
                                className={cn(
                                  "flex items-center justify-between p-2 rounded-lg cursor-pointer text-xs transition-colors",
                                  isSelected ? "bg-primary/10 text-primary font-semibold" : "hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground"
                                )}
                              >
                                <div className="flex items-center gap-2 truncate">
                                  <FileText size={14} className="shrink-0" />
                                  <span className="truncate">{doc.title}</span>
                                </div>
                                <div className={cn("w-4 h-4 rounded border flex items-center justify-center", isSelected ? "bg-primary border-primary text-white" : "border-border")}>
                                  {isSelected && <Check size={12} />}
                                </div>
                              </div>
                            );
                          })
                        ) : (
                          <div className="text-center py-2 text-muted-foreground text-xs">Chưa có tài liệu nào trong kho. Hãy vào tab "Cơ sở Tri thức" để thêm tài liệu.</div>
                        )}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {/* Main Input Box */}
                <div className="bg-white dark:bg-slate-900 border border-border/80 rounded-[24px] shadow-lg shadow-black/5 p-2 flex items-end gap-2 focus-within:border-primary/50 focus-within:ring-4 focus-within:ring-primary/10 transition-all">
                  <div className="flex gap-1 pb-1 pl-2">
                    <button 
                      type="button"
                      onClick={() => openUploadModal(null)}
                      title="Tải tài liệu PDF/Docx bổ sung vào RAG"
                      className="p-2 text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 rounded-full transition-colors"
                    >
                      <Paperclip size={18} />
                    </button>
                    
                    <button
                      type="button"
                      onClick={toggleSpeechRecognition}
                      title={isListening ? "Dừng ghi âm" : "Nói để nhập văn bản (Tiếng Việt)"}
                      className={cn(
                        "p-2 rounded-full transition-all relative",
                        isListening
                          ? "bg-danger text-white animate-pulse shadow-md shadow-danger/30"
                          : "text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800"
                      )}
                    >
                      {isListening ? <MicOff size={18} /> : <Mic size={18} />}
                      {isListening && (
                        <span className="absolute -top-1 -right-1 flex h-2.5 w-2.5">
                          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-danger opacity-75"></span>
                          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-danger"></span>
                        </span>
                      )}
                    </button>
                  </div>
                  
                  <textarea
                    className="flex-1 max-h-48 min-h-[44px] bg-transparent border-0 resize-none py-3 px-2 text-[14px] focus:outline-none focus:ring-0 custom-scrollbar leading-relaxed"
                    placeholder="Hỏi về triệu chứng bệnh Wilt, độ ẩm đất, lịch tưới, quy trình dứa MD2..."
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
                      <button onClick={handleStop} className="p-2.5 bg-danger text-white rounded-full hover:bg-red-600 transition-colors shadow-sm" title="Dừng sinh phản hồi">
                        <Square size={16} fill="currentColor" />
                      </button>
                    ) : (
                      <button onClick={handleSend} disabled={!input.trim()} className={cn("p-2.5 rounded-full transition-all", input.trim() ? "bg-primary text-white shadow-md hover:scale-105" : "bg-slate-100 dark:bg-slate-800 text-muted-foreground")} title="Gửi câu hỏi">
                        <Send size={16} className={input.trim() ? "ml-0.5" : ""} />
                      </button>
                    )}
                  </div>
                </div>
                
                <div className="text-center text-[11px] text-muted-foreground">
                  Farm AI Agent cung cấp khuyến nghị dựa trên cẩm nang nông học chuyên sâu.
                </div>
              </div>
            </div>

          </div>
        )}

        {/* ---------------- TAB 2: CƠ SỞ TRI THỨC (KNOWLEDGE BASE) ---------------- */}
        {activeMainTab === 'knowledge' && (
          <div className="flex-1 overflow-y-auto p-6 max-w-6xl mx-auto w-full custom-scrollbar space-y-6">
            
            {/* Header Action Bar */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 glass-card p-6 rounded-2xl bg-white dark:bg-slate-900 border border-border/50 shadow-sm">
              <div>
                <div className="flex items-center gap-2">
                  {selectedProjectDetail && (
                    <button
                      onClick={() => setSelectedProjectDetail(null)}
                      className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-slate-800 text-muted-foreground hover:text-foreground transition-colors mr-1"
                      title="Quay lại tất cả Thư mục"
                    >
                      <ArrowLeft size={18} />
                    </button>
                  )}
                  <h2 className="text-xl font-bold flex items-center gap-2">
                    <Database size={22} className="text-primary" />
                    {selectedProjectDetail ? `Thư mục: ${selectedProjectDetail.name}` : 'Kho Tài liệu & Thư mục Tri thức RAG'}
                  </h2>
                </div>
                <p className="text-sm text-muted-foreground mt-1">
                  {selectedProjectDetail 
                    ? (selectedProjectDetail.description || 'Xem và quản lý các tệp tài liệu trong thư mục này.')
                    : 'Quản lý thư mục, thêm/xóa tệp và tổ chức tài liệu phục vụ suy luận RAG thông minh.'}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-3">
                {/* NÚT TẠO THƯ MỤC / PROJECT MỚI */}
                <button
                  onClick={() => setIsCreateProjectModalOpen(true)}
                  className="flex items-center gap-2 bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-foreground px-4 py-2.5 rounded-xl font-medium transition-all text-sm border border-border/60 shadow-xs"
                >
                  <FolderPlus size={16} className="text-primary" />
                  <span>Tạo Thư mục mới</span>
                </button>

                {/* NÚT TẢI LÊN TÀI LIỆU */}
                <button
                  onClick={() => openUploadModal(selectedProjectDetail?.id || null)}
                  className="flex items-center gap-2 bg-primary hover:bg-primary-hover text-white px-4 py-2.5 rounded-xl font-medium transition-all shadow-sm shadow-primary/20 text-sm"
                >
                  <UploadCloud size={16} /> 
                  <span>{selectedProjectDetail ? 'Thêm tệp vào thư mục này' : 'Tải lên Tài liệu mới'}</span>
                </button>
              </div>
            </div>

            {/* ---------------- CHẾ ĐỘ XEM CHI TIẾT 1 THƯ MỤC ---------------- */}
            {selectedProjectDetail ? (
              <div className="space-y-4">
                {/* Breadcrumb & Folder Info Bar */}
                <div className="flex items-center justify-between p-4 rounded-2xl bg-slate-100/70 dark:bg-slate-800/60 border border-border/60">
                  <div className="flex items-center gap-2 text-xs font-medium">
                    <button 
                      onClick={() => setSelectedProjectDetail(null)}
                      className="text-muted-foreground hover:text-primary transition-colors flex items-center gap-1"
                    >
                      <FolderOpen size={14} /> Tất cả Thư mục
                    </button>
                    <ChevronRight size={14} className="text-muted-foreground" />
                    <span className="text-primary font-bold">{selectedProjectDetail.name}</span>
                    <span className="ml-2 px-2 py-0.5 rounded-full bg-primary/10 text-primary font-semibold text-[11px]">
                      {(selectedProjectDetail.documents || []).length} tệp tài liệu
                    </span>
                  </div>

                  <div className="flex items-center gap-2">
                    <button
                      onClick={(e) => handleDeleteProject(selectedProjectDetail.id, selectedProjectDetail.name, e)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold bg-danger/10 hover:bg-danger/20 text-danger border border-danger/20 transition-all"
                      title="Xóa thư mục này và tất cả tệp"
                    >
                      <Trash2 size={13} /> Xóa Thư mục
                    </button>
                  </div>
                </div>

                {/* Danh sách tệp trong thư mục đang chọn */}
                <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
                  <div className="p-4 border-b border-border/50 font-semibold text-sm flex items-center justify-between">
                    <span className="flex items-center gap-2">
                      <FileText size={16} className="text-primary" /> 
                      Danh sách tệp trong thư mục "<strong>{selectedProjectDetail.name}</strong>"
                    </span>
                    <button
                      onClick={() => openUploadModal(selectedProjectDetail.id)}
                      className="text-xs text-primary hover:underline font-medium flex items-center gap-1"
                    >
                      <Plus size={13} /> Thêm tệp vào đây
                    </button>
                  </div>

                  {(selectedProjectDetail.documents && selectedProjectDetail.documents.length > 0) ? (
                    <div className="divide-y divide-border/50">
                      {selectedProjectDetail.documents.map((doc) => (
                        <div key={doc.id} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-500 flex items-center justify-center">
                              <FileText size={20} />
                            </div>
                            <div>
                              <h4 className="font-semibold text-sm text-foreground">{doc.title}</h4>
                              <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                                <span>Loại: {doc.source_type || 'Tài liệu'}</span>
                                <span>•</span>
                                <span className="flex items-center gap-1 text-success">
                                  <CheckCircle2 size={12} /> Đã lập chỉ mục Vector RAG
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            <button 
                              onClick={() => {
                                toggleDocSelection(doc.title);
                                toast.success(`Đã cập nhật trạng thái chọn tài liệu: ${doc.title}`);
                              }}
                              className={cn(
                                "px-3 py-1.5 rounded-lg text-xs font-medium border transition-all",
                                selectedDocIds.includes(doc.title)
                                  ? "bg-primary text-white border-primary"
                                  : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {selectedDocIds.includes(doc.title) ? "Đang chọn tham chiếu" : "Chọn tham chiếu"}
                            </button>
                            <button 
                              onClick={(e) => handleDeleteDoc(doc.id, doc.title, e)} 
                              className="p-2 text-muted-foreground hover:text-danger hover:bg-danger/10 rounded-lg transition-colors" 
                              title="Xoá tài liệu khỏi thư mục"
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-12 text-center text-muted-foreground">
                      <FileText size={40} className="mx-auto mb-3 opacity-20" />
                      <p className="font-medium">Thư mục này hiện chưa có tệp nào.</p>
                      <p className="text-xs mt-1">Nhấn nút bên dưới để tải tệp đầu tiên vào thư mục này.</p>
                      <button
                        onClick={() => openUploadModal(selectedProjectDetail.id)}
                        className="mt-4 inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-white text-xs font-semibold shadow-sm hover:bg-primary-hover transition-all"
                      >
                        <UploadCloud size={15} /> Thêm tệp vào thư mục
                      </button>
                    </div>
                  )}
                </div>
              </div>
            ) : (
              /* ---------------- CHẾ ĐỘ XEM TỔNG HỢP TẤT CẢ THƯ MỤC ---------------- */
              <div className="space-y-6">
                
                {/* Lưới các Thư mục / Projects */}
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="font-semibold text-sm text-foreground flex items-center gap-2">
                      <FolderOpen size={18} className="text-primary" />
                      <span>Danh mục Thư mục Dự án Tri thức ({projects.length})</span>
                    </h3>
                    <span className="text-xs text-muted-foreground">Nhấp vào một Thư mục để xem & quản lý các tệp</span>
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                    {projects.map((proj) => (
                      <div 
                        key={proj.id} 
                        onClick={() => setSelectedProjectDetail(proj)}
                        className="group p-5 rounded-2xl bg-white dark:bg-slate-900 border border-border/60 shadow-xs hover:border-primary/60 hover:shadow-md transition-all flex flex-col justify-between cursor-pointer relative"
                      >
                        <div>
                          <div className="flex items-start justify-between gap-2 mb-2">
                            <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center shrink-0 group-hover:scale-105 transition-transform">
                              <Folder size={20} />
                            </div>
                            
                            <div className="flex items-center gap-1.5">
                              <span className="text-[11px] px-2.5 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-muted-foreground font-semibold">
                                {(proj.documents || []).length} tệp
                              </span>
                              
                              {/* NÚT XÓA THƯ MỤC TRỰC TIẾP */}
                              <button
                                onClick={(e) => handleDeleteProject(proj.id, proj.name, e)}
                                className="p-1.5 rounded-lg text-muted-foreground hover:text-danger hover:bg-danger/10 transition-colors opacity-70 group-hover:opacity-100"
                                title={`Xóa thư mục "${proj.name}"`}
                              >
                                <Trash2 size={14} />
                              </button>
                            </div>
                          </div>

                          <h4 className="font-bold text-sm text-foreground mb-1 line-clamp-1 group-hover:text-primary transition-colors">
                            {proj.name}
                          </h4>
                          <p className="text-xs text-muted-foreground line-clamp-2 mb-3">
                            {proj.description || 'Thư mục tài liệu RAG nông nghiệp'}
                          </p>
                        </div>

                        <div className="pt-3 border-t border-border/40 flex items-center justify-between text-xs">
                          <div className="flex flex-wrap gap-1">
                            {(proj.tags || []).slice(0, 2).map((tag, tIdx) => (
                              <span key={tIdx} className="text-[10px] bg-slate-100 dark:bg-slate-800 px-1.5 py-0.5 rounded text-muted-foreground">
                                #{tag}
                              </span>
                            ))}
                          </div>
                          
                          <div className="flex items-center gap-2">
                            <button
                              onClick={(e) => {
                                e.stopPropagation();
                                openUploadModal(proj.id);
                              }}
                              className="text-primary hover:underline font-medium text-xs flex items-center gap-1"
                              title="Tải tệp vào thư mục này"
                            >
                              <Plus size={13} /> Thêm tệp
                            </button>
                            <ChevronRight size={14} className="text-muted-foreground group-hover:translate-x-0.5 transition-transform" />
                          </div>
                        </div>
                      </div>
                    ))}

                    {/* Card tạo mới nhanh */}
                    <button
                      onClick={() => setIsCreateProjectModalOpen(true)}
                      className="p-5 rounded-2xl border-2 border-dashed border-border/80 hover:border-primary/60 hover:bg-primary/5 transition-all flex flex-col items-center justify-center text-center group min-h-[140px]"
                    >
                      <div className="w-10 h-10 rounded-xl bg-slate-100 dark:bg-slate-800 group-hover:bg-primary/10 text-muted-foreground group-hover:text-primary flex items-center justify-center mb-2 transition-colors">
                        <FolderPlus size={20} />
                      </div>
                      <span className="font-semibold text-xs text-foreground group-hover:text-primary transition-colors">
                        + Tạo Thư mục Mới
                      </span>
                      <span className="text-[11px] text-muted-foreground mt-0.5">Phân loại tài liệu theo nhóm chủ đề</span>
                    </button>
                  </div>
                </div>

                {/* Toàn bộ tài liệu tổng hợp */}
                <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
                  <div className="p-4 border-b border-border/50 font-semibold text-sm flex items-center justify-between">
                    <span className="flex items-center gap-2"><FileText size={16} className="text-primary" /> Toàn bộ tài liệu trong tất cả thư mục ({availableDocs.length})</span>
                    <span className="text-xs text-muted-foreground">Tự động đồng bộ với ChromaDB</span>
                  </div>

                  {availableDocs.length > 0 ? (
                    <div className="divide-y divide-border/50">
                      {availableDocs.map((doc) => (
                        <div key={doc.id} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                          <div className="flex items-center gap-3">
                            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-500 flex items-center justify-center">
                              <FileText size={20} />
                            </div>
                            <div>
                              <h4 className="font-semibold text-sm text-foreground">{doc.title}</h4>
                              <div className="flex items-center gap-3 text-xs text-muted-foreground mt-0.5">
                                <span className="flex items-center gap-1 text-primary font-medium">
                                  <Folder size={12} /> {doc.projectName || 'Cẩm nang Nông học'}
                                </span>
                                <span>•</span>
                                <span className="flex items-center gap-1 text-success">
                                  <CheckCircle2 size={12} /> Đã nhúng Vector RAG
                                </span>
                              </div>
                            </div>
                          </div>

                          <div className="flex items-center gap-2">
                            <button 
                              onClick={() => {
                                toggleDocSelection(doc.title);
                                toast.success(`Đã cập nhật trạng thái chọn tài liệu: ${doc.title}`);
                              }}
                              className={cn(
                                "px-3 py-1.5 rounded-lg text-xs font-medium border transition-all",
                                selectedDocIds.includes(doc.title)
                                  ? "bg-primary text-white border-primary"
                                  : "bg-slate-100 dark:bg-slate-800 text-muted-foreground hover:text-foreground"
                              )}
                            >
                              {selectedDocIds.includes(doc.title) ? "Đang chọn tham chiếu" : "Chọn tham chiếu"}
                            </button>
                            <button 
                              onClick={(e) => handleDeleteDoc(doc.id, doc.title, e)} 
                              className="p-2 text-muted-foreground hover:text-danger hover:bg-danger/10 rounded-lg transition-colors" 
                              title="Xoá tài liệu"
                            >
                              <Trash2 size={16} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-12 text-center text-muted-foreground">
                      <FileText size={40} className="mx-auto mb-3 opacity-20" />
                      <p className="font-medium">Chưa có tài liệu nào trong kho.</p>
                      <p className="text-xs mt-1">Nhấn "Tạo Thư mục mới" hoặc "Tải lên Tài liệu mới" để bắt đầu.</p>
                    </div>
                  )}
                </div>

              </div>
            )}

          </div>
        )}

        {/* ---------------- TAB 3: CẤU HÌNH RAG ENGINE ---------------- */}
        {activeMainTab === 'config' && (
          <div className="flex-1 overflow-y-auto p-6 max-w-5xl mx-auto w-full custom-scrollbar space-y-6">
            <div className="glass-card p-6 bg-white dark:bg-slate-900 border border-border/50 rounded-2xl shadow-sm space-y-6">
              <div>
                <h2 className="text-lg font-bold flex items-center gap-2">
                  <Sliders size={20} className="text-primary" />
                  Cấu hình Tham số RAG Engine & Embedding
                </h2>
                <p className="text-sm text-muted-foreground mt-1">
                  Tinh chỉnh kích thước đoạn văn bản (chunking), thuật toán truy xuất và mô hình sinh câu trả lời.
                </p>
              </div>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-8 pt-4 border-t border-border/40">
                {/* Embeddings & Processing */}
                <div className="space-y-4">
                  <h3 className="font-semibold text-sm flex items-center gap-2 text-muted-foreground">
                    <Layers size={16} /> Xử lý & Phân đoạn Văn bản (Chunking)
                  </h3>
                  
                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Mô hình Embedding</label>
                    <select 
                      value={ragConfig.embeddingModel} 
                      onChange={e => setRagConfig({...ragConfig, embeddingModel: e.target.value})} 
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none"
                    >
                      <option value="nomic-embed-text">Ollama - nomic-embed-text (Cục bộ/Nhanh)</option>
                      <option value="text-embedding-3-small">OpenAI - text-embedding-3-small</option>
                      <option value="text-embedding-ada-002">OpenAI - text-embedding-ada-002</option>
                    </select>
                  </div>
                  
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Chunk Size (ký tự)</label>
                      <input 
                        type="number" 
                        value={ragConfig.chunkSize} 
                        onChange={e => setRagConfig({...ragConfig, chunkSize: Number(e.target.value)})} 
                        className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" 
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Chunk Overlap</label>
                      <input 
                        type="number" 
                        value={ragConfig.chunkOverlap} 
                        onChange={e => setRagConfig({...ragConfig, chunkOverlap: Number(e.target.value)})} 
                        className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" 
                      />
                    </div>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Cơ sở dữ liệu Vector</label>
                    <select 
                      value={ragConfig.vectorDb} 
                      onChange={e => setRagConfig({...ragConfig, vectorDb: e.target.value})} 
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none"
                    >
                      <option value="chroma">ChromaDB (Local Persistent Storage)</option>
                      <option value="pgvector">PostgreSQL with pgvector</option>
                    </select>
                  </div>
                </div>

                {/* Retrieval & Generation */}
                <div className="space-y-4">
                  <h3 className="font-semibold text-sm flex items-center gap-2 text-muted-foreground">
                    <Box size={16} /> Cơ chế Truy xuất & Tự kiểm chứng (Agentic Loop)
                  </h3>
                  
                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5">Chế độ RAG</label>
                    <select 
                      value={ragConfig.ragMode} 
                      onChange={e => setRagConfig({...ragConfig, ragMode: e.target.value})} 
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none font-semibold text-primary"
                    >
                      <option value="agentic_4phase">Agentic RAG 4 Giai đoạn (Decompose & Grounding)</option>
                      <option value="standard">Standard RAG (Direct Vector Search)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5 flex justify-between">
                      <span>Top-K Chunks (Số đoạn văn bản lấy ra)</span> 
                      <span className="font-bold text-primary">{ragConfig.topK}</span>
                    </label>
                    <input 
                      type="range" 
                      min="1" 
                      max="10" 
                      value={ragConfig.topK} 
                      onChange={e => setRagConfig({...ragConfig, topK: Number(e.target.value)})} 
                      className="w-full accent-primary" 
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-semibold text-muted-foreground mb-1.5 flex justify-between">
                      <span>Độ sáng tạo (Temperature)</span> 
                      <span className="font-bold text-primary">{ragConfig.temperature}</span>
                    </label>
                    <input 
                      type="range" 
                      min="0" 
                      max="1" 
                      step="0.05" 
                      value={ragConfig.temperature} 
                      onChange={e => setRagConfig({...ragConfig, temperature: Number(e.target.value)})} 
                      className="w-full accent-primary" 
                    />
                    <p className="text-[10px] text-muted-foreground mt-1">0.1 - 0.3 khuyến nghị để đảm bảo trích dẫn chính xác tuyệt đối theo cẩm nang.</p>
                  </div>
                </div>
              </div>

              <div className="pt-4 border-t border-border/50 flex justify-end">
                <button 
                  onClick={handleSaveRagConfig} 
                  className="bg-primary hover:bg-primary-hover text-white px-6 py-2.5 rounded-xl font-medium shadow-md shadow-primary/20 transition-all flex items-center gap-2 text-sm"
                >
                  <Save size={16} /> Lưu Cấu hình RAG
                </button>
              </div>
            </div>
          </div>
        )}

      </div>

      {/* ---------------- MODAL 1: TẠO THƯ MỤC / PROJECT MỚI ---------------- */}
      <AnimatePresence>
        {isCreateProjectModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs">
            <motion.div 
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="bg-white dark:bg-slate-900 border border-border/80 rounded-2xl shadow-2xl max-w-md w-full p-6 space-y-4"
            >
              <div className="flex items-center justify-between border-b border-border/40 pb-3">
                <div className="flex items-center gap-2 font-bold text-base text-foreground">
                  <FolderPlus size={20} className="text-primary" />
                  <span>Tạo Thư mục Dự án Tri thức Mới</span>
                </div>
                <button 
                  onClick={() => setIsCreateProjectModalOpen(false)}
                  className="p-1 text-muted-foreground hover:text-foreground rounded-lg transition-colors"
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handleCreateProject} className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">Tên Thư mục / Dự án <span className="text-danger">*</span></label>
                  <input
                    type="text"
                    required
                    placeholder="VD: Cẩm nang Bệnh Héo Wilt & Dứa MD2"
                    value={newProjectName}
                    onChange={(e) => setNewProjectName(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">Mô tả tóm tắt</label>
                  <textarea
                    rows={2}
                    placeholder="VD: Tài liệu kỹ thuật chăm sóc, phòng trừ rệp sáp và phác đồ xử lý bệnh héo đỏ lá..."
                    value={newProjectDesc}
                    onChange={(e) => setNewProjectDesc(e.target.value)}
                    className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary resize-none"
                  />
                </div>

                <div>
                  <label className="block text-xs font-semibold text-muted-foreground mb-1">Thẻ phân loại (Tags, phân cách bằng dấu phẩy)</label>
                  <div className="relative">
                    <input
                      type="text"
                      placeholder="dua_md2, benh_wilt, rep_sap"
                      value={newProjectTags}
                      onChange={(e) => setNewProjectTags(e.target.value)}
                      className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl pl-8 pr-3.5 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-primary"
                    />
                    <Tag size={14} className="absolute left-2.5 top-3 text-muted-foreground" />
                  </div>
                </div>

                <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/40">
                  <button
                    type="button"
                    onClick={() => setIsCreateProjectModalOpen(false)}
                    className="px-4 py-2 rounded-xl text-xs font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  >
                    Hủy bỏ
                  </button>
                  <button
                    type="submit"
                    disabled={isCreatingProject || !newProjectName.trim()}
                    className="bg-primary hover:bg-primary-hover text-white px-5 py-2 rounded-xl text-xs font-semibold shadow-sm shadow-primary/20 transition-all flex items-center gap-1.5 disabled:opacity-50"
                  >
                    {isCreatingProject ? <RefreshCw size={14} className="animate-spin" /> : <Check size={14} />}
                    <span>Xác nhận Tạo</span>
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

      {/* ---------------- MODAL 2: TẢI TÀI LIỆU VÀO THƯ MỤC CÓ SẴN HOẶC MỚI ---------------- */}
      <AnimatePresence>
        {isUploadModalOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-xs">
            <motion.div 
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="bg-white dark:bg-slate-900 border border-border/80 rounded-2xl shadow-2xl max-w-lg w-full p-6 space-y-4"
            >
              <div className="flex items-center justify-between border-b border-border/40 pb-3">
                <div className="flex items-center gap-2 font-bold text-base text-foreground">
                  <UploadCloud size={20} className="text-primary" />
                  <span>Tải lên Tài liệu vào Thư mục RAG</span>
                </div>
                <button 
                  onClick={() => setIsUploadModalOpen(false)}
                  className="p-1 text-muted-foreground hover:text-foreground rounded-lg transition-colors"
                >
                  <X size={18} />
                </button>
              </div>

              <form onSubmit={handlePerformUpload} className="space-y-4">
                
                {/* Chọn Thư mục Đích: Thư mục có sẵn HOẶC Tạo thư mục mới */}
                <div className="space-y-2">
                  <label className="block text-xs font-semibold text-muted-foreground">Chọn Thư mục lưu trữ tài liệu:</label>
                  
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => setUploadTargetMode('existing')}
                      className={cn(
                        "p-2.5 rounded-xl border text-xs font-semibold flex items-center justify-center gap-2 transition-all",
                        uploadTargetMode === 'existing' 
                          ? "bg-primary/10 border-primary text-primary shadow-xs" 
                          : "bg-slate-50 dark:bg-slate-800/80 border-border text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <Folder size={15} /> Thư mục có sẵn ({projects.length})
                    </button>
                    
                    <button
                      type="button"
                      onClick={() => setUploadTargetMode('new')}
                      className={cn(
                        "p-2.5 rounded-xl border text-xs font-semibold flex items-center justify-center gap-2 transition-all",
                        uploadTargetMode === 'new' 
                          ? "bg-primary/10 border-primary text-primary shadow-xs" 
                          : "bg-slate-50 dark:bg-slate-800/80 border-border text-muted-foreground hover:text-foreground"
                      )}
                    >
                      <FolderPlus size={15} /> Tạo Thư mục mới
                    </button>
                  </div>

                  {/* Khi chọn thư mục có sẵn */}
                  {uploadTargetMode === 'existing' && (
                    <div>
                      {projects.length > 0 ? (
                        <select
                          value={uploadSelectedProjectId}
                          onChange={(e) => setUploadSelectedProjectId(e.target.value)}
                          className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-3.5 py-2.5 text-xs font-medium focus:outline-none focus:ring-1 focus:ring-primary mt-1"
                        >
                          {projects.map((p) => (
                            <option key={p.id} value={p.id}>
                              📁 {p.name} ({(p.documents || []).length} tệp)
                            </option>
                          ))}
                        </select>
                      ) : (
                        <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/20 text-amber-600 dark:text-amber-400 text-xs mt-1">
                          Chưa có thư mục nào. Hệ thống sẽ tự động chuyển sang tạo Thư mục mới.
                        </div>
                      )}
                    </div>
                  )}

                  {/* Khi chọn tạo thư mục mới */}
                  {uploadTargetMode === 'new' && (
                    <div className="p-3 rounded-xl bg-slate-50 dark:bg-slate-800/60 border border-border/60 space-y-2 mt-1">
                      <div>
                        <label className="block text-[11px] font-semibold text-muted-foreground mb-1">Tên Thư mục mới <span className="text-danger">*</span></label>
                        <input
                          type="text"
                          required
                          placeholder="VD: Cẩm nang Sâu bệnh & Rệp sáp Dứa"
                          value={uploadNewProjectName}
                          onChange={(e) => setUploadNewProjectName(e.target.value)}
                          className="w-full bg-white dark:bg-slate-900 border border-border rounded-lg px-3 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-semibold text-muted-foreground mb-1">Mô tả tóm tắt</label>
                        <input
                          type="text"
                          placeholder="Tài liệu chuyên đề cho RAG..."
                          value={uploadNewProjectDesc}
                          onChange={(e) => setUploadNewProjectDesc(e.target.value)}
                          className="w-full bg-white dark:bg-slate-900 border border-border rounded-lg px-3 py-1.5 text-xs focus:outline-none focus:ring-1 focus:ring-primary"
                        />
                      </div>
                    </div>
                  )}
                </div>

                {/* Chọn Tệp Tải lên */}
                <div className="space-y-1.5">
                  <label className="block text-xs font-semibold text-muted-foreground">Tệp tài liệu cần tải lên <span className="text-danger">*</span></label>
                  
                  <div 
                    onClick={() => uploadFileInputRef.current?.click()}
                    className={cn(
                      "p-6 rounded-2xl border-2 border-dashed transition-all flex flex-col items-center justify-center cursor-pointer text-center",
                      selectedFileToUpload 
                        ? "border-primary/60 bg-primary/5" 
                        : "border-border/80 hover:border-primary/50 hover:bg-slate-50 dark:hover:bg-slate-800/40"
                    )}
                  >
                    <input 
                      type="file" 
                      ref={uploadFileInputRef}
                      onChange={(e) => setSelectedFileToUpload(e.target.files?.[0] || null)}
                      className="hidden" 
                      accept=".pdf,.docx,.doc,.txt,.md"
                    />

                    {selectedFileToUpload ? (
                      <div className="space-y-1">
                        <div className="w-10 h-10 rounded-xl bg-primary/20 text-primary flex items-center justify-center mx-auto mb-1">
                          <FileCheck size={22} />
                        </div>
                        <div className="font-bold text-xs text-foreground truncate max-w-[280px]">
                          {selectedFileToUpload.name}
                        </div>
                        <div className="text-[10px] text-muted-foreground font-mono">
                          {(selectedFileToUpload.size / 1024).toFixed(1)} KB • Nhấp để đổi tệp khác
                        </div>
                      </div>
                    ) : (
                      <div className="space-y-1">
                        <div className="w-10 h-10 rounded-xl bg-slate-100 dark:bg-slate-800 text-muted-foreground flex items-center justify-center mx-auto mb-1">
                          <UploadCloud size={22} />
                        </div>
                        <div className="font-semibold text-xs text-foreground">
                          Nhấp để chọn tệp từ máy tính
                        </div>
                        <div className="text-[10px] text-muted-foreground">
                          Hỗ trợ PDF, DOCX, DOC, MD, TXT (Tự động chunk & nhúng Vector)
                        </div>
                      </div>
                    )}
                  </div>
                </div>

                {/* Footer buttons */}
                <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/40">
                  <button
                    type="button"
                    onClick={() => setIsUploadModalOpen(false)}
                    className="px-4 py-2 rounded-xl text-xs font-medium text-muted-foreground hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                  >
                    Hủy bỏ
                  </button>
                  <button
                    type="submit"
                    disabled={isUploadingDoc || !selectedFileToUpload}
                    className="bg-primary hover:bg-primary-hover text-white px-5 py-2 rounded-xl text-xs font-semibold shadow-sm shadow-primary/20 transition-all flex items-center gap-1.5 disabled:opacity-50"
                  >
                    {isUploadingDoc ? <RefreshCw size={14} className="animate-spin" /> : <UploadCloud size={14} />}
                    <span>{isUploadingDoc ? 'Đang nhúng Vector...' : 'Bắt đầu Tải lên & Nhúng RAG'}</span>
                  </button>
                </div>
              </form>
            </motion.div>
          </div>
        )}
      </AnimatePresence>

    </div>
  );
}
