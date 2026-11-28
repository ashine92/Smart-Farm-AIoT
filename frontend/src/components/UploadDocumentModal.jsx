import React, { useState, useRef, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import { 
  X, 
  UploadCloud, 
  FileText, 
  CheckCircle2, 
  AlertCircle, 
  ChevronDown, 
  ChevronUp, 
  Trash2, 
  Loader2,
  Calendar,
  User,
  Tag,
  FileCheck,
  Plus,
  FolderOpen,
  Files,
  Cpu,
  RotateCcw,
  Minimize2,
  Sparkles,
  SlidersHorizontal
} from 'lucide-react';
import toast from 'react-hot-toast';
import api from '../lib/api';

const DOCUMENT_TYPES = [
  { value: 'TECHNICAL_GUIDELINE', label: 'Hướng dẫn kỹ thuật' },
  { value: 'STANDARD', label: 'Tiêu chuẩn (VietGAP, GlobalGAP...)' },
  { value: 'FARMING_GUIDE', label: 'Sổ tay canh tác' },
  { value: 'RESEARCH_PAPER', label: 'Bài báo nghiên cứu' },
  { value: 'SCIENTIFIC_ARTICLE', label: 'Bài viết khoa học' },
  { value: 'BOOK', label: 'Sách & Giáo trình' },
  { value: 'LEGAL_DOCUMENT', label: 'Văn bản pháp luật & Thông tư' },
  { value: 'REPORT', label: 'Báo cáo kỹ thuật' },
  { value: 'ENTERPRISE_DOCUMENT', label: 'Tài liệu nội bộ trang trại' },
  { value: 'OTHER', label: 'Tài liệu khác' }
];

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt', '.md'];
const MAX_FILE_SIZE_MB = 500;
const MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024;
const MAX_CONCURRENT_UPLOADS = 2;

export default function UploadDocumentModal({
  isOpen,
  onClose,
  onUpload,
  onUploadBatch,
  onDocumentUploaded,
  onDocumentStatusUpdated,
  isUploading: externalIsUploading = false,
  projects = null,
  defaultProjectId = '',
  existingDocuments = []
}) {
  const fileInputRef = useRef(null);
  const isMountedRef = useRef(true);

  /**
   * fileItems: Array of
   * {
   *   id: string,
   *   file: File,
   *   title: string,
   *   author: string,
   *   pubDate: string,
   *   docType: string,
   *   description: string,
   *   publisher: string,
   *   docNumber: string,
   *   version: string,
   *   language: string,
   *   sourceUrl: string,
   *   showAdvanced: boolean,
   *   phase: 'idle' | 'waiting' | 'uploading' | 'processing' | 'completed' | 'error',
   *   uploadPercent: number,
   *   uploadedBytes: number,
   *   processingPercent: number,
   *   processingStage: string,
   *   processingLabel: string,
   *   docId: string | null,
   *   errorMessage: string | null,
   * }
   */
  const [fileItems, setFileItems] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isRunningPipeline, setIsRunningPipeline] = useState(false);
  const [isUploadPhaseActive, setIsUploadPhaseActive] = useState(false);

  // Quick template helper to auto-fill metadata across all files in batch
  const [templateAuthor, setTemplateAuthor] = useState('');
  const [templatePubDate, setTemplatePubDate] = useState('');
  const [templateDocType, setTemplateDocType] = useState('TECHNICAL_GUIDELINE');
  const [showQuickTemplate, setShowQuickTemplate] = useState(false);

  // Project selection
  const [selectedProjectId, setSelectedProjectId] = useState(defaultProjectId || '');
  const [errors, setErrors] = useState({});
  const [parserQuota, setParserQuota] = useState(null);

  const isBusyUploading = isUploadPhaseActive || externalIsUploading;

  // Fetch parser quota whenever modal opens
  useEffect(() => {
    if (!isOpen) return;
    const fetchQuota = async () => {
      try {
        const res = await api.get('/knowledge/parser-quota');
        if (isMountedRef.current && res) {
          setParserQuota(res);
        }
      } catch (err) {
        // Ignore transient error
      }
    };
    fetchQuota();
  }, [isOpen]);

  useEffect(() => {
    isMountedRef.current = true;
    return () => {
      isMountedRef.current = false;
    };
  }, []);

  // Reset form when modal opens or closes
  useEffect(() => {
    if (isOpen) {
      setErrors({});
      if (defaultProjectId) {
        setSelectedProjectId(defaultProjectId);
      } else if (projects && projects.length > 0 && !selectedProjectId) {
        setSelectedProjectId(projects[0].id);
      }
    } else {
      setFileItems([]);
      setTemplateAuthor('');
      setTemplatePubDate('');
      setTemplateDocType('TECHNICAL_GUIDELINE');
      setShowQuickTemplate(false);
      setErrors({});
      setIsDragging(false);
      setIsRunningPipeline(false);
      setIsUploadPhaseActive(false);
    }
  }, [isOpen, defaultProjectId, projects]);

  // Poll backend processing status for any fileItems in 'processing' phase
  useEffect(() => {
    if (!isOpen) return;

    const processingItems = fileItems.filter(
      (item) => item.phase === 'processing' && item.docId
    );
    if (processingItems.length === 0) return;

    const timer = setInterval(async () => {
      try {
        const docIds = processingItems.map((item) => item.docId);
        const docs = await api.post('/knowledge/documents/batch-status', {
          document_ids: docIds
        });
        if (!isMountedRef.current || !Array.isArray(docs)) return;

        const docMap = new Map(docs.map((d) => [String(d.id), d]));

        // Notify parent component OUTSIDE the setFileItems state updater to prevent
        // React's "Cannot update a component (ProjectDetail) while rendering (UploadDocumentModal)" warning
        if (onDocumentStatusUpdated) {
          docs.forEach((latestDoc) => {
            if (latestDoc) {
              onDocumentStatusUpdated(latestDoc);
            }
          });
        }

        setFileItems((prev) =>
          prev.map((item) => {
            if (!item.docId || item.phase !== 'processing') return item;
            const latestDoc = docMap.get(String(item.docId));
            if (!latestDoc) return item;

            const embStatus = String(latestDoc.embedding_status || '').toLowerCase();
            const meta = latestDoc.metadata || {};
            const stage = meta.processing_stage || 'EXTRACTING';
            const progress =
              typeof meta.processing_progress === 'number'
                ? meta.processing_progress
                : embStatus === 'completed'
                ? 100
                : 35;
            const label =
              meta.processing_label ||
              (embStatus === 'completed'
                ? 'Hoàn tất xử lý • Đang chờ chuyên gia phê duyệt'
                : 'Đang trích xuất & chuẩn hóa tài liệu...');

            if (embStatus === 'completed') {
              return {
                ...item,
                phase: 'completed',
                processingPercent: 100,
                processingStage: 'READY_FOR_REVIEW',
                processingLabel: 'Hoàn tất trích xuất & chuẩn hóa • Chờ chuyên gia duyệt'
              };
            }

            if (embStatus === 'failed' || stage === 'FAILED') {
              return {
                ...item,
                phase: 'error',
                processingPercent: 100,
                processingStage: 'FAILED',
                errorMessage:
                  latestDoc.error_message ||
                  meta.processing_label ||
                  'Lỗi khi trích xuất nội dung tài liệu.'
              };
            }

            return {
              ...item,
              processingPercent: Math.max(item.processingPercent, progress),
              processingStage: stage,
              processingLabel: label
            };
          })
        );
      } catch (err) {
        // Ignore transient polling errors
      }
    }, 1500);

    return () => clearInterval(timer);
  }, [isOpen, fileItems, onDocumentStatusUpdated]);

  // Escape key to close modal
  useEffect(() => {
    if (!isOpen) return;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && !isBusyUploading) {
        onClose();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [isOpen, isBusyUploading, onClose]);

  if (!isOpen) return null;

  const isMultiMode = fileItems.length > 1;

  const processSelectedFiles = (rawFileList) => {
    if (!rawFileList || rawFileList.length === 0 || isBusyUploading) return;
    const incomingFiles = Array.from(rawFileList);

    const rejectedMessages = [];
    const validNewItems = [];

    incomingFiles.forEach((selectedFile) => {
      const lastDotIdx = selectedFile.name.lastIndexOf('.');
      const ext = lastDotIdx !== -1 ? selectedFile.name.substring(lastDotIdx).toLowerCase() : '';
      const baseName = lastDotIdx !== -1 ? selectedFile.name.substring(0, lastDotIdx) : selectedFile.name;

      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        rejectedMessages.push(`"${selectedFile.name}": Định dạng "${ext || 'không xác định'}" không hỗ trợ.`);
        return;
      }

      if (selectedFile.size > MAX_FILE_SIZE_BYTES) {
        rejectedMessages.push(
          `"${selectedFile.name}": Dung lượng (${(selectedFile.size / 1024 / 1024).toFixed(1)} MB) vượt quá ${MAX_FILE_SIZE_MB} MB.`
        );
        return;
      }

      if (selectedFile.size === 0) {
        rejectedMessages.push(`"${selectedFile.name}": Tệp rỗng (0 B).`);
        return;
      }

      validNewItems.push({
        id: `${selectedFile.name}-${selectedFile.size}-${selectedFile.lastModified}-${Math.random().toString(36).slice(2, 7)}`,
        file: selectedFile,
        title: baseName,
        author: templateAuthor || '',
        pubDate: templatePubDate || '',
        docType: templateDocType || 'TECHNICAL_GUIDELINE',
        description: '',
        publisher: '',
        docNumber: '',
        version: '',
        language: '',
        sourceUrl: '',
        supersedesDocId: '',
        showAdvanced: false,
        phase: 'idle',
        uploadPercent: 0,
        uploadedBytes: 0,
        processingPercent: 0,
        processingStage: 'IDLE',
        processingLabel: 'Sẵn sàng tải lên',
        docId: null,
        errorMessage: null
      });
    });

    if (validNewItems.length > 0) {
      setFileItems((prev) => {
        const existingKeys = new Set(prev.map((item) => `${item.file.name}__${item.file.size}__${item.file.lastModified}`));
        const deduplicated = validNewItems.filter(
          (item) => !existingKeys.has(`${item.file.name}__${item.file.size}__${item.file.lastModified}`)
        );
        const duplicateCount = validNewItems.length - deduplicated.length;
        if (duplicateCount > 0) {
          toast.error(`Đã bỏ qua ${duplicateCount} tệp trùng lặp trong danh sách.`);
        }
        return [...prev, ...deduplicated];
      });

      setErrors((prev) => ({
        ...prev,
        file: rejectedMessages.length > 0 ? rejectedMessages.join(' ') : null
      }));
    } else if (rejectedMessages.length > 0) {
      setErrors((prev) => ({
        ...prev,
        file: rejectedMessages.join(' ')
      }));
    }

    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleFileChange = (e) => {
    processSelectedFiles(e.target.files);
  };

  const handleDragEnter = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isBusyUploading) setIsDragging(true);
  };

  const handleDragOver = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (!isBusyUploading) setIsDragging(true);
  };

  const handleDragLeave = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragging(false);
    if (isBusyUploading) return;
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      processSelectedFiles(e.dataTransfer.files);
    }
  };

  const handleRemoveFileItem = (itemId, e) => {
    e?.stopPropagation();
    if (isBusyUploading) return;
    setFileItems((prev) => {
      const next = prev.filter((item) => item.id !== itemId);
      if (next.length === 0) {
        setIsRunningPipeline(false);
      }
      return next;
    });
  };

  const handleClearAllFiles = (e) => {
    e?.stopPropagation();
    if (isBusyUploading) return;
    setFileItems([]);
    setIsRunningPipeline(false);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleUpdateItemField = (itemId, field, value) => {
    setFileItems((prev) =>
      prev.map((item) => (item.id === itemId ? { ...item, [field]: value } : item))
    );
  };

  // Quick apply template to all current files
  const handleApplyTemplateToAll = () => {
    if (!templateAuthor.trim() && !templatePubDate && !templateDocType) {
      toast.error('Vui lòng nhập ít nhất Tác giả hoặc Ngày hoặc Loại tài liệu để áp dụng.');
      return;
    }
    setFileItems((prev) =>
      prev.map((item) => ({
        ...item,
        author: templateAuthor.trim() ? templateAuthor.trim() : item.author,
        pubDate: templatePubDate ? templatePubDate : item.pubDate,
        docType: templateDocType ? templateDocType : item.docType
      }))
    );
    toast.success(`Đã áp dụng thông tin mẫu cho tất cả ${fileItems.length} tài liệu!`);
  };

  const validate = () => {
    const newErrors = {};
    const targetPid = selectedProjectId || defaultProjectId;
    if (projects && projects.length > 0 && !targetPid) {
      newErrors.project = 'Vui lòng chọn thư mục lưu trữ';
    }
    if (fileItems.length === 0) {
      newErrors.file = 'Vui lòng chọn hoặc kéo thả ít nhất một tệp tải lên';
      setErrors(newErrors);
      return false;
    }

    const invalidItems = [];
    fileItems.forEach((item, idx) => {
      const missing = [];
      if (!item.title?.trim()) missing.push('Tiêu đề');
      if (!item.author?.trim()) missing.push('Tác giả');
      if (!item.pubDate) missing.push('Ngày xuất bản');
      if (!item.docType) missing.push('Loại tài liệu');
      if (missing.length > 0) {
        invalidItems.push(`Tệp #${idx + 1} ("${item.file.name}") thiếu: ${missing.join(', ')}`);
      }
    });

    if (invalidItems.length > 0) {
      newErrors.items = invalidItems;
      setErrors(newErrors);
      toast.error(
        `Vui lòng nhập đầy đủ Tác giả, Ngày xuất bản và Loại tài liệu cho từng tệp:\n${invalidItems.slice(0, 3).join('\n')}${
          invalidItems.length > 3 ? `\n...và ${invalidItems.length - 3} tệp khác` : ''
        }`,
        { duration: 5000 }
      );
      return false;
    }

    setErrors({});
    return true;
  };

  // Upload a single file item with its own individual metadata and live onUploadProgress
  const uploadSingleFileItem = async (item, targetPid) => {
    setFileItems((prev) =>
      prev.map((f) =>
        f.id === item.id
          ? {
              ...f,
              phase: 'uploading',
              uploadPercent: 1,
              uploadedBytes: 0,
              errorMessage: null
            }
          : f
      )
    );

    const formData = new FormData();
    formData.append('file', item.file);
    formData.append('title', item.title.trim());
    formData.append('author_or_organization', item.author.trim());
    formData.append('publication_date', item.pubDate);
    formData.append('document_type', item.docType);

    if (item.description?.trim()) formData.append('description', item.description.trim());
    if (item.publisher?.trim()) formData.append('publisher', item.publisher.trim());
    if (item.docNumber?.trim()) formData.append('document_number', item.docNumber.trim());
    if (item.version?.trim()) formData.append('version', item.version.trim());
    if (item.language?.trim()) formData.append('language', item.language.trim());
    if (item.sourceUrl?.trim()) formData.append('source_url', item.sourceUrl.trim());
    if (item.supersedesDocId?.trim()) formData.append('supersedes_document_id', item.supersedesDocId.trim());

    try {
      const createdDoc = await api.post(
        `/knowledge/projects/${targetPid}/documents`,
        formData,
        {
          headers: { 'Content-Type': 'multipart/form-data' },
          onUploadProgress: (progressEvent) => {
            if (!isMountedRef.current) return;
            const total = progressEvent.total || item.file.size || 1;
            const loaded = progressEvent.loaded || 0;
            const percent = Math.min(99, Math.max(1, Math.round((loaded * 100) / total)));
            setFileItems((prev) =>
              prev.map((f) =>
                f.id === item.id && f.phase === 'uploading'
                  ? {
                      ...f,
                      uploadPercent: percent,
                      uploadedBytes: loaded
                    }
                  : f
              )
            );
          }
        }
      );

      if (!isMountedRef.current) return { ok: true, doc: createdDoc };

      if (onDocumentUploaded) {
        onDocumentUploaded(createdDoc, targetPid);
      }

      const meta = createdDoc?.metadata || {};
      setFileItems((prev) =>
        prev.map((f) =>
          f.id === item.id
            ? {
                ...f,
                phase: 'processing',
                uploadPercent: 100,
                uploadedBytes: item.file.size,
                docId: createdDoc.id,
                processingPercent: meta.processing_progress || 15,
                processingStage: meta.processing_stage || 'QUEUED',
                processingLabel:
                  meta.processing_label ||
                  'Đã tải lên máy chủ • Đang trích xuất văn bản & chuẩn hóa...'
              }
            : f
        )
      );

      return { ok: true, doc: createdDoc };
    } catch (err) {
      if (!isMountedRef.current) return { ok: false, error: err };
      const errMsg = err?.response?.data?.detail || err?.message || 'Lỗi tải tệp lên máy chủ.';
      setFileItems((prev) =>
        prev.map((f) =>
          f.id === item.id
            ? {
                ...f,
                phase: 'error',
                errorMessage: errMsg
              }
            : f
        )
      );
      return { ok: false, error: errMsg };
    }
  };

  // Run controlled concurrency queue for all idle/error items
  const runUploadQueue = async (itemsToRun) => {
    const targetPid = selectedProjectId || defaultProjectId;
    if (!targetPid) {
      toast.error('Không xác định được thư mục lưu trữ.');
      return;
    }

    setIsRunningPipeline(true);
    setIsUploadPhaseActive(true);

    const targetIds = new Set(itemsToRun.map((i) => i.id));
    setFileItems((prev) =>
      prev.map((f) =>
        targetIds.has(f.id)
          ? {
              ...f,
              phase: 'waiting',
              uploadPercent: 0,
              uploadedBytes: 0,
              processingPercent: 0,
              errorMessage: null
            }
          : f
      )
    );

    const queue = [...itemsToRun];
    let successCount = 0;
    let failCount = 0;

    const worker = async () => {
      while (queue.length > 0) {
        const nextItem = queue.shift();
        if (!nextItem || !isMountedRef.current) break;
        const result = await uploadSingleFileItem(nextItem, targetPid);
        if (result.ok) {
          successCount += 1;
        } else {
          failCount += 1;
        }
      }
    };

    const workers = Array.from(
      { length: Math.min(MAX_CONCURRENT_UPLOADS, itemsToRun.length) },
      () => worker()
    );
    await Promise.all(workers);

    if (!isMountedRef.current) return;
    setIsUploadPhaseActive(false);

    if (successCount > 0 && failCount === 0) {
      toast.success(
        `Đã tải lên máy chủ ${successCount} tài liệu! Hệ thống đang trích xuất & chuẩn hóa nội dung.`
      );
    } else if (successCount > 0 && failCount > 0) {
      toast.error(
        `Đã tải lên ${successCount} tệp thành công, ${failCount} tệp gặp lỗi (xem chi tiết trên từng tệp).`
      );
    } else if (failCount > 0) {
      toast.error(`Không thể tải lên ${failCount} tệp. Vui lòng kiểm tra thông báo lỗi.`);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isBusyUploading) return;

    if (!validate()) return;

    const pendingItems = fileItems.filter(
      (item) => item.phase === 'idle' || item.phase === 'error'
    );
    if (pendingItems.length === 0) return;

    // Direct per-file queue with live progress (Recommended)
    if (onDocumentUploaded || defaultProjectId || selectedProjectId) {
      await runUploadQueue(pendingItems);
      return;
    }

    // Legacy fallback for batch handler with metadata_list
    if (fileItems.length > 1 && onUploadBatch) {
      const batchFormData = new FormData();
      const metadataList = fileItems.map((item) => ({
        title: item.title.trim(),
        author_or_organization: item.author.trim(),
        publication_date: item.pubDate,
        document_type: item.docType,
        description: item.description?.trim() || null,
        publisher: item.publisher?.trim() || null,
        document_number: item.docNumber?.trim() || null,
        version: item.version?.trim() || null,
        language: item.language?.trim() || null,
        source_url: item.sourceUrl?.trim() || null,
        supersedes_document_id: item.supersedesDocId?.trim() || null
      }));
      fileItems.forEach((item) => batchFormData.append('files', item.file));
      batchFormData.append('metadata_list', JSON.stringify(metadataList));
      onUploadBatch(batchFormData, selectedProjectId);
    } else if (onUpload) {
      const single = fileItems[0];
      const formData = new FormData();
      formData.append('file', single.file);
      formData.append('title', single.title.trim());
      formData.append('author_or_organization', single.author.trim());
      formData.append('publication_date', single.pubDate);
      formData.append('document_type', single.docType);
      if (single.description?.trim()) formData.append('description', single.description.trim());
      if (single.publisher?.trim()) formData.append('publisher', single.publisher.trim());
      if (single.docNumber?.trim()) formData.append('document_number', single.docNumber.trim());
      if (single.version?.trim()) formData.append('version', single.version.trim());
      if (single.language?.trim()) formData.append('language', single.language.trim());
      if (single.sourceUrl?.trim()) formData.append('source_url', single.sourceUrl.trim());
      onUpload(formData, selectedProjectId);
    }
  };

  const handleRetryFailedItem = async (item) => {
    if (isBusyUploading) return;
    await runUploadQueue([item]);
  };

  const formatFileSize = (bytes) => {
    if (!bytes) return '0 B';
    const mb = bytes / (1024 * 1024);
    if (mb >= 1) return `${mb.toFixed(2)} MB`;
    const kb = bytes / 1024;
    return `${kb.toFixed(1)} KB`;
  };

  // Overall statistics
  const totalBytes = fileItems.reduce((acc, item) => acc + (item.file?.size || 0), 0);
  const completedCount = fileItems.filter((i) => i.phase === 'completed').length;
  const processingCount = fileItems.filter((i) => i.phase === 'processing').length;
  const uploadingCount = fileItems.filter((i) => i.phase === 'uploading').length;
  const waitingCount = fileItems.filter((i) => i.phase === 'waiting').length;
  const errorCount = fileItems.filter((i) => i.phase === 'error').length;

  const getCombinedFileProgress = (item) => {
    if (item.phase === 'idle' || item.phase === 'waiting') return 0;
    if (item.phase === 'uploading') {
      return Math.round((item.uploadPercent || 0) * 0.45);
    }
    if (item.phase === 'processing') {
      return Math.min(99, 45 + Math.round((item.processingPercent || 10) * 0.55));
    }
    if (item.phase === 'completed') return 100;
    if (item.phase === 'error') return 100;
    return 0;
  };

  const overallPercent =
    fileItems.length > 0
      ? Math.round(
          fileItems.reduce((acc, item) => acc + getCombinedFileProgress(item), 0) /
            fileItems.length
        )
      : 0;

  const isAllFinished =
    isRunningPipeline &&
    fileItems.length > 0 &&
    fileItems.every((i) => i.phase === 'completed' || i.phase === 'error');

  const isAllUploadedToServer =
    isRunningPipeline &&
    !isUploadPhaseActive &&
    fileItems.some((i) => i.phase === 'processing' || i.phase === 'completed');

  return (
    <AnimatePresence>
      <div 
        className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5"
        role="dialog"
        aria-modal="true"
        aria-labelledby="upload-modal-title"
      >
        {/* Backdrop */}
        <motion.div 
          initial={{ opacity: 0 }} 
          animate={{ opacity: 1 }} 
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="absolute inset-0 bg-black/60 dark:bg-black/75 backdrop-blur-xs"
          onClick={!isBusyUploading ? onClose : undefined}
        />
        
        {/* Modal Window Container */}
        <motion.div 
          initial={{ opacity: 0, scale: 0.96, y: 16 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.96, y: 16 }}
          transition={{ duration: 0.25, ease: [0.16, 1, 0.3, 1] }}
          className="relative w-full max-w-3xl lg:max-w-4xl bg-card text-card-foreground border border-border rounded-2xl sm:rounded-3xl shadow-2xl overflow-hidden flex flex-col max-h-[92dvh] z-10"
        >
          {/* Header (Fixed) */}
          <div className="flex items-center justify-between px-6 py-4 sm:py-5 border-b border-border bg-muted/30 shrink-0">
            <div className="flex items-center gap-3 min-w-0">
              <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center shrink-0">
                <UploadCloud className="w-5 h-5 text-primary" />
              </div>
              <div className="min-w-0">
                <h2 id="upload-modal-title" className="text-lg sm:text-xl font-bold text-foreground truncate flex items-center gap-2">
                  <span>Tải tài liệu lên</span>
                  {fileItems.length > 1 && (
                    <span className="text-xs px-2.5 py-0.5 rounded-full bg-primary/15 text-primary font-semibold">
                      {fileItems.length} tệp
                    </span>
                  )}
                </h2>
                <p className="text-xs sm:text-sm text-muted-foreground truncate">
                  Thiết lập riêng Tác giả, Ngày xuất bản & Loại tài liệu cho từng tài liệu
                </p>
              </div>
            </div>
            
            <button 
              type="button"
              onClick={onClose}
              disabled={isBusyUploading}
              aria-label="Đóng cửa sổ"
              className="p-2 text-muted-foreground hover:text-foreground hover:bg-muted rounded-xl transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            >
              <X className="w-5 h-5" />
            </button>
          </div>

          {/* Scrollable Body */}
          <div className="flex-1 overflow-y-auto p-5 sm:p-7 space-y-6 custom-scrollbar">
            <form id="upload-doc-form" onSubmit={handleSubmit} className="space-y-6">
              
              {/* Overall Batch Progress Banner (Visible once upload starts) */}
              {isRunningPipeline && fileItems.length > 0 && (
                <div className="p-4 rounded-2xl bg-slate-50 dark:bg-slate-800/60 border border-border space-y-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2">
                      {!isAllFinished ? (
                        <Loader2 className="w-4 h-4 text-primary animate-spin shrink-0" />
                      ) : errorCount > 0 && completedCount === 0 ? (
                        <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
                      ) : (
                        <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
                      )}
                      <span className="text-xs sm:text-sm font-bold text-foreground">
                        {isUploadPhaseActive
                          ? `Đang tải tệp lên máy chủ (${uploadingCount + processingCount + completedCount}/${fileItems.length})...`
                          : !isAllFinished
                          ? `Đã tải lên xong • Đang trích xuất & chuẩn hóa (${completedCount}/${fileItems.length} hoàn tất)...`
                          : `Hoàn tất quy trình nạp tài liệu (${completedCount}/${fileItems.length} thành công)`}
                      </span>
                    </div>
                    <span className="text-xs font-bold font-mono text-primary bg-primary/10 px-2.5 py-0.5 rounded-full">
                      Tổng tiến độ: {overallPercent}%
                    </span>
                  </div>

                  {/* Overall Progress Bar */}
                  <div className="w-full h-2.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${overallPercent}%` }}
                      transition={{ duration: 0.3 }}
                      className={`h-full rounded-full ${
                        isAllFinished && errorCount === 0
                          ? 'bg-emerald-500'
                          : isAllFinished && completedCount === 0
                          ? 'bg-rose-500'
                          : 'bg-gradient-to-r from-primary via-blue-500 to-indigo-500'
                      }`}
                    />
                  </div>

                  {/* Status Counters Breakdown */}
                  <div className="flex items-center gap-3 text-[11px] text-muted-foreground flex-wrap">
                    {uploadingCount > 0 && (
                      <span className="inline-flex items-center gap-1 text-blue-600 dark:text-blue-400 font-semibold">
                        <span className="w-2 h-2 rounded-full bg-blue-500 animate-ping" />
                        Đang tải lên: {uploadingCount}
                      </span>
                    )}
                    {waitingCount > 0 && (
                      <span className="inline-flex items-center gap-1 text-slate-500 font-medium">
                        • Chờ lượt tải: {waitingCount}
                      </span>
                    )}
                    {processingCount > 0 && (
                      <span className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 font-semibold">
                        <Cpu size={12} className="animate-pulse" />
                        Đang trích xuất & chuẩn hóa: {processingCount}
                      </span>
                    )}
                    {completedCount > 0 && (
                      <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-semibold">
                        <CheckCircle2 size={12} />
                        Hoàn tất: {completedCount}
                      </span>
                    )}
                    {errorCount > 0 && (
                      <span className="inline-flex items-center gap-1 text-rose-500 font-semibold">
                        <AlertCircle size={12} />
                        Lỗi: {errorCount}
                      </span>
                    )}
                  </div>
                </div>
              )}

              {/* Optional Project Picker when opened from main KnowledgeBase page */}
              {projects && projects.length > 0 && (
                <div className="space-y-1.5">
                  <label
                    htmlFor="doc-project-select"
                    className="text-xs sm:text-sm font-semibold text-foreground flex items-center gap-1.5"
                  >
                    <FolderOpen className="w-4 h-4 text-muted-foreground" />
                    Thư mục lưu trữ <span className="text-rose-500 font-bold">*</span>
                  </label>
                  <div className="relative">
                    <select
                      id="doc-project-select"
                      value={selectedProjectId}
                      onChange={(e) => {
                        setSelectedProjectId(e.target.value);
                        if (errors.project) setErrors((prev) => ({ ...prev, project: null }));
                      }}
                      disabled={isRunningPipeline}
                      className={`w-full h-11 pl-3.5 sm:pl-4 pr-10 rounded-xl bg-background border ${
                        errors.project ? 'border-rose-500 ring-1 ring-rose-500/20' : 'border-border hover:border-slate-400 dark:hover:border-slate-600'
                      } text-foreground text-sm focus:outline-none focus:ring-2 focus:ring-primary/20 focus:border-primary transition-all appearance-none cursor-pointer disabled:opacity-60`}
                    >
                      {projects.map((p) => (
                        <option key={p.id} value={p.id} className="bg-card text-foreground py-1">
                          {p.name}
                        </option>
                      ))}
                    </select>
                    <div className="pointer-events-none absolute inset-y-0 right-0 flex items-center px-3 text-muted-foreground">
                      <ChevronDown className="w-4 h-4" />
                    </div>
                  </div>
                  {errors.project && (
                    <p className="text-xs text-rose-500 flex items-center gap-1 mt-1 font-medium">
                      <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                      {errors.project}
                    </p>
                  )}
                </div>
              )}

              {/* LlamaParse AI Parser Daily Quota Indicator */}
              {parserQuota && (
                <div className="p-3.5 rounded-2xl bg-gradient-to-r from-emerald-500/10 via-teal-500/10 to-indigo-500/10 border border-emerald-500/20 text-xs space-y-2">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <div className="flex items-center gap-2.5">
                      <div className="w-7 h-7 rounded-lg bg-emerald-500/20 text-emerald-600 dark:text-emerald-400 flex items-center justify-center shrink-0">
                        <Sparkles size={14} />
                      </div>
                      <div>
                        <div className="flex items-center gap-1.5 font-semibold text-foreground">
                          <span>Hạn mức AI Cloud Parser</span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 font-bold uppercase tracking-wider">
                            {parserQuota.tier_description || '10.000 credits/tháng'}
                          </span>
                        </div>
                        <p className="text-[11px] text-muted-foreground">
                          Còn lại <strong className="text-foreground">{(parserQuota.remaining_credits || parserQuota.remaining_today)?.toLocaleString()}</strong> / {(parserQuota.monthly_credits_limit || parserQuota.daily_limit)?.toLocaleString()} credits ({parserQuota.reset_time_utc || 'Reset ngày 22 hàng tháng'})
                        </p>
                      </div>
                    </div>
                    <div className="text-right">
                      <span className={`text-xs font-bold ${
                        (parserQuota.estimated_pages_remaining || 0) <= 50 ? 'text-rose-500' :
                        (parserQuota.estimated_pages_remaining || 0) <= 200 ? 'text-amber-500' :
                        'text-emerald-600 dark:text-emerald-400'
                      }`}>
                        ~{(parserQuota.estimated_pages_remaining || Math.floor((parserQuota.remaining_today || 0) / 3))?.toLocaleString()} trang khả dụng
                      </span>
                      <p className="text-[10px] text-muted-foreground">
                        {parserQuota.tier || 'cost_effective (3 credits/trang)'}
                      </p>
                    </div>
                  </div>

                  {/* Progress Bar */}
                  <div className="w-full bg-slate-200 dark:bg-slate-700/60 h-2 rounded-full overflow-hidden">
                    <div
                      className={`h-full rounded-full transition-all duration-500 ${
                        parserQuota.percent_used >= 90
                          ? 'bg-rose-500'
                          : parserQuota.percent_used >= 70
                          ? 'bg-amber-500'
                          : 'bg-emerald-500'
                      }`}
                      style={{ width: `${Math.min(100, Math.max(parserQuota.percent_used, 1))}%` }}
                    />
                  </div>

                  <div className="flex items-center justify-between text-[10px] text-muted-foreground pt-0.5">
                    <span>Đã dùng: {parserQuota.used_credits || parserQuota.used_today || 0} credits ({parserQuota.used_pages || 0} trang • {parserQuota.percent_used}%)</span>
                    <span className="text-slate-500">
                      Tự động chuyển về bộ bóc tách cục bộ nếu hết hạn mức
                    </span>
                  </div>
                </div>
              )}

              {/* Drag & Drop Upload Picker Header */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <label className="text-xs sm:text-sm font-semibold text-foreground flex items-center gap-1.5">
                    <FileCheck className="w-4 h-4 text-muted-foreground" />
                    <span>Tệp đính kèm</span>
                    {fileItems.length > 0 && (
                      <span className="text-xs font-normal text-muted-foreground ml-1">
                        ({fileItems.length} tệp • {formatFileSize(totalBytes)})
                      </span>
                    )}
                  </label>
                  <div className="flex items-center gap-2">
                    {!isRunningPipeline && fileItems.length > 0 && (
                      <>
                        <button
                          type="button"
                          onClick={() => !isBusyUploading && fileInputRef.current?.click()}
                          disabled={isBusyUploading}
                          className="text-xs font-semibold text-primary hover:text-primary-hover bg-primary/10 hover:bg-primary/15 px-2.5 py-1 rounded-lg transition-colors flex items-center gap-1 disabled:opacity-50"
                        >
                          <Plus size={13} /> Thêm tệp
                        </button>
                        <button
                          type="button"
                          onClick={handleClearAllFiles}
                          disabled={isBusyUploading}
                          className="text-xs font-medium text-rose-500 hover:bg-rose-500/10 px-2 py-1 rounded-lg transition-colors disabled:opacity-50"
                        >
                          Xóa tất cả
                        </button>
                      </>
                    )}
                    <span className="text-[11px] font-normal text-muted-foreground">
                      Tối đa {MAX_FILE_SIZE_MB} MB / tệp
                    </span>
                  </div>
                </div>
                
                <input 
                  type="file" 
                  ref={fileInputRef}
                  className="hidden"
                  onChange={handleFileChange}
                  accept=".pdf,.docx,.txt,.md"
                  multiple
                  disabled={isBusyUploading}
                />

                {/* Drag & Drop Zone */}
                {!isRunningPipeline && (
                  <div 
                    onClick={() => !isBusyUploading && fileInputRef.current?.click()}
                    onDragEnter={handleDragEnter}
                    onDragOver={handleDragOver}
                    onDragLeave={handleDragLeave}
                    onDrop={handleDrop}
                    tabIndex={0}
                    role="button"
                    aria-label="Khu vực tải lên tệp: bấm hoặc kéo thả một hoặc nhiều tệp vào đây"
                    onKeyDown={(e) => {
                      if ((e.key === 'Enter' || e.key === ' ') && !isBusyUploading) {
                        fileInputRef.current?.click();
                      }
                    }}
                    className={`relative border-2 border-dashed rounded-2xl ${
                      fileItems.length > 0 ? 'p-3.5 sm:p-4' : 'p-6 sm:p-8'
                    } text-center cursor-pointer transition-all duration-200 flex flex-col items-center justify-center gap-2.5 focus:outline-none focus:ring-2 focus:ring-primary/20 ${
                      isDragging
                        ? 'border-primary bg-primary/10 ring-4 ring-primary/10 scale-[0.99]'
                        : errors.file && fileItems.length === 0
                        ? 'border-rose-500/70 bg-rose-500/5 hover:bg-rose-500/10'
                        : 'border-border/80 bg-muted/20 hover:border-primary/60 hover:bg-primary/[0.02]'
                    } ${isBusyUploading ? 'opacity-60 cursor-not-allowed' : ''}`}
                  >
                    <div className={`${fileItems.length > 0 ? 'w-8 h-8 rounded-lg' : 'w-12 h-12 rounded-2xl'} flex items-center justify-center transition-transform ${
                      isDragging 
                        ? 'bg-primary text-white scale-110 shadow-lg shadow-primary/25' 
                        : 'bg-primary/10 text-primary'
                    }`}>
                      <UploadCloud className={fileItems.length > 0 ? 'w-4 h-4' : 'w-6 h-6'} />
                    </div>

                    <div className="space-y-0.5 max-w-md">
                      <p className={`${fileItems.length > 0 ? 'text-xs' : 'text-sm'} font-semibold text-foreground`}>
                        {isDragging
                          ? 'Thả các tệp vào đây ngay'
                          : fileItems.length > 0
                          ? 'Kéo & thả thêm tệp vào đây, hoặc nhấn để chọn thêm'
                          : 'Kéo & thả một hoặc nhiều tệp vào đây, hoặc nhấn để chọn'}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        Hỗ trợ chọn nhiều tệp cùng lúc (<span className="font-medium text-foreground/80">PDF, DOCX, TXT, MD</span>)
                      </p>
                    </div>
                  </div>
                )}

                {errors.file && (
                  <p className="text-xs text-rose-500 flex items-center gap-1 font-medium mt-1">
                    <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                    {errors.file}
                  </p>
                )}
              </div>

              {/* Quick Template Helper for Multi-file Mode */}
              {isMultiMode && !isRunningPipeline && (
                <div className="rounded-2xl border border-primary/20 bg-primary/[0.03] p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-lg bg-primary/15 text-primary flex items-center justify-center shrink-0">
                        <Sparkles size={15} />
                      </div>
                      <div>
                        <h4 className="text-xs sm:text-sm font-bold text-foreground">
                          Thiết lập nhanh thông tin mẫu (Tùy chọn)
                        </h4>
                        <p className="text-[11px] text-muted-foreground">
                          Nếu nhiều tệp có cùng tác giả, ngày hoặc loại, bạn có thể điền ở đây rồi áp dụng cho tất cả. Sau đó vẫn chỉnh sửa riêng từng tệp bên dưới.
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowQuickTemplate(!showQuickTemplate)}
                      className="text-xs font-semibold text-primary hover:underline flex items-center gap-1 shrink-0 ml-2"
                    >
                      <SlidersHorizontal size={13} />
                      <span>{showQuickTemplate ? 'Thu gọn' : 'Mở công cụ'}</span>
                    </button>
                  </div>

                  {showQuickTemplate && (
                    <div className="pt-2 border-t border-primary/15 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                        <div className="space-y-1">
                          <label className="text-[11px] font-semibold text-foreground flex items-center gap-1">
                            <User size={12} className="text-muted-foreground" />
                            Tác giả mẫu
                          </label>
                          <input
                            type="text"
                            value={templateAuthor}
                            onChange={(e) => setTemplateAuthor(e.target.value)}
                            placeholder="VD: Bộ Nông nghiệp & PTNT"
                            className="w-full h-9 px-3 rounded-xl bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                          />
                        </div>

                        <div className="space-y-1">
                          <label className="text-[11px] font-semibold text-foreground flex items-center gap-1">
                            <Calendar size={12} className="text-muted-foreground" />
                            Ngày xuất bản mẫu
                          </label>
                          <input
                            type="date"
                            value={templatePubDate}
                            onChange={(e) => setTemplatePubDate(e.target.value)}
                            className="w-full h-9 px-3 rounded-xl bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary dark:[color-scheme:dark]"
                          />
                        </div>

                        <div className="space-y-1">
                          <label className="text-[11px] font-semibold text-foreground flex items-center gap-1">
                            <Tag size={12} className="text-muted-foreground" />
                            Loại tài liệu mẫu
                          </label>
                          <div className="relative">
                            <select
                              value={templateDocType}
                              onChange={(e) => setTemplateDocType(e.target.value)}
                              className="w-full h-9 pl-3 pr-8 rounded-xl bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary appearance-none cursor-pointer"
                            >
                              {DOCUMENT_TYPES.map((t) => (
                                <option key={t.value} value={t.value}>
                                  {t.label}
                                </option>
                              ))}
                            </select>
                            <ChevronDown className="w-3.5 h-3.5 absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none" />
                          </div>
                        </div>
                      </div>

                      <div className="flex justify-end">
                        <button
                          type="button"
                          onClick={handleApplyTemplateToAll}
                          className="px-3.5 py-1.5 rounded-xl bg-primary hover:bg-primary-hover text-white text-xs font-semibold shadow-xs transition-colors flex items-center gap-1.5"
                        >
                          <Sparkles size={13} />
                          <span>Áp dụng cho tất cả ({fileItems.length} tệp)</span>
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              )}

              {/* LIST OF FILES WITH DEDICATED INDIVIDUAL METADATA FIELDS */}
              {fileItems.length > 0 && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-foreground px-1">
                    <span className="flex items-center gap-1.5">
                      <Files size={15} className="text-primary" />
                      <span>Thông tin chi tiết từng tài liệu ({fileItems.length})</span>
                    </span>
                    <span className="text-[11px] font-normal text-muted-foreground">
                      Mỗi tài liệu có thể tùy chỉnh Tác giả, Ngày & Loại riêng biệt
                    </span>
                  </div>

                  <div className="space-y-3.5 max-h-[480px] overflow-y-auto pr-1.5 custom-scrollbar">
                    {fileItems.map((item, idx) => {
                      const isItemIdle = item.phase === 'idle';
                      const isItemWaiting = item.phase === 'waiting';
                      const isItemUploading = item.phase === 'uploading';
                      const isItemProcessing = item.phase === 'processing';
                      const isItemCompleted = item.phase === 'completed';
                      const isItemError = item.phase === 'error';

                      const isItemValid =
                        item.title?.trim() &&
                        item.author?.trim() &&
                        item.pubDate &&
                        item.docType;

                      return (
                        <div
                          key={item.id}
                          className={`rounded-2xl border transition-all duration-200 p-4 space-y-3 shadow-xs ${
                            isItemCompleted
                              ? 'bg-emerald-500/[0.03] border-emerald-500/30'
                              : isItemError
                              ? 'bg-rose-500/[0.03] border-rose-500/30'
                              : isItemUploading || isItemProcessing
                              ? 'bg-primary/[0.03] border-primary/40'
                              : !isItemValid
                              ? 'bg-card border-amber-500/40 hover:border-amber-500/60'
                              : 'bg-card border-border hover:border-slate-300 dark:hover:border-slate-700'
                          }`}
                        >
                          {/* File Card Header */}
                          <div className="flex items-center justify-between gap-3">
                            <div className="flex items-center gap-3 min-w-0">
                              <div
                                className={`w-8 h-8 rounded-xl flex items-center justify-center shrink-0 font-bold text-xs ${
                                  isItemCompleted
                                    ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                                    : isItemError
                                    ? 'bg-rose-500/15 text-rose-600 dark:text-rose-400'
                                    : isItemUploading || isItemProcessing
                                    ? 'bg-primary/15 text-primary'
                                    : 'bg-primary/10 text-primary'
                                }`}
                              >
                                {isItemCompleted ? (
                                  <CheckCircle2 className="w-4 h-4" />
                                ) : isItemError ? (
                                  <AlertCircle className="w-4 h-4" />
                                ) : isItemUploading || isItemProcessing ? (
                                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                                ) : (
                                  `#${idx + 1}`
                                )}
                              </div>

                              <div className="min-w-0">
                                <p className="text-xs sm:text-sm font-bold text-foreground truncate" title={item.file.name}>
                                  {item.file.name}
                                </p>
                                <div className="flex items-center gap-2 mt-0.5 text-[11px] text-muted-foreground flex-wrap">
                                  <span>{formatFileSize(item.file.size)}</span>
                                  <span>•</span>

                                  {isItemIdle && (
                                    isItemValid ? (
                                      <span className="inline-flex items-center gap-1 font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full">
                                        <CheckCircle2 size={11} /> Đã đủ thông tin
                                      </span>
                                    ) : (
                                      <span className="inline-flex items-center gap-1 font-semibold text-amber-600 dark:text-amber-400 bg-amber-500/10 px-2 py-0.5 rounded-full">
                                        <AlertCircle size={11} /> Chưa đủ thông tin
                                      </span>
                                    )
                                  )}
                                  {isItemWaiting && (
                                    <span className="inline-flex items-center gap-1 font-medium text-slate-500 bg-slate-500/10 px-2 py-0.5 rounded-full">
                                      Đang chờ lượt tải lên...
                                    </span>
                                  )}
                                  {isItemUploading && (
                                    <span className="inline-flex items-center gap-1 font-semibold text-blue-600 dark:text-blue-400 bg-blue-500/10 px-2 py-0.5 rounded-full">
                                      Bước 1/2: Đang truyền file ({item.uploadPercent}%)
                                    </span>
                                  )}
                                  {isItemProcessing && (
                                    <span className="inline-flex items-center gap-1 font-semibold text-indigo-600 dark:text-indigo-400 bg-indigo-500/10 px-2 py-0.5 rounded-full">
                                      <Cpu size={11} /> Bước 2/2: Đang xử lý AI ({item.processingPercent}%)
                                    </span>
                                  )}
                                  {isItemCompleted && (
                                    <span className="inline-flex items-center gap-1 font-semibold text-emerald-600 dark:text-emerald-400 bg-emerald-500/10 px-2 py-0.5 rounded-full">
                                      <CheckCircle2 size={11} /> Hoàn tất 100%
                                    </span>
                                  )}
                                  {isItemError && (
                                    <span className="inline-flex items-center gap-1 font-semibold text-rose-600 dark:text-rose-400 bg-rose-500/10 px-2 py-0.5 rounded-full">
                                      <AlertCircle size={11} /> Thất bại
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>

                            <div className="flex items-center gap-1.5 shrink-0">
                              {isItemError && !isBusyUploading && (
                                <button
                                  type="button"
                                  onClick={() => handleRetryFailedItem(item)}
                                  className="px-2.5 py-1 rounded-lg text-xs font-semibold bg-rose-500/10 text-rose-600 dark:text-rose-400 hover:bg-rose-500/20 transition-colors flex items-center gap-1"
                                  title="Thử tải lên lại tệp này"
                                >
                                  <RotateCcw size={12} /> Thử lại
                                </button>
                              )}
                              {!isRunningPipeline && (
                                <button
                                  type="button"
                                  onClick={(e) => handleRemoveFileItem(item.id, e)}
                                  disabled={isBusyUploading}
                                  title="Xóa tệp này khỏi danh sách"
                                  className="p-1.5 rounded-lg text-muted-foreground hover:text-rose-500 hover:bg-rose-500/10 transition-colors disabled:opacity-50"
                                >
                                  <Trash2 size={15} />
                                </button>
                              )}
                            </div>
                          </div>

                          {/* Individual Progress Bar (when running pipeline) */}
                          {!isItemIdle && (
                            <div className="space-y-1.5 pt-1">
                              <div className="flex items-center justify-between text-[11px] gap-2">
                                <span
                                  className={`font-medium truncate ${
                                    isItemError
                                      ? 'text-rose-600 dark:text-rose-400'
                                      : isItemCompleted
                                      ? 'text-emerald-600 dark:text-emerald-400'
                                      : isItemProcessing
                                      ? 'text-indigo-600 dark:text-indigo-400'
                                      : 'text-blue-600 dark:text-blue-400'
                                  }`}
                                >
                                  {isItemWaiting && 'Đang xếp hàng chờ kết nối tải lên...'}
                                  {isItemUploading && 'Đang truyền dữ liệu tệp lên máy chủ...'}
                                  {isItemProcessing && (item.processingLabel || 'Đang trích xuất văn bản & chuẩn hóa Markdown...')}
                                  {isItemCompleted && (item.processingLabel || 'Hoàn tất trích xuất & chuẩn hóa • Đã chuyển sang hàng đợi chờ duyệt')}
                                  {isItemError && (item.errorMessage || 'Tải lên hoặc xử lý thất bại')}
                                </span>
                                <span className="font-mono font-bold text-foreground shrink-0">
                                  {isItemWaiting && '0%'}
                                  {isItemUploading && `Tải lên ${item.uploadPercent}%`}
                                  {isItemProcessing && `Xử lý ${item.processingPercent}%`}
                                  {isItemCompleted && '100%'}
                                  {isItemError && 'Lỗi'}
                                </span>
                              </div>

                              <div className="w-full h-1.5 bg-slate-200 dark:bg-slate-700/80 rounded-full overflow-hidden">
                                <motion.div
                                  initial={{ width: 0 }}
                                  animate={{
                                    width: isItemWaiting
                                      ? '4%'
                                      : isItemUploading
                                      ? `${item.uploadPercent}%`
                                      : isItemProcessing
                                      ? `${item.processingPercent}%`
                                      : '100%'
                                  }}
                                  transition={{ duration: 0.25 }}
                                  className={`h-full rounded-full ${
                                    isItemCompleted
                                      ? 'bg-emerald-500'
                                      : isItemError
                                      ? 'bg-rose-500'
                                      : isItemProcessing
                                      ? 'bg-gradient-to-r from-indigo-500 to-purple-500 animate-pulse'
                                      : isItemUploading
                                      ? 'bg-blue-500'
                                      : 'bg-slate-400'
                                  }`}
                                />
                              </div>
                            </div>
                          )}

                          {/* Individual Editable Metadata Form Fields for this specific File */}
                          {!isRunningPipeline && (
                            <div className="pt-2 border-t border-border/50 space-y-3">
                              {/* Field 1: Tiêu đề tài liệu */}
                              <div className="space-y-1">
                                <label className="text-xs font-semibold text-foreground flex items-center justify-between">
                                  <span className="flex items-center gap-1.5">
                                    <FileText className="w-3.5 h-3.5 text-muted-foreground" />
                                    Tiêu đề tài liệu <span className="text-rose-500 font-bold">*</span>
                                  </span>
                                </label>
                                <input
                                  type="text"
                                  value={item.title}
                                  onChange={(e) => handleUpdateItemField(item.id, 'title', e.target.value)}
                                  disabled={isBusyUploading}
                                  placeholder="VD: Quy trình kỹ thuật canh tác dứa MD2..."
                                  className={`w-full h-9 px-3 rounded-xl bg-background border ${
                                    !item.title.trim() ? 'border-amber-500/70' : 'border-border'
                                  } text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary`}
                                />
                              </div>

                              {/* Field 2, 3, 4: Tác giả, Ngày xuất bản, Loại tài liệu (3 columns) */}
                              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 sm:gap-3">
                                {/* Tác giả */}
                                <div className="space-y-1">
                                  <label className="text-xs font-semibold text-foreground flex items-center gap-1">
                                    <User className="w-3.5 h-3.5 text-muted-foreground" />
                                    Tác giả / CQ ban hành <span className="text-rose-500 font-bold">*</span>
                                  </label>
                                  <input
                                    type="text"
                                    value={item.author}
                                    onChange={(e) => handleUpdateItemField(item.id, 'author', e.target.value)}
                                    disabled={isBusyUploading}
                                    placeholder="VD: Viện Cây Ăn Quả, Bộ NN..."
                                    className={`w-full h-9 px-3 rounded-xl bg-background border ${
                                      !item.author.trim() ? 'border-amber-500/70' : 'border-border'
                                    } text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary`}
                                  />
                                </div>

                                {/* Ngày xuất bản */}
                                <div className="space-y-1">
                                  <label className="text-xs font-semibold text-foreground flex items-center gap-1">
                                    <Calendar className="w-3.5 h-3.5 text-muted-foreground" />
                                    Ngày xuất bản <span className="text-rose-500 font-bold">*</span>
                                  </label>
                                  <input
                                    type="date"
                                    value={item.pubDate}
                                    onChange={(e) => handleUpdateItemField(item.id, 'pubDate', e.target.value)}
                                    disabled={isBusyUploading}
                                    className={`w-full h-9 px-3 rounded-xl bg-background border ${
                                      !item.pubDate ? 'border-amber-500/70' : 'border-border'
                                    } text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary dark:[color-scheme:dark]`}
                                  />
                                </div>

                                {/* Loại tài liệu */}
                                <div className="space-y-1">
                                  <label className="text-xs font-semibold text-foreground flex items-center gap-1">
                                    <Tag className="w-3.5 h-3.5 text-muted-foreground" />
                                    Loại tài liệu <span className="text-rose-500 font-bold">*</span>
                                  </label>
                                  <div className="relative">
                                    <select
                                      value={item.docType}
                                      onChange={(e) => handleUpdateItemField(item.id, 'docType', e.target.value)}
                                      disabled={isBusyUploading}
                                      className="w-full h-9 pl-3 pr-8 rounded-xl bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary appearance-none cursor-pointer"
                                    >
                                      {DOCUMENT_TYPES.map((t) => (
                                        <option key={t.value} value={t.value}>
                                          {t.label}
                                        </option>
                                      ))}
                                    </select>
                                    <ChevronDown className="w-3.5 h-3.5 absolute right-2.5 top-1/2 -translate-y-1/2 text-muted-foreground pointer-events-none" />
                                  </div>
                                </div>
                              </div>

                              {/* Expandable Optional Metadata for this specific file */}
                              <div>
                                <button
                                  type="button"
                                  onClick={() => handleUpdateItemField(item.id, 'showAdvanced', !item.showAdvanced)}
                                  className="text-[11px] text-muted-foreground hover:text-foreground font-medium flex items-center gap-1 py-1 transition-colors"
                                >
                                  {item.showAdvanced ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
                                  <span>{item.showAdvanced ? 'Ẩn thông tin bổ sung' : '+ Thêm mô tả, số hiệu, URL nguồn cho tệp này'}</span>
                                </button>

                                <AnimatePresence>
                                  {item.showAdvanced && (
                                    <motion.div
                                      initial={{ height: 0, opacity: 0 }}
                                      animate={{ height: 'auto', opacity: 1 }}
                                      exit={{ height: 0, opacity: 0 }}
                                      transition={{ duration: 0.15 }}
                                      className="overflow-hidden pt-2"
                                    >
                                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 p-3 rounded-xl bg-muted/30 border border-border/60">
                                        <div className="sm:col-span-2 space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Mô tả tóm tắt</label>
                                          <textarea
                                            value={item.description}
                                            onChange={(e) => handleUpdateItemField(item.id, 'description', e.target.value)}
                                            rows={2}
                                            disabled={isBusyUploading}
                                            placeholder="Tóm tắt ngắn gọn nội dung tài liệu..."
                                            className="w-full p-2 rounded-lg bg-background border border-border text-xs text-foreground resize-none focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>

                                        <div className="space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Nhà xuất bản</label>
                                          <input
                                            type="text"
                                            value={item.publisher}
                                            onChange={(e) => handleUpdateItemField(item.id, 'publisher', e.target.value)}
                                            placeholder="VD: NXB Nông nghiệp"
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>

                                        <div className="space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Số hiệu / Mã</label>
                                          <input
                                            type="text"
                                            value={item.docNumber}
                                            onChange={(e) => handleUpdateItemField(item.id, 'docNumber', e.target.value)}
                                            placeholder="VD: QĐ-123/BNN"
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>

                                        <div className="space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Phiên bản</label>
                                          <input
                                            type="text"
                                            value={item.version}
                                            onChange={(e) => handleUpdateItemField(item.id, 'version', e.target.value)}
                                            placeholder="VD: 1.0, 2026"
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>

                                        <div className="space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Ngôn ngữ</label>
                                          <input
                                            type="text"
                                            value={item.language}
                                            onChange={(e) => handleUpdateItemField(item.id, 'language', e.target.value)}
                                            placeholder="VD: vi, en"
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>

                                        <div className="sm:col-span-2 space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">
                                            Cập nhật / Thay thế cho tài liệu cũ (Quản lý phiên bản TimelyRAG)
                                          </label>
                                          <select
                                            value={item.supersedesDocId || ''}
                                            onChange={(e) => handleUpdateItemField(item.id, 'supersedesDocId', e.target.value)}
                                            disabled={isBusyUploading}
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          >
                                            <option value="">
                                              -- Tự động nhận diện qua Số hiệu văn bản / Không thay thế --
                                            </option>
                                            {(existingDocuments || [])
                                              .filter((d) => !d.is_superseded)
                                              .map((d) => (
                                                <option key={d.id} value={d.id}>
                                                  {d.document_number ? `[${d.document_number}] ` : ''}
                                                  {d.title}
                                                  {d.publication_date ? ` (Ban hành: ${d.publication_date})` : ''}
                                                </option>
                                              ))}
                                          </select>
                                        </div>

                                        <div className="sm:col-span-2 space-y-1">
                                          <label className="text-[11px] font-medium text-muted-foreground">Nguồn URL</label>
                                          <input
                                            type="url"
                                            value={item.sourceUrl}
                                            onChange={(e) => handleUpdateItemField(item.id, 'sourceUrl', e.target.value)}
                                            placeholder="https://mard.gov.vn/..."
                                            className="w-full h-8 px-2.5 rounded-lg bg-background border border-border text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                                          />
                                        </div>
                                      </div>
                                    </motion.div>
                                  )}
                                </AnimatePresence>
                              </div>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Validation errors summary */}
              {errors.items && errors.items.length > 0 && (
                <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-xs text-rose-600 dark:text-rose-400 space-y-1">
                  <p className="font-semibold flex items-center gap-1">
                    <AlertCircle size={14} /> Vui lòng hoàn thiện thông tin bắt buộc trước khi tải lên:
                  </p>
                  <ul className="list-disc pl-5 space-y-0.5">
                    {errors.items.slice(0, 4).map((err, i) => (
                      <li key={i}>{err}</li>
                    ))}
                    {errors.items.length > 4 && <li>...và {errors.items.length - 4} tệp khác</li>}
                  </ul>
                </div>
              )}

            </form>
          </div>

          {/* Sticky Footer Actions */}
          <div className="px-6 py-4 border-t border-border bg-card/95 backdrop-blur-md shrink-0 flex items-center justify-between gap-3 flex-wrap">
            <div className="text-xs text-muted-foreground">
              {isUploadPhaseActive && (
                <span className="flex items-center gap-1.5 text-blue-600 dark:text-blue-400 font-medium">
                  <Loader2 size={13} className="animate-spin" />
                  Vui lòng giữ cửa sổ trong khi tệp đang truyền lên máy chủ...
                </span>
              )}
              {isAllUploadedToServer && !isAllFinished && (
                <span className="flex items-center gap-1.5 text-indigo-600 dark:text-indigo-400 font-medium">
                  <Cpu size={13} className="animate-pulse" />
                  Tệp đã lên máy chủ an toàn. Có thể ẩn cửa sổ để hệ thống xử lý ngầm.
                </span>
              )}
              {isAllFinished && (
                <span className="flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400 font-medium">
                  <CheckCircle2 size={14} />
                  Đã hoàn tất xử lý {completedCount}/{fileItems.length} tài liệu.
                </span>
              )}
            </div>

            <div className="flex items-center gap-2.5 ml-auto">
              {!isRunningPipeline ? (
                <>
                  <button 
                    type="button"
                    onClick={onClose}
                    disabled={isBusyUploading}
                    className="h-10 sm:h-11 px-5 rounded-xl text-xs sm:text-sm font-medium text-muted-foreground hover:text-foreground hover:bg-muted/80 border border-border/60 transition-colors disabled:opacity-50"
                  >
                    Hủy
                  </button>
                  <button 
                    form="upload-doc-form"
                    type="submit"
                    disabled={isBusyUploading || fileItems.length === 0}
                    className="h-10 sm:h-11 px-6 rounded-xl text-xs sm:text-sm font-semibold bg-primary hover:bg-primary-hover text-white shadow-sm hover:shadow-md transition-all flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed disabled:hover:shadow-none"
                  >
                    <CheckCircle2 className="w-4 h-4" />
                    <span>
                      {fileItems.length > 1
                        ? `Bắt đầu nạp ${fileItems.length} tài liệu`
                        : 'Xác nhận tải lên'}
                    </span>
                  </button>
                </>
              ) : (
                <>
                  {errorCount > 0 && !isBusyUploading && (
                    <button
                      type="button"
                      onClick={() =>
                        runUploadQueue(fileItems.filter((i) => i.phase === 'error'))
                      }
                      className="h-10 sm:h-11 px-4 rounded-xl text-xs sm:text-sm font-semibold bg-rose-500/10 text-rose-600 dark:text-rose-400 hover:bg-rose-500/20 transition-colors flex items-center gap-1.5"
                    >
                      <RotateCcw className="w-4 h-4" />
                      <span>Thử lại {errorCount} tệp lỗi</span>
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={onClose}
                    disabled={isBusyUploading}
                    className={`h-10 sm:h-11 px-5 rounded-xl text-xs sm:text-sm font-semibold transition-all flex items-center gap-2 disabled:opacity-50 disabled:cursor-not-allowed ${
                      isAllFinished
                        ? 'bg-emerald-600 hover:bg-emerald-700 text-white shadow-sm'
                        : 'bg-slate-100 dark:bg-slate-800 hover:bg-slate-200 dark:hover:bg-slate-700 text-foreground border border-border'
                    }`}
                  >
                    {isBusyUploading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>Đang tải tệp lên ({overallPercent}%)…</span>
                      </>
                    ) : isAllFinished ? (
                      <>
                        <CheckCircle2 className="w-4 h-4" />
                        <span>Hoàn tất & Đóng</span>
                      </>
                    ) : (
                      <>
                        <Minimize2 className="w-4 h-4" />
                        <span>Chạy nền & Đóng cửa sổ</span>
                      </>
                    )}
                  </button>
                </>
              )}
            </div>
          </div>
        </motion.div>
      </div>
    </AnimatePresence>
  );
}
