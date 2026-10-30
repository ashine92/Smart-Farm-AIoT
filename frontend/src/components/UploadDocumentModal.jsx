import React, { useState, useRef } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { X, Upload, FileText, CheckCircle2, AlertCircle, ChevronDown, ChevronUp } from 'lucide-react';
import toast from 'react-hot-toast';

const DOCUMENT_TYPES = [
  { value: 'TECHNICAL_GUIDELINE', label: 'Hướng dẫn kỹ thuật' },
  { value: 'STANDARD', label: 'Tiêu chuẩn' },
  { value: 'FARMING_GUIDE', label: 'Sổ tay canh tác' },
  { value: 'RESEARCH_PAPER', label: 'Bài báo nghiên cứu' },
  { value: 'SCIENTIFIC_ARTICLE', label: 'Bài viết khoa học' },
  { value: 'BOOK', label: 'Sách' },
  { value: 'LEGAL_DOCUMENT', label: 'Văn bản pháp luật' },
  { value: 'REPORT', label: 'Báo cáo' },
  { value: 'ENTERPRISE_DOCUMENT', label: 'Tài liệu nội bộ' },
  { value: 'OTHER', label: 'Khác' }
];

export default function UploadDocumentModal({ isOpen, onClose, onUpload, isUploading }) {
  const fileInputRef = useRef(null);
  
  const [file, setFile] = useState(null);
  const [showAdvanced, setShowAdvanced] = useState(false);
  
  // Required fields
  const [title, setTitle] = useState('');
  const [author, setAuthor] = useState('');
  const [pubDate, setPubDate] = useState('');
  const [docType, setDocType] = useState('TECHNICAL_GUIDELINE');
  
  // Optional fields
  const [description, setDescription] = useState('');
  const [publisher, setPublisher] = useState('');
  const [docNumber, setDocNumber] = useState('');
  const [version, setVersion] = useState('');
  const [language, setLanguage] = useState('');
  const [sourceUrl, setSourceUrl] = useState('');

  const [errors, setErrors] = useState({});

  if (!isOpen) return null;

  const handleFileSelect = (e) => {
    const selectedFile = e.target.files?.[0];
    if (!selectedFile) return;

    const allowedTypes = ['.pdf', '.docx', '.txt', '.md'];
    const ext = selectedFile.name.substring(selectedFile.name.lastIndexOf('.')).toLowerCase();
    
    if (!allowedTypes.includes(ext)) {
      setErrors(prev => ({ ...prev, file: `Loại file không được hỗ trợ. Cần: ${allowedTypes.join(', ')}` }));
      setFile(null);
      return;
    }

    const maxSizeBytes = 500 * 1024 * 1024;
    if (selectedFile.size > maxSizeBytes) {
      setErrors(prev => ({ ...prev, file: 'Dung lượng tệp vượt quá giới hạn tối đa (500 MB).' }));
      setFile(null);
      return;
    }

    setFile(selectedFile);
    if (!title) {
      setTitle(selectedFile.name.substring(0, selectedFile.name.lastIndexOf('.')));
    }
    setErrors(prev => ({ ...prev, file: null }));
  };

  const validate = () => {
    const newErrors = {};
    if (!title.trim()) newErrors.title = 'Vui lòng nhập tiêu đề tài liệu';
    if (!author.trim()) newErrors.author = 'Vui lòng nhập tác giả hoặc cơ quan ban hành';
    if (!pubDate) newErrors.pubDate = 'Vui lòng chọn ngày xuất bản';
    if (!docType) newErrors.docType = 'Vui lòng chọn loại tài liệu';
    if (!file) newErrors.file = 'Vui lòng chọn tệp tải lên';
    
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!validate()) {
      toast.error('Vui lòng điền đầy đủ các thông tin bắt buộc.');
      return;
    }

    const formData = new FormData();
    formData.append('file', file);
    formData.append('title', title.trim());
    formData.append('author_or_organization', author.trim());
    formData.append('publication_date', pubDate);
    formData.append('document_type', docType);
    
    if (description.trim()) formData.append('description', description.trim());
    if (publisher.trim()) formData.append('publisher', publisher.trim());
    if (docNumber.trim()) formData.append('document_number', docNumber.trim());
    if (version.trim()) formData.append('version', version.trim());
    if (language.trim()) formData.append('language', language.trim());
    if (sourceUrl.trim()) formData.append('source_url', sourceUrl.trim());

    onUpload(formData);
  };

  return (
    <AnimatePresence>
      <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
        <motion.div 
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          className="absolute inset-0 bg-black/60 backdrop-blur-sm"
          onClick={!isUploading ? onClose : undefined}
        />
        
        <motion.div 
          initial={{ opacity: 0, scale: 0.95, y: 20 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.95, y: 20 }}
          className="relative w-full max-w-2xl bg-card border border-blue-500/20 rounded-2xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]"
        >
          {/* Header */}
          <div className="flex items-center justify-between px-6 py-4 border-b border-white/5 bg-white/5">
            <h2 className="text-xl font-semibold text-white flex items-center gap-2">
              <Upload className="w-5 h-5 text-blue-400" />
              Tải lên tài liệu mới
            </h2>
            <button 
              onClick={onClose}
              disabled={isUploading}
              className="p-2 text-slate-400 hover:text-white hover:bg-white/10 rounded-lg transition-colors disabled:opacity-50"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Form Content */}
          <div className="p-6 overflow-y-auto custom-scrollbar">
            <form id="upload-form" onSubmit={handleSubmit} className="space-y-8">
              
              {/* Section 1: Thông tin bắt buộc */}
              <div className="space-y-4">
                <h3 className="text-sm font-medium text-slate-400">Thông tin bắt buộc</h3>
                
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="md:col-span-2 space-y-1">
                    <label className="text-sm font-medium text-slate-300">Tiêu đề tài liệu <span className="text-red-400">*</span></label>
                    <input 
                      type="text" 
                      value={title} 
                      onChange={e => setTitle(e.target.value)}
                      className={`w-full bg-slate-900 border ${errors.title ? 'border-red-500/50' : 'border-white/10'} rounded-xl px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-blue-500/50 focus:ring-1 focus:ring-blue-500/50 transition-colors`}
                      placeholder="VD: Quy trình trồng lúa nước..."
                    />
                    {errors.title && <p className="text-xs text-red-400 mt-1">{errors.title}</p>}
                  </div>

                  <div className="space-y-1">
                    <label className="text-sm font-medium text-slate-300">Tác giả / Cơ quan ban hành <span className="text-red-400">*</span></label>
                    <input 
                      type="text" 
                      value={author} 
                      onChange={e => setAuthor(e.target.value)}
                      className={`w-full bg-slate-900 border ${errors.author ? 'border-red-500/50' : 'border-white/10'} rounded-xl px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-blue-500/50 transition-colors`}
                      placeholder="VD: Bộ Nông nghiệp, Nguyễn Văn A..."
                    />
                    {errors.author && <p className="text-xs text-red-400 mt-1">{errors.author}</p>}
                  </div>

                  <div className="space-y-1">
                    <label className="text-sm font-medium text-slate-300">Ngày xuất bản <span className="text-red-400">*</span></label>
                    <input 
                      type="date" 
                      value={pubDate} 
                      onChange={e => setPubDate(e.target.value)}
                      className={`w-full bg-slate-900 border ${errors.pubDate ? 'border-red-500/50' : 'border-white/10'} rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors color-scheme-dark`}
                      style={{ colorScheme: 'dark' }}
                    />
                    {errors.pubDate && <p className="text-xs text-red-400 mt-1">{errors.pubDate}</p>}
                  </div>

                  <div className="md:col-span-2 space-y-1">
                    <label className="text-sm font-medium text-slate-300">Loại tài liệu <span className="text-red-400">*</span></label>
                    <select 
                      value={docType}
                      onChange={e => setDocType(e.target.value)}
                      className={`w-full bg-slate-900 border ${errors.docType ? 'border-red-500/50' : 'border-white/10'} rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors`}
                    >
                      {DOCUMENT_TYPES.map(t => (
                        <option key={t.value} value={t.value}>{t.label}</option>
                      ))}
                    </select>
                  </div>
                </div>
              </div>

              {/* Section 2: File Upload */}
              <div className="space-y-4">
                <h3 className="text-sm font-medium text-slate-400">Tệp đính kèm <span className="text-red-400">*</span></h3>
                
                <div 
                  onClick={() => !isUploading && fileInputRef.current?.click()}
                  className={`border-2 border-dashed ${errors.file ? 'border-red-500/50 bg-red-500/5' : 'border-slate-700 hover:border-blue-500/50 hover:bg-blue-500/5'} rounded-2xl p-8 text-center cursor-pointer transition-colors flex flex-col items-center justify-center gap-3`}
                >
                  <input 
                    type="file" 
                    ref={fileInputRef}
                    className="hidden"
                    onChange={handleFileSelect}
                    accept=".pdf,.docx,.txt,.md"
                  />
                  
                  {file ? (
                    <div className="flex items-center gap-3 text-blue-400">
                      <FileText className="w-8 h-8" />
                      <div className="text-left">
                        <p className="font-medium">{file.name}</p>
                        <p className="text-xs text-slate-400">{(file.size / 1024 / 1024).toFixed(2)} MB</p>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="w-12 h-12 bg-slate-800 rounded-full flex items-center justify-center">
                        <Upload className="w-6 h-6 text-slate-400" />
                      </div>
                      <div>
                        <p className="text-sm text-slate-300 font-medium">Nhấn để chọn tệp</p>
                        <p className="text-xs text-slate-500 mt-1">Hỗ trợ PDF, DOCX, TXT, MD</p>
                      </div>
                    </>
                  )}
                </div>
                {errors.file && <p className="text-xs text-red-400">{errors.file}</p>}
              </div>

              {/* Section 3: Optional fields */}
              <div className="space-y-4 pt-4 border-t border-white/5">
                <button 
                  type="button"
                  onClick={() => setShowAdvanced(!showAdvanced)}
                  className="flex items-center gap-2 text-sm text-blue-400 hover:text-blue-300 transition-colors"
                >
                  {showAdvanced ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                  {showAdvanced ? 'Ẩn thông tin bổ sung' : 'Nhập thêm thông tin bổ sung (Không bắt buộc)'}
                </button>

                <AnimatePresence>
                  {showAdvanced && (
                    <motion.div 
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      className="overflow-hidden"
                    >
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-4">
                        <div className="md:col-span-2 space-y-1">
                          <label className="text-sm font-medium text-slate-300">Mô tả ngắn</label>
                          <textarea 
                            value={description} 
                            onChange={e => setDescription(e.target.value)}
                            rows={2}
                            className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white placeholder-slate-500 focus:outline-none focus:border-blue-500/50 transition-colors"
                            placeholder="Tóm tắt nội dung chính..."
                          />
                        </div>
                        
                        <div className="space-y-1">
                          <label className="text-sm font-medium text-slate-300">Nhà xuất bản</label>
                          <input type="text" value={publisher} onChange={e => setPublisher(e.target.value)} className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors" />
                        </div>
                        
                        <div className="space-y-1">
                          <label className="text-sm font-medium text-slate-300">Số hiệu tài liệu</label>
                          <input type="text" value={docNumber} onChange={e => setDocNumber(e.target.value)} className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors" />
                        </div>

                        <div className="space-y-1">
                          <label className="text-sm font-medium text-slate-300">Phiên bản</label>
                          <input type="text" value={version} onChange={e => setVersion(e.target.value)} className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors" />
                        </div>

                        <div className="space-y-1">
                          <label className="text-sm font-medium text-slate-300">Ngôn ngữ</label>
                          <input type="text" value={language} onChange={e => setLanguage(e.target.value)} placeholder="VD: vi, en" className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors" />
                        </div>

                        <div className="md:col-span-2 space-y-1">
                          <label className="text-sm font-medium text-slate-300">Nguồn gốc (URL)</label>
                          <input type="url" value={sourceUrl} onChange={e => setSourceUrl(e.target.value)} placeholder="https://..." className="w-full bg-slate-900 border border-white/10 rounded-xl px-4 py-2.5 text-white focus:outline-none focus:border-blue-500/50 transition-colors" />
                        </div>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </form>
          </div>

          {/* Footer Actions */}
          <div className="p-6 border-t border-white/5 bg-slate-950 flex justify-end gap-3">
            <button 
              type="button"
              onClick={onClose}
              disabled={isUploading}
              className="px-5 py-2.5 rounded-xl font-medium text-slate-300 hover:bg-white/5 transition-colors"
            >
              Hủy
            </button>
            <button 
              form="upload-form"
              type="submit"
              disabled={isUploading || !file}
              className="flex items-center gap-2 px-6 py-2.5 rounded-xl font-medium bg-blue-500 text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors shadow-lg shadow-blue-500/20"
            >
              {isUploading ? (
                <>
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full motion-safe:animate-spin" />
                  Đang tải lên…
                </>
              ) : (
                <>
                  <CheckCircle2 className="w-5 h-5" />
                  Xác nhận tải lên
                </>
              )}
            </button>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
