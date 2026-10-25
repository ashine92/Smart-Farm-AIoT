import React, { useState, useEffect } from 'react';
import { ListChecks, Search, RefreshCw, Eye, CheckCircle2, XCircle, Clock, AlertCircle } from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { motion, AnimatePresence } from 'framer-motion';

const StatusBadge = ({ status }) => {
  const styles = {
    SUCCESS: "bg-success/10 text-success border-success/20",
    FAILED: "bg-danger/10 text-danger border-danger/20",
    RUNNING: "bg-primary/10 text-primary border-primary/20",
    TIMEOUT: "bg-warning/10 text-warning border-warning/20",
    PENDING: "bg-slate-100 text-slate-500 border-slate-200 dark:bg-slate-800 dark:text-slate-400 dark:border-slate-700"
  };
  
  const icons = {
    SUCCESS: <CheckCircle2 size={14} />,
    FAILED: <XCircle size={14} />,
    RUNNING: <RefreshCw size={14} className="motion-safe:animate-spin" />,
    TIMEOUT: <Clock size={14} />,
    PENDING: <AlertCircle size={14} />
  };

  const style = styles[status] || styles.PENDING;
  const icon = icons[status] || icons.PENDING;

  return (
    <span className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${style}`}>
      {icon}
      {status}
    </span>
  );
};

export default function ToolExecutions() {
  const [executions, setExecutions] = useState([]);
  const [loading, setLoading] = useState(true);
  
  // Filters
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [toolNameFilter, setToolNameFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  
  const [selectedExec, setSelectedExec] = useState(null);

  const fetchExecutions = async () => {
    setLoading(true);
    try {
      let url = `/mcp/executions?page=${page}&page_size=20`;
      if (toolNameFilter) url += `&tool_name=${toolNameFilter}`;
      if (statusFilter) url += `&status=${statusFilter}`;
      
      const res = await api.get(url);
      setExecutions(res.items || []);
      setTotalPages(res.pages || 1);
    } catch (error) {
      toast.error(error.message || 'Lỗi khi tải danh sách executions');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchExecutions();
  }, [page, toolNameFilter, statusFilter]);

  const formatDate = (ts) => {
    if (!ts) return '-';
    return new Date(ts * 1000).toLocaleString('vi-VN');
  };

  return (
    <div className="space-y-6 h-full flex flex-col">
      {/* Header */}
      <div className="flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between shrink-0">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground flex items-center gap-2">
            <ListChecks className="text-primary" />
            Lịch sử Thực thi (Tool Executions)
          </h1>
          <p className="text-muted-foreground mt-1">
            Theo dõi và kiểm toán các công cụ đã được Agent gọi.
          </p>
        </div>
        <button onClick={fetchExecutions} className="btn-secondary">
          <RefreshCw size={16} className={loading ? "animate-spin" : ""} />
          Làm mới
        </button>
      </div>

      {/* Filters */}
      <div className="glass-card p-4 grid grid-cols-1 md:grid-cols-3 gap-4 shrink-0">
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1">Tìm theo tên công cụ</label>
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground w-4 h-4" />
            <input
              type="text"
              placeholder="VD: farm.get_status"
              value={toolNameFilter}
              onChange={(e) => { setToolNameFilter(e.target.value); setPage(1); }}
              className="w-full pl-10 pr-4 py-2 bg-background border border-border/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/20 text-sm"
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-medium text-muted-foreground mb-1">Trạng thái</label>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="w-full px-4 py-2 bg-background border border-border/50 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/20 text-sm appearance-none"
          >
            <option value="">Tất cả trạng thái</option>
            <option value="SUCCESS">SUCCESS</option>
            <option value="FAILED">FAILED</option>
            <option value="TIMEOUT">TIMEOUT</option>
            <option value="RUNNING">RUNNING</option>
            <option value="PENDING">PENDING</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="glass-card flex-1 min-h-[400px] flex flex-col overflow-hidden">
        <div className="overflow-x-auto flex-1 custom-scrollbar">
          <table className="w-full text-left text-sm whitespace-nowrap">
            <thead className="text-xs bg-slate-50 dark:bg-slate-800/50 text-muted-foreground sticky top-0 z-10">
              <tr>
                <th className="px-6 py-4 font-semibold">Thời gian</th>
                <th className="px-6 py-4 font-semibold">Tên công cụ</th>
                <th className="px-6 py-4 font-semibold">Trạng thái</th>
                <th className="px-6 py-4 font-semibold">Thời gian chạy</th>
                <th className="px-6 py-4 font-semibold">Chi tiết</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border/50">
              {loading && executions.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-8 text-center text-muted-foreground">
                    <RefreshCw size={24} className="animate-spin mx-auto mb-2 opacity-50" />
                    Đang tải dữ liệu...
                  </td>
                </tr>
              ) : executions.length === 0 ? (
                <tr>
                  <td colSpan="5" className="px-6 py-8 text-center text-muted-foreground">
                    Không tìm thấy lịch sử thực thi nào.
                  </td>
                </tr>
              ) : (
                executions.map((exec) => (
                  <tr key={exec.id} className="hover:bg-slate-50/50 dark:hover:bg-slate-800/20 transition-colors">
                    <td className="px-6 py-3">{formatDate(exec.started_at)}</td>
                    <td className="px-6 py-3 font-medium font-mono text-xs">{exec.tool_name}</td>
                    <td className="px-6 py-3"><StatusBadge status={exec.status} /></td>
                    <td className="px-6 py-3 text-muted-foreground">{exec.duration_ms ? `${exec.duration_ms}ms` : '-'}</td>
                    <td className="px-6 py-3">
                      <button 
                        onClick={() => setSelectedExec(exec)}
                        className="p-1.5 rounded bg-primary/10 text-primary hover:bg-primary/20 transition-colors"
                        title="Xem chi tiết"
                      >
                        <Eye size={16} />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination inside card */}
        {totalPages > 1 && (
          <div className="flex justify-between items-center px-6 py-4 border-t border-border/50 bg-slate-50/30 dark:bg-slate-800/30 shrink-0">
            <span className="text-sm text-muted-foreground">Trang {page} / {totalPages}</span>
            <div className="flex gap-2">
              <button 
                disabled={page === 1} onClick={() => setPage(p => Math.max(1, p - 1))}
                className="px-3 py-1.5 rounded-lg text-sm font-medium bg-white dark:bg-slate-800 border border-border/50 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                Trước
              </button>
              <button 
                disabled={page === totalPages} onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                className="px-3 py-1.5 rounded-lg text-sm font-medium bg-white dark:bg-slate-800 border border-border/50 hover:bg-slate-50 dark:hover:bg-slate-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                Sau
              </button>
            </div>
          </div>
        )}
      </div>

      {/* Details Modal */}
      <AnimatePresence>
        {selectedExec && (
          <motion.div
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm"
            onClick={() => setSelectedExec(null)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.95, opacity: 0 }}
              className="glass-card w-full max-w-4xl max-h-[90vh] flex flex-col p-0 overflow-hidden"
              onClick={e => e.stopPropagation()}
            >
              <div className="flex items-center justify-between p-4 border-b border-border/50 bg-slate-50 dark:bg-slate-800/50 shrink-0">
                <div className="flex flex-col">
                  <h3 className="font-bold text-lg flex items-center gap-2">
                    Chi tiết Thực thi: <span className="font-mono text-primary">{selectedExec.tool_name}</span>
                  </h3>
                  <span className="text-xs text-muted-foreground font-mono mt-1">ID: {selectedExec.execution_id}</span>
                </div>
                <button onClick={() => setSelectedExec(null)} className="p-1.5 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700 text-muted-foreground transition-colors">
                  <XCircle size={20} />
                </button>
              </div>
              
              <div className="p-6 overflow-y-auto custom-scrollbar space-y-6">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                  <div className="glass-card p-3 bg-slate-50/50 dark:bg-slate-800/20">
                    <div className="text-xs text-muted-foreground mb-1">Trạng thái</div>
                    <StatusBadge status={selectedExec.status} />
                  </div>
                  <div className="glass-card p-3 bg-slate-50/50 dark:bg-slate-800/20">
                    <div className="text-xs text-muted-foreground mb-1">Bắt đầu lúc</div>
                    <div className="text-sm font-medium">{formatDate(selectedExec.started_at)}</div>
                  </div>
                  <div className="glass-card p-3 bg-slate-50/50 dark:bg-slate-800/20">
                    <div className="text-xs text-muted-foreground mb-1">Hoàn thành lúc</div>
                    <div className="text-sm font-medium">{formatDate(selectedExec.completed_at)}</div>
                  </div>
                  <div className="glass-card p-3 bg-slate-50/50 dark:bg-slate-800/20">
                    <div className="text-xs text-muted-foreground mb-1">Thời gian chạy</div>
                    <div className="text-sm font-medium">{selectedExec.duration_ms ? `${selectedExec.duration_ms} ms` : '-'}</div>
                  </div>
                </div>

                <div>
                  <h4 className="text-sm font-bold mb-2 flex items-center gap-2">
                    <span className="w-1.5 h-4 bg-primary rounded-full"></span>
                    Input Data
                  </h4>
                  <div className="bg-slate-950 p-4 rounded-xl overflow-x-auto custom-scrollbar border border-border/50">
                    <pre className="text-xs text-green-400 font-mono">
                      {JSON.stringify(selectedExec.input_data, null, 2)}
                    </pre>
                  </div>
                </div>

                <div>
                  <h4 className="text-sm font-bold mb-2 flex items-center gap-2">
                    <span className="w-1.5 h-4 bg-primary rounded-full"></span>
                    Output Data
                  </h4>
                  <div className="bg-slate-950 p-4 rounded-xl overflow-x-auto custom-scrollbar border border-border/50">
                    <pre className="text-xs text-blue-400 font-mono whitespace-pre-wrap break-words">
                      {JSON.stringify(selectedExec.output_data, null, 2)}
                    </pre>
                  </div>
                </div>

                {selectedExec.error_message && (
                  <div>
                    <h4 className="text-sm font-bold mb-2 flex items-center gap-2 text-danger">
                      <span className="w-1.5 h-4 bg-danger rounded-full"></span>
                      Error Message
                    </h4>
                    <div className="bg-danger/10 text-danger p-4 rounded-xl border border-danger/20 text-sm font-mono whitespace-pre-wrap break-words">
                      {selectedExec.error_message}
                    </div>
                  </div>
                )}
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
