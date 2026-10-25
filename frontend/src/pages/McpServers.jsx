import React, { useState, useEffect } from 'react';
import { Server, Search, Plus, RefreshCw, Power, CheckCircle2, XCircle, Trash2, Edit, Save, X, Terminal, Globe } from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { motion, AnimatePresence } from 'framer-motion';

export default function McpServers() {
  const [servers, setServers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showModal, setShowModal] = useState(false);
  const [editingServer, setEditingServer] = useState(null);
  const [discovering, setDiscovering] = useState(null);
  
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    transport: 'stdio',
    endpoint_url: '',
    command: 'npx',
    args: [],
    env: []
  });

  const fetchServers = async () => {
    setLoading(true);
    try {
      const res = await api.get('/mcp/servers');
      setServers(res.items || []);
    } catch (error) {
      toast.error(error.message || 'Lỗi khi tải danh sách Servers');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchServers();
  }, []);

  const handleDiscover = async (serverId) => {
    setDiscovering(serverId);
    try {
      const res = await api.post(`/mcp/servers/${serverId}/discover`);
      toast.success(`Đã đồng bộ ${res.data?.length || 0} tools từ server`);
      fetchServers();
    } catch (error) {
      toast.error(error.message || 'Lỗi khi đồng bộ tools');
    } finally {
      setDiscovering(null);
    }
  };

  const toggleServer = async (server) => {
    try {
      const newStatus = !server.enabled;
      await api.patch(`/mcp/servers/${server.id}`, { enabled: newStatus });
      toast.success(`Đã ${newStatus ? 'bật' : 'tắt'} server ${server.name}`);
      setServers(servers.map(s => s.id === server.id ? { ...s, enabled: newStatus } : s));
    } catch (error) {
      toast.error(error.message || 'Lỗi khi cập nhật trạng thái');
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const payload = {
        name: formData.name,
        description: formData.description,
        transport: formData.transport,
      };
      if (formData.transport === 'stdio') {
        payload.command = formData.command;
        payload.args = formData.args.filter(a => a.trim() !== '');
        payload.env = formData.env.reduce((acc, curr) => {
          if (curr.key.trim()) acc[curr.key.trim()] = curr.value;
          return acc;
        }, {});
      } else {
        payload.endpoint_url = formData.endpoint_url;
      }
      if (editingServer) {
        await api.patch(`/mcp/servers/${editingServer.id}`, payload);
        toast.success("Cập nhật thành công");
      } else {
        await api.post('/mcp/servers', payload);
        toast.success("Thêm mới thành công");
      }
      
      setShowModal(false);
      fetchServers();
    } catch (error) {
      toast.error(error.message || 'Có lỗi xảy ra');
    }
  };

  const openAdd = () => {
    setEditingServer(null);
    setFormData({
      name: '', description: '', transport: 'stdio', endpoint_url: '', command: 'npx', args: [], env: []
    });
    setShowModal(true);
  };

  const openEdit = (server) => {
    const envArray = server.env ? Object.entries(server.env).map(([k, v]) => ({key: k, value: v})) : [];
    setFormData({
      name: server.name,
      description: server.description || '',
      transport: server.transport,
      endpoint_url: server.endpoint_url || '',
      command: server.command || 'npx',
      args: server.args || [],
      env: envArray
    });
    setShowModal(true);
  };

  return (
    <div className="space-y-6">
      <div className="flex justify-between items-center">
        <div>
          <h1 className="text-2xl font-bold flex items-center gap-2">
            <Server className="text-primary" /> MCP Servers
          </h1>
          <p className="text-muted-foreground mt-1">Quản lý các kết nối External MCP Servers</p>
        </div>
        <div className="flex gap-2">
          <button onClick={fetchServers} className="btn-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
            <RefreshCw size={16} className={loading ? "motion-safe:animate-spin" : ""} />
          </button>
          <button onClick={openAdd} className="btn-primary flex items-center gap-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
            <Plus size={16} /> Thêm Server
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-6">
        {servers.map(server => (
          <div key={server.id} className="glass-card flex flex-col justify-between">
            <div>
              <div className="flex justify-between items-start mb-4">
                <h3 className="font-bold text-lg">{server.name}</h3>
                <div className={`px-2 py-1 text-xs rounded-full ${server.connection_status === 'CONNECTED' ? 'bg-success/20 text-success' : server.connection_status === 'ERROR' ? 'bg-danger/20 text-danger' : 'bg-slate-200 text-slate-600 dark:bg-slate-700 dark:text-slate-300'}`}>
                  {server.connection_status}
                </div>
              </div>
              <p className="text-sm text-muted-foreground mb-4 line-clamp-2">{server.description}</p>
              
              <div className="text-sm space-y-1 bg-slate-100 dark:bg-slate-800 p-3 rounded mb-4">
                <p><strong>Transport:</strong> <span className="capitalize text-primary">{server.transport}</span></p>
                {server.transport === 'stdio' ? (
                  <p className="truncate"><strong>Command:</strong> {server.command}</p>
                ) : (
                  <p className="truncate"><strong>URL:</strong> {server.endpoint_url}</p>
                )}
                {server.last_error && (
                  <p className="text-danger text-xs mt-2 line-clamp-2">Lỗi: {server.last_error}</p>
                )}
              </div>
            </div>
            
            <div className="flex justify-between items-center pt-4 border-t border-border/50">
              <div className="flex gap-2">
                <button 
                  onClick={() => handleDiscover(server.id)}
                  disabled={discovering === server.id || !server.enabled}
                  className="btn-secondary text-xs px-2 py-1"
                >
                  {discovering === server.id ? <RefreshCw size={12} className="motion-safe:animate-spin" /> : <RefreshCw size={12} />}
                  Đồng bộ
                </button>
                <button onClick={() => openEdit(server)} className="btn-secondary text-xs px-2 py-1"><Edit size={12}/></button>
              </div>
              <button
                onClick={() => toggleServer(server)}
                className={`w-10 h-5 rounded-full relative transition-colors ${server.enabled ? 'bg-success' : 'bg-slate-400'}`}
              >
                <span className={`absolute top-0.5 left-0.5 w-4 h-4 rounded-full bg-white transition-transform ${server.enabled ? 'translate-x-5' : 'translate-x-0'}`}></span>
              </button>
            </div>
          </div>
        ))}
        {servers.length === 0 && !loading && (
          <div className="col-span-full py-12 text-center text-muted-foreground bg-slate-50 dark:bg-slate-900 rounded-lg border border-dashed border-border">
            Chưa có MCP Server nào. Hãy thêm một external server.
          </div>
        )}
      </div>

      <AnimatePresence>
        {showModal && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/60 backdrop-blur-sm">
            <motion.div initial={{ scale: 0.95, y: 20 }} animate={{ scale: 1, y: 0 }} exit={{ scale: 0.95, y: 20 }} className="bg-white dark:bg-slate-900 border border-border shadow-2xl rounded-xl w-full max-w-2xl overflow-hidden flex flex-col max-h-[90vh]">
              
              <div className="flex justify-between items-center p-5 border-b border-border bg-slate-50 dark:bg-slate-800/50">
                <h3 className="text-xl font-bold flex items-center gap-2">
                  <Server className="text-primary" size={20} />
                  {editingServer ? 'Sửa MCP Server' : 'Thêm External MCP Server'}
                </h3>
                <button onClick={() => setShowModal(false)} className="text-muted-foreground hover:text-foreground transition-colors p-1 rounded-md hover:bg-slate-200 dark:hover:bg-slate-700">
                  <X size={20} />
                </button>
              </div>
              
              <div className="p-5 overflow-y-auto custom-scrollbar">
                <form id="mcp-form" onSubmit={handleSubmit} className="space-y-5">
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                    <div>
                      <label className="block text-sm font-medium mb-1.5 text-slate-700 dark:text-slate-300">Tên Server <span className="text-danger">*</span></label>
                      <input type="text" required value={formData.name} onChange={e => setFormData({...formData, name: e.target.value})} className="input-field w-full" placeholder="e.g. weather-mcp" />
                    </div>
                    <div>
                      <label className="block text-sm font-medium mb-1.5 text-slate-700 dark:text-slate-300">Mô tả</label>
                      <input type="text" value={formData.description} onChange={e => setFormData({...formData, description: e.target.value})} className="input-field w-full" placeholder="Mô tả chức năng..." />
                    </div>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-2 text-slate-700 dark:text-slate-300">Giao thức kết nối (Transport)</label>
                    <div className="grid grid-cols-2 gap-3">
                      <button 
                        type="button" 
                        onClick={() => setFormData({...formData, transport: 'stdio'})}
                        className={`flex items-center gap-3 p-3 rounded-lg border text-left transition-colors ${formData.transport === 'stdio' ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border hover:border-primary/50 bg-transparent'}`}
                      >
                        <Terminal size={20} className={formData.transport === 'stdio' ? 'text-primary' : 'text-muted-foreground'} />
                        <div>
                          <p className={`font-medium ${formData.transport === 'stdio' ? 'text-primary' : 'text-foreground'}`}>StdIO</p>
                          <p className="text-xs text-muted-foreground mt-0.5">Thực thi local process (npx, python)</p>
                        </div>
                      </button>
                      
                      <button 
                        type="button" 
                        onClick={() => setFormData({...formData, transport: 'sse'})}
                        className={`flex items-center gap-3 p-3 rounded-lg border text-left transition-colors ${formData.transport === 'sse' ? 'border-primary bg-primary/5 ring-1 ring-primary' : 'border-border hover:border-primary/50 bg-transparent'}`}
                      >
                        <Globe size={20} className={formData.transport === 'sse' ? 'text-primary' : 'text-muted-foreground'} />
                        <div>
                          <p className={`font-medium ${formData.transport === 'sse' ? 'text-primary' : 'text-foreground'}`}>SSE</p>
                          <p className="text-xs text-muted-foreground mt-0.5">Kết nối HTTP (Server-Sent Events)</p>
                        </div>
                      </button>
                    </div>
                  </div>
                  
                  <div className="bg-slate-50 dark:bg-slate-800/30 rounded-lg p-4 border border-border space-y-4">
                    {formData.transport === 'stdio' ? (
                      <>
                        <div>
                          <label className="block text-sm font-medium mb-1.5 text-slate-700 dark:text-slate-300">Command (Executable) <span className="text-danger">*</span></label>
                          <select required value={formData.command} onChange={e => setFormData({...formData, command: e.target.value})} className="input-field w-full md:w-1/2">
                            <option value="npx">npx (Node.js)</option>
                            <option value="python">python (Python)</option>
                            <option value="node">node (Node.js script)</option>
                          </select>
                          <p className="text-xs text-muted-foreground mt-1.5">Hệ thống chỉ cho phép các lệnh trong allowlist vì lý do bảo mật.</p>
                        </div>
                        
                        <div>
                          <div className="flex justify-between items-center mb-1.5">
                            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">Arguments</label>
                            <button type="button" onClick={() => setFormData({...formData, args: [...formData.args, '']})} className="text-xs flex items-center gap-1 text-primary hover:text-primary/80">
                              <Plus size={14} /> Thêm Arg
                            </button>
                          </div>
                          <div className="space-y-2">
                            {formData.args.length === 0 && (
                              <div className="text-sm text-muted-foreground italic py-2">Không có arguments nào.</div>
                            )}
                            {formData.args.map((arg, idx) => (
                              <div key={idx} className="flex gap-2">
                                <input 
                                  type="text" 
                                  value={arg} 
                                  onChange={e => {
                                    const newArgs = [...formData.args];
                                    newArgs[idx] = e.target.value;
                                    setFormData({...formData, args: newArgs});
                                  }} 
                                  className="input-field w-full text-sm font-mono" 
                                  placeholder="e.g. -y, @modelcontextprotocol/server-weather" 
                                />
                                <button type="button" onClick={() => setFormData({...formData, args: formData.args.filter((_, i) => i !== idx)})} className="btn-secondary px-3 text-danger hover:bg-danger/10">
                                  <Trash2 size={16} />
                                </button>
                              </div>
                            ))}
                          </div>
                        </div>
                        
                        <div>
                          <div className="flex justify-between items-center mb-1.5">
                            <label className="block text-sm font-medium text-slate-700 dark:text-slate-300">Environment Variables</label>
                            <button type="button" onClick={() => setFormData({...formData, env: [...formData.env, {key: '', value: ''}]})} className="text-xs flex items-center gap-1 text-primary hover:text-primary/80">
                              <Plus size={14} /> Thêm Env
                            </button>
                          </div>
                          <div className="space-y-2">
                            {formData.env.length === 0 && (
                              <div className="text-sm text-muted-foreground italic py-2">Không có biến môi trường nào.</div>
                            )}
                            {formData.env.map((env, idx) => (
                              <div key={idx} className="flex gap-2">
                                <input 
                                  type="text" 
                                  value={env.key} 
                                  onChange={e => {
                                    const newEnv = [...formData.env];
                                    newEnv[idx].key = e.target.value;
                                    setFormData({...formData, env: newEnv});
                                  }} 
                                  className="input-field w-1/3 font-mono text-sm" 
                                  placeholder="KEY" 
                                />
                                <input 
                                  type="text" 
                                  value={env.value} 
                                  onChange={e => {
                                    const newEnv = [...formData.env];
                                    newEnv[idx].value = e.target.value;
                                    setFormData({...formData, env: newEnv});
                                  }} 
                                  className="input-field w-full font-mono text-sm" 
                                  placeholder="Value" 
                                />
                                <button type="button" onClick={() => setFormData({...formData, env: formData.env.filter((_, i) => i !== idx)})} className="btn-secondary px-3 text-danger hover:bg-danger/10">
                                  <Trash2 size={16} />
                                </button>
                              </div>
                            ))}
                          </div>
                        </div>
                      </>
                    ) : (
                      <div>
                        <label className="block text-sm font-medium mb-1.5 text-slate-700 dark:text-slate-300">Endpoint URL <span className="text-danger">*</span></label>
                        <div className="relative">
                          <Globe className="absolute left-3 top-2.5 text-muted-foreground" size={18} />
                          <input type="url" required value={formData.endpoint_url} onChange={e => setFormData({...formData, endpoint_url: e.target.value})} className="input-field w-full pl-10" placeholder="http://localhost:8080/sse" />
                        </div>
                        <p className="text-xs text-muted-foreground mt-1.5">Lưu ý: URL phải có protocol HTTP/HTTPS. Localhost bị chặn ở chế độ Production.</p>
                      </div>
                    )}
                  </div>
                </form>
              </div>

              <div className="p-5 border-t border-border bg-slate-50 dark:bg-slate-800/50 flex justify-end gap-3">
                <button type="button" onClick={() => setShowModal(false)} className="btn-secondary">Hủy bỏ</button>
                <button type="submit" form="mcp-form" className="btn-primary flex items-center gap-2">
                  <Save size={16} /> {editingServer ? 'Cập nhật' : 'Lưu Server'}
                </button>
              </div>
              
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
