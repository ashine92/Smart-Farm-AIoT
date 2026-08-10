import React, { useState } from 'react';
import { useLocation, useNavigate, useParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  ArrowLeft, FileText, CheckCircle2, 
  Settings2, Database, Sliders, Save, Layers, Box
} from 'lucide-react';
import toast from 'react-hot-toast';

export default function ProjectDetail() {
  const { id } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  
  // Project detail state
  const [project] = useState(location.state?.project || {
    id: id,
    name: 'Chuyên mục Nông học',
    description: 'Cơ sở tri thức quản lý qua source code /knowledge_base.',
    domain: 'agriculture',
    documents: []
  });
  
  const [activeTab, setActiveTab] = useState('documents'); // documents | config

  // RAG Configuration State
  const [ragConfig, setRagConfig] = useState({
    embeddingModel: 'BAAI/bge-m3',
    chunkSize: 800,
    chunkOverlap: 150,
    topK: 5,
    temperature: 0.7,
    llm: 'gpt-4o',
    ragMode: 'hybrid',
    vectorDb: 'qdrant'
  });

  const saveConfig = () => {
    toast.success("Cấu hình RAG đã được lưu thành công.");
  };

  return (
    <div className="max-w-5xl mx-auto pb-12 space-y-6">
      <button 
        onClick={() => navigate('/knowledge')}
        className="flex items-center gap-2 text-sm font-medium text-muted-foreground hover:text-foreground transition-colors"
      >
        <ArrowLeft size={16} /> Quay lại danh sách
      </button>

      {/* Project Header */}
      <div className="glass-card rounded-2xl p-6 border border-border/50 bg-white dark:bg-slate-900">
        <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-2xl font-bold">{project.name}</h1>
              <span className="text-xs font-medium bg-slate-100 dark:bg-slate-800 text-muted-foreground px-2 py-1 rounded-md">
                {project.domain || 'Nông nghiệp'}
              </span>
            </div>
            <p className="text-muted-foreground">{project.description}</p>
          </div>
          {activeTab === 'documents' && (
            <div className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-primary/10 text-primary text-xs font-semibold">
              <Database size={15} /> Source Code Managed
            </div>
          )}
        </div>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-border">
        <button 
          onClick={() => setActiveTab('documents')}
          className={`flex items-center gap-2 px-6 py-3 font-medium text-sm transition-colors relative ${activeTab === 'documents' ? 'text-primary' : 'text-muted-foreground hover:text-foreground'}`}
        >
          <FileText size={16} /> Tài liệu ({project.documents?.length || 0})
          {activeTab === 'documents' && <motion.div layoutId="tab-indicator" className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />}
        </button>
        <button 
          onClick={() => setActiveTab('config')}
          className={`flex items-center gap-2 px-6 py-3 font-medium text-sm transition-colors relative ${activeTab === 'config' ? 'text-primary' : 'text-muted-foreground hover:text-foreground'}`}
        >
          <Settings2 size={16} /> Cấu hình RAG
          {activeTab === 'config' && <motion.div layoutId="tab-indicator" className="absolute bottom-0 left-0 right-0 h-0.5 bg-primary" />}
        </button>
      </div>

      {/* Tab Content */}
      <AnimatePresence mode="wait">
        {activeTab === 'documents' ? (
          <motion.div key="docs" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}>
            <div className="bg-white dark:bg-slate-900 border border-border/50 rounded-2xl overflow-hidden shadow-sm">
              {(project.documents && project.documents.length > 0) ? (
                <div className="divide-y divide-border/50">
                  {project.documents.map((doc, idx) => (
                    <div key={doc.id || idx} className="flex items-center justify-between p-4 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors">
                      <div className="flex items-center gap-4">
                        <div className="w-10 h-10 rounded-lg bg-blue-500/10 text-blue-500 flex items-center justify-center">
                          <FileText size={20} />
                        </div>
                        <div>
                          <h4 className="font-semibold text-sm mb-0.5">{doc.title}</h4>
                          <div className="flex items-center gap-3 text-xs text-muted-foreground">
                            <span>• {doc.file_path || `knowledge_base/${doc.title}`}</span>
                            <span>•</span>
                            <span className="flex items-center gap-1 text-success">
                              <CheckCircle2 size={12} /> Đã lập chỉ mục Vector RAG
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-12 text-center text-muted-foreground">
                  <FileText size={40} className="mx-auto mb-3 opacity-20" />
                  <p>Chưa có tài liệu nào trong chuyên mục này.</p>
                  <p className="text-xs mt-1">Thêm tệp vào thư mục tương ứng trong <code className="font-mono">knowledge_base/</code> rồi nhấn Đồng bộ.</p>
                </div>
              )}
            </div>
          </motion.div>
        ) : (
          <motion.div key="config" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}>
            <div className="glass-card p-6 bg-white dark:bg-slate-900 border border-border/50 rounded-2xl shadow-sm">
              <h2 className="text-lg font-bold mb-6 flex items-center gap-2"><Sliders size={20} className="text-primary" /> Thông số AI & RAG</h2>
              
              <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
                {/* Embeddings */}
                <div className="space-y-4">
                  <h3 className="font-semibold flex items-center gap-2 text-muted-foreground"><Layers size={16} /> Processing & Embeddings</h3>
                  
                  <div>
                    <label className="block text-sm font-medium mb-1.5">Embedding Model</label>
                    <select value={ragConfig.embeddingModel} onChange={e => setRagConfig({...ragConfig, embeddingModel: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="text-embedding-ada-002">OpenAI - text-embedding-ada-002</option>
                      <option value="text-embedding-3-small">OpenAI - text-embedding-3-small</option>
                      <option value="nomic-embed-text">Ollama - nomic-embed-text</option>
                    </select>
                  </div>
                  
                  <div className="grid grid-cols-2 gap-4">
                    <div>
                      <label className="block text-sm font-medium mb-1.5">Chunk Size</label>
                      <input type="number" value={ragConfig.chunkSize} onChange={e => setRagConfig({...ragConfig, chunkSize: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" />
                    </div>
                    <div>
                      <label className="block text-sm font-medium mb-1.5">Chunk Overlap</label>
                      <input type="number" value={ragConfig.chunkOverlap} onChange={e => setRagConfig({...ragConfig, chunkOverlap: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none" />
                    </div>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5">Vector Database</label>
                    <select value={ragConfig.vectorDb} onChange={e => setRagConfig({...ragConfig, vectorDb: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="qdrant">Qdrant (Hybrid Dense + Sparse BGE-M3)</option>
                      <option value="pgvector">PostgreSQL (pgvector)</option>
                    </select>
                  </div>
                </div>

                {/* Retrieval & Generation */}
                <div className="space-y-4">
                  <h3 className="font-semibold flex items-center gap-2 text-muted-foreground"><Box size={16} /> Retrieval & Generation</h3>
                  
                  <div>
                    <label className="block text-sm font-medium mb-1.5">Retrieval Mode (RAG)</label>
                    <select value={ragConfig.ragMode} onChange={e => setRagConfig({...ragConfig, ragMode: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="standard">Standard (Vector Search Only)</option>
                      <option value="hybrid">Hybrid (Vector + Keyword Search)</option>
                      <option value="graph">Knowledge Graph RAG</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5 flex justify-between">
                      Top-K (Số đoạn văn bản lấy ra) <span>{ragConfig.topK}</span>
                    </label>
                    <input type="range" min="1" max="20" value={ragConfig.topK} onChange={e => setRagConfig({...ragConfig, topK: e.target.value})} className="w-full accent-primary" />
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5">Large Language Model (LLM)</label>
                    <select value={ragConfig.llm} onChange={e => setRagConfig({...ragConfig, llm: e.target.value})} className="w-full bg-slate-50 dark:bg-slate-800 border border-border rounded-xl px-4 py-2.5 text-sm focus:ring-1 focus:ring-primary outline-none">
                      <option value="gpt-4-turbo">GPT-4 Turbo</option>
                      <option value="gpt-4o">GPT-4o</option>
                      <option value="gemini-1.5-pro">Gemini 1.5 Pro</option>
                      <option value="llama-3">Llama 3 8B (Local)</option>
                    </select>
                  </div>

                  <div>
                    <label className="block text-sm font-medium mb-1.5 flex justify-between">
                      Temperature <span>{ragConfig.temperature}</span>
                    </label>
                    <input type="range" min="0" max="1" step="0.1" value={ragConfig.temperature} onChange={e => setRagConfig({...ragConfig, temperature: e.target.value})} className="w-full accent-primary" />
                    <p className="text-[10px] text-muted-foreground mt-1">0 = Chính xác tuyệt đối, 1 = Sáng tạo cao.</p>
                  </div>
                </div>
              </div>

              <div className="pt-6 mt-6 border-t border-border/50 flex justify-end">
                <button onClick={saveConfig} className="bg-primary hover:bg-primary-hover text-white px-6 py-2.5 rounded-xl font-medium shadow-md shadow-primary/20 transition-all flex items-center gap-2">
                  <Save size={18} /> Lưu Cấu hình
                </button>
              </div>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
