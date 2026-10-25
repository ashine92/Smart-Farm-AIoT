import React, { useState, useEffect } from 'react';
import { TOOL_DOCS } from '../lib/toolDocs';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Info, PlayCircle, Layers, Tag, Filter, Search,
  RefreshCw, CheckCircle2, XCircle, Code, ChevronDown, ChevronUp, Zap
} from 'lucide-react';
import api from '../lib/api';

export default function ToolGuide() {
  const [liveTools, setLiveTools] = useState([]);
  const [loading, setLoading] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState('Tất cả');
  const [searchQuery, setSearchQuery] = useState('');
  const [expandedSchema, setExpandedSchema] = useState({});

  // Fetch registered tools from backend MCP API to ensure live sync
  const fetchLiveTools = async () => {
    setLoading(true);
    try {
      const res = await api.get('/mcp/tools?page=1&page_size=50');
      const items = res?.items || res?.data?.items || [];
      if (Array.isArray(items) && items.length > 0) {
        setLiveTools(items);
      }
    } catch {
      // Fallback silently to static TOOL_DOCS if unauthenticated or offline
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLiveTools();
  }, []);

  // Merge live tools with rich documentation
  const mergedTools = React.useMemo(() => {
    const map = new Map();

    // 1. Seed with static rich documentation
    Object.entries(TOOL_DOCS).forEach(([id, doc]) => {
      // Exclude sub-modules / aliases from main grid so it matches the 19 registered MCP tools exactly
      const isSubModule = doc.category?.includes('Sub-module') || doc.name?.includes('(Sub-module)') || doc.name?.includes('(Alias)');
      if (!isSubModule) {
        map.set(id, {
          id,
          name: doc.name,
          icon: doc.icon || '🛠️',
          category: doc.category || 'Hệ thống',
          description: doc.description,
          usage: doc.usage,
          details: doc.details,
          parameters: doc.parameters,
          examples: doc.examples || [],
          enabled: true,
          liveSynced: false,
        });
      }
    });

    // 2. Overlay live MCP tools from database / API
    if (liveTools && liveTools.length > 0) {
      liveTools.forEach((serverTool) => {
        const id = serverTool.name;
        const existing = map.get(id);

        if (existing) {
          map.set(id, {
            ...existing,
            description: serverTool.description || existing.description,
            enabled: serverTool.enabled !== false,
            liveSynced: true,
            inputSchema: serverTool.input_schema || serverTool.inputSchema,
          });
        } else {
          // Newly added dynamic MCP tool not yet in static catalog
          map.set(id, {
            id,
            name: serverTool.display_name || serverTool.name,
            icon: '⚡',
            category: serverTool.category || 'MCP Dynamic',
            description: serverTool.description || 'Công cụ tích hợp động từ MCP Server.',
            usage: 'Được AI Agent gọi tự động theo nhu cầu người dùng.',
            details: 'Giao thức Model Context Protocol chuẩn hóa.',
            parameters: JSON.stringify(serverTool.input_schema?.properties || {}),
            examples: [],
            enabled: serverTool.enabled !== false,
            liveSynced: true,
            inputSchema: serverTool.input_schema || serverTool.inputSchema,
          });
        }
      });
    }

    return Array.from(map.values());
  }, [liveTools]);

  // Categories list
  const categories = ['Tất cả', ...Array.from(new Set(mergedTools.map((t) => t.category)))];

  // Filtering
  const filteredTools = mergedTools.filter((tool) => {
    const matchesCategory = selectedCategory === 'Tất cả' || tool.category === selectedCategory;
    const q = searchQuery.toLowerCase().trim();
    const matchesSearch =
      !q ||
      tool.name.toLowerCase().includes(q) ||
      tool.id.toLowerCase().includes(q) ||
      tool.description.toLowerCase().includes(q);
    return matchesCategory && matchesSearch;
  });

  const toggleSchema = (id) => {
    setExpandedSchema((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="space-y-6 mt-4">
      {/* Control bar: Search + Category filter + Refresh */}
      <div className="flex flex-col md:flex-row gap-4 items-stretch md:items-center justify-between">
        {/* Search */}
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground w-4 h-4" />
          <input
            type="text"
            placeholder="Tìm kiếm công cụ theo tên, ID, chức năng..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-9 pr-4 py-2 bg-background border border-border/70 rounded-xl text-xs focus:outline-none focus:ring-2 focus:ring-primary/20 transition-colors shadow-sm"
          />
        </div>

        {/* Live Status and Refresh */}
        <div className="flex items-center gap-3">
          <span className="text-xs text-muted-foreground flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
            <span>Đồng bộ: <strong>{mergedTools.length}</strong> công cụ MCP</span>
          </span>
          <button
            onClick={fetchLiveTools}
            disabled={loading}
            className="btn-secondary text-xs px-3 py-1.5 rounded-lg flex items-center gap-1.5 hover:bg-muted transition-colors"
            title="Làm mới trạng thái từ MCP Server"
          >
            <RefreshCw size={13} className={loading ? 'animate-spin text-primary' : ''} />
            Làm mới
          </button>
        </div>
      </div>

      {/* Category filter pills */}
      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1 text-xs font-semibold text-muted-foreground mr-1">
          <Filter size={13} /> Phân loại:
        </div>
        {categories.map((cat) => (
          <button
            key={cat}
            onClick={() => setSelectedCategory(cat)}
            className={`px-3 py-1 rounded-lg text-xs font-medium transition-all ${
              selectedCategory === cat
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'bg-muted/60 hover:bg-muted text-muted-foreground'
            }`}
          >
            {cat}
          </button>
        ))}
      </div>

      {/* Grid of tool cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
        <AnimatePresence>
          {filteredTools.map((tool, index) => (
            <motion.div
              key={tool.id}
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.95 }}
              transition={{ delay: index * 0.03 }}
              className="rounded-2xl p-5 border border-border/70 hover:border-primary/50 transition-all hover:shadow-lg bg-card/80 backdrop-blur-sm flex flex-col justify-between group"
            >
              <div>
                {/* Header: Icon, Name, ID, Category & Status */}
                <div className="flex items-start justify-between gap-3 mb-3">
                  <div className="flex items-center gap-3 min-w-0">
                    <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center text-xl shrink-0 group-hover:scale-105 transition-transform">
                      {tool.icon}
                    </div>
                    <div className="min-w-0">
                      <h4 className="font-bold text-sm text-foreground truncate">{tool.name}</h4>
                      <span className="text-[11px] text-muted-foreground font-mono bg-muted/80 px-2 py-0.5 rounded inline-block mt-0.5 border border-border/40 select-all">
                        {tool.id}
                      </span>
                    </div>
                  </div>

                  {/* Status Badge */}
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <span
                      className={`text-[10px] font-semibold px-2 py-0.5 rounded-full flex items-center gap-1 ${
                        tool.enabled
                          ? 'bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 border border-emerald-500/20'
                          : 'bg-rose-500/10 text-rose-600 dark:text-rose-400 border border-rose-500/20'
                      }`}
                    >
                      {tool.enabled ? <CheckCircle2 size={11} /> : <XCircle size={11} />}
                      {tool.enabled ? 'Sẵn sàng' : 'Tạm tắt'}
                    </span>
                    {tool.category && (
                      <span className="text-[9px] font-medium px-1.5 py-0.5 rounded bg-muted text-muted-foreground border border-border/40">
                        {tool.category}
                      </span>
                    )}
                  </div>
                </div>

                {/* Body: Description, Usage, Technical Details */}
                <div className="space-y-3 text-xs text-foreground mt-4">
                  <div>
                    <div className="flex items-center gap-1 text-muted-foreground font-semibold mb-1">
                      <Info size={13} className="text-blue-500" /> Mô tả chức năng
                    </div>
                    <p className="leading-relaxed text-muted-foreground">{tool.description}</p>
                  </div>

                  {tool.usage && (
                    <div>
                      <div className="flex items-center gap-1 text-muted-foreground font-semibold mb-1">
                        <PlayCircle size={13} className="text-emerald-500" /> Khi nào AI kích hoạt?
                      </div>
                      <p className="leading-relaxed text-muted-foreground">{tool.usage}</p>
                    </div>
                  )}

                  {tool.details && (
                    <div>
                      <div className="flex items-center gap-1 text-muted-foreground font-semibold mb-1">
                        <Layers size={13} className="text-purple-500" /> Thuật toán & Quy trình
                      </div>
                      <p className="leading-relaxed text-muted-foreground">{tool.details}</p>
                    </div>
                  )}

                  {tool.parameters && (
                    <div>
                      <div className="flex items-center gap-1 text-muted-foreground font-semibold mb-1">
                        <Tag size={13} className="text-amber-500" /> Tham số
                      </div>
                      <code className="text-[11px] font-mono text-muted-foreground bg-muted/60 p-1.5 rounded block break-all">
                        {tool.parameters}
                      </code>
                    </div>
                  )}

                  {/* Schema Collapsible */}
                  {tool.inputSchema && (
                    <div className="pt-1">
                      <button
                        onClick={() => toggleSchema(tool.id)}
                        className="text-[11px] font-medium text-primary flex items-center gap-1 hover:underline"
                      >
                        <Code size={12} />
                        {expandedSchema[tool.id] ? 'Thu gọn JSON Schema' : 'Xem JSON Schema chuẩn'}
                        {expandedSchema[tool.id] ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                      </button>
                      {expandedSchema[tool.id] && (
                        <pre className="mt-2 p-2 bg-slate-950 text-slate-200 text-[10px] rounded-lg overflow-x-auto max-h-36 font-mono">
                          {JSON.stringify(tool.inputSchema, null, 2)}
                        </pre>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {/* Sample Queries */}
              {tool.examples && tool.examples.length > 0 && (
                <div className="mt-4 pt-3 border-t border-border/50 text-[11px]">
                  <div className="text-muted-foreground font-semibold mb-1 flex items-center gap-1">
                    <Zap size={11} className="text-primary" /> Câu hỏi mẫu kích hoạt:
                  </div>
                  <div className="space-y-1">
                    {tool.examples.map((ex, i) => (
                      <span
                        key={i}
                        className="block text-muted-foreground italic bg-muted/40 px-2 py-0.5 rounded text-[10.5px]"
                      >
                        &ldquo;{ex}&rdquo;
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {filteredTools.length === 0 && (
        <div className="text-center py-12 text-muted-foreground text-sm">
          Không tìm thấy công cụ nào phù hợp với từ khóa &ldquo;{searchQuery}&rdquo;.
        </div>
      )}
    </div>
  );
}
