import React, { useState, useEffect } from 'react';
import { Settings, Search, RefreshCw, Power, Server, Shield, CheckCircle2, XCircle } from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { motion, AnimatePresence } from 'framer-motion';

export default function McpTools() {
  const [tools, setTools] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [selectedTool, setSelectedTool] = useState(null);
  
  const fetchTools = async () => {
    setLoading(true);
    try {
      const res = await api.get(`/mcp/tools?page=${page}&page_size=20${search ? `&search=${search}` : ''}`);
      setTools(res.items || []);
      setTotalPages(res.pages || 1);
    } catch (error) {
      toast.error(error.message || 'Lỗi khi tải danh sách MCP Tools');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTools();
  }, [page, search]);

  const toggleTool = async (tool) => {
    try {
      const newStatus = !tool.enabled;
      await api.patch(`/mcp/tools/${tool.id}`, { enabled: newStatus });
      toast.success(`Đã ${newStatus ? 'bật' : 'tắt'} công cụ ${tool.name}`);
      setTools(tools.map(t => t.id === tool.id ? { ...t, enabled: newStatus } : t));
    } catch (error) {
      toast.error(error.message || 'Lỗi khi cập nhật trạng thái');
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground flex items-center gap-2">
            <Server className="text-primary" />
            MCP Tools Management
          </h1>
          <p className="text-muted-foreground mt-1">
            Quản lý các công cụ khả dụng cho Agent (MCP Protocol).
          </p>
        </div>
        <button 
          onClick={fetchTools} 
          className="btn-secondary"
        >
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          Làm mới
        </button>
      </div>

      {/* Toolbar */}
      <div className="glass-card p-4 flex flex-col sm:flex-row gap-4 justify-between items-center">
        <div className="relative w-full sm:w-96">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground w-4 h-4" />
          <input
            type="text"
            placeholder="Tìm kiếm công cụ..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-2 bg-background border border-border/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/20 transition-colors text-sm"
          />
        </div>
        
        <div className="flex items-center gap-2 text-sm text-muted-foreground">
          <div className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-full bg-success"></span>
            Bật ({tools.filter(t => t.enabled).length})
          </div>
          <div className="flex items-center gap-1 ml-3">
            <span className="w-2 h-2 rounded-full bg-slate-300 dark:bg-slate-700"></span>
            Tắt ({tools.filter(t => !t.enabled).length})
          </div>
          <div className="flex items-center gap-1 ml-3 border-l pl-3">
            External ({tools.filter(t => t.source_type === 'EXTERNAL').length})
          </div>
        </div>
      </div>

      {/* Grid */}
      {loading && tools.length === 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 motion-safe:animate-pulse">
          {[1,2,3,4,5,6].map(i => (
            <div key={i} className="glass-card h-40"></div>
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
          {tools.map(tool => (
            <motion.div 
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              key={tool.id} 
              className={`glass-card relative overflow-hidden group transition-shadow transition-colors duration-300 hover:shadow-lg ${!tool.enabled ? 'opacity-70 grayscale-[30%]' : ''}`}
            >
              <div className="absolute top-0 left-0 w-1 h-full bg-gradient-to-b from-primary to-secondary"></div>
              
              <div className="flex justify-between items-start mb-4">
                <div className="flex-1 mr-4">
                  <h3 className="font-bold text-lg text-foreground truncate" title={tool.name}>{tool.name}</h3>
                  <div className="flex items-center gap-2 mt-1 flex-wrap">
                    {tool.requires_confirmation && (
                      <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-warning/10 text-warning border border-warning/20">
                        <Shield size={10} /> Needs Confirm
                      </span>
                    )}
                    <span className={`inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full border ${tool.source_type === 'EXTERNAL' ? 'bg-purple-500/10 text-purple-500 border-purple-500/20' : 'bg-blue-500/10 text-blue-500 border-blue-500/20'}`}>
                      {tool.source_type}
                    </span>
                    {tool.side_effect && (
                      <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-danger/10 text-danger border border-danger/20">
                        Side Effect
                      </span>
                    )}
                    {tool.required_permission && (
                      <span className="inline-flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-500 border border-indigo-500/20">
                        {tool.required_permission}
                      </span>
                    )}
                  </div>
                </div>
                
                <button
                  onClick={() => toggleTool(tool)}
                  className={`w-12 h-6 rounded-full relative transition-colors duration-300 focus:outline-none focus:ring-2 focus:ring-primary/20 ${tool.enabled ? 'bg-success' : 'bg-slate-300 dark:bg-slate-700'}`}
                >
                  <span className={`absolute top-1 left-1 w-4 h-4 rounded-full bg-white transition-transform duration-300 shadow-sm ${tool.enabled ? 'translate-x-6' : 'translate-x-0'}`}></span>
                </button>
              </div>
              
              <p className="text-sm text-muted-foreground line-clamp-3 mb-4 min-h-[60px]">
                {tool.description}
              </p>
              
              <div className="pt-4 border-t border-border/50 flex justify-between items-center">
                <button 
                  onClick={() => setSelectedTool(tool)}
                  className="text-xs font-medium text-primary hover:underline"
                >
                  Xem lược đồ JSON
                </button>
                <div className="text-[10px] text-muted-foreground flex items-center gap-1">
                  {tool.enabled ? <CheckCircle2 size={12} className="text-success" /> : <XCircle size={12} />}
                  {tool.enabled ? 'Sẵn sàng' : 'Vô hiệu hóa'}
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="flex justify-center items-center gap-2 py-4">
          <button 
            disabled={page === 1}
            onClick={() => setPage(p => Math.max(1, p - 1))}
            className="px-3 py-1 rounded bg-slate-100 dark:bg-slate-800 disabled:opacity-50"
          >
            Trước
          </button>
          <span className="text-sm">Trang {page} / {totalPages}</span>
          <button 
            disabled={page === totalPages}
            onClick={() => setPage(p => Math.min(totalPages, p + 1))}
            className="px-3 py-1 rounded bg-slate-100 dark:bg-slate-800 disabled:opacity-50"
          >
            Sau
          </button>
        </div>
      )}

      {/* Schema Modal */}
      <AnimatePresence>
        {selectedTool && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm"
            onClick={() => setSelectedTool(null)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="glass-card w-full max-w-2xl max-h-[80vh] flex flex-col p-0 overflow-hidden"
              onClick={e => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-border/50">
                <h3 className="font-bold text-lg flex items-center gap-2">
                  <Settings className="text-primary w-5 h-5" />
                  {selectedTool.name} Schema
                </h3>
                <button onClick={() => setSelectedTool(null)} className="text-muted-foreground hover:text-foreground">
                  <XCircle size={20} />
                </button>
              </div>
              <div className="p-4 overflow-y-auto bg-slate-950 text-slate-300 text-sm font-mono custom-scrollbar">
                <pre>{JSON.stringify(selectedTool.input_schema, null, 2)}</pre>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
