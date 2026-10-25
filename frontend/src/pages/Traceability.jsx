import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { 
  Search, QrCode, CheckCircle2, Check,
  Sprout, Droplets, Leaf, Package, Copy, ArrowLeft, Plus, Edit, Trash2, ClipboardList
} from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { cn } from '../lib/utils';
import useStore from '../store/useStore';
import BatchFormModal from '../components/ui/BatchFormModal';
import FarmLogModal from '../components/ui/FarmLogModal';
import ConfirmDialog from '../components/ui/ConfirmDialog';
import toast from 'react-hot-toast';

const ICON_MAP = {
  'Sprout': Sprout,
  'Droplets': Droplets,
  'Leaf': Leaf,
  'Package': Package,
  'CheckCircle2': CheckCircle2
};

export default function Traceability() {
  const [search, setSearch] = useState('');
  const [activeBatch, setActiveBatch] = useState(null);
  const [copied, setCopied] = useState(false);
  
  // Modals
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [isLogFormOpen, setIsLogFormOpen] = useState(false);
  const [editingBatch, setEditingBatch] = useState(null);
  const [deleteId, setDeleteId] = useState(null);

  // Store
  const batches = useStore(state => state.batches);
  const addBatch = useStore(state => state.addBatch);
  const updateBatch = useStore(state => state.updateBatch);
  const deleteBatch = useStore(state => state.deleteBatch);
  const fetchBatches = useStore(state => state.fetchBatches);
  const farmLogs = useStore(state => state.farmLogs);
  const fetchFarmLogs = useStore(state => state.fetchFarmLogs);
  const addFarmLog = useStore(state => state.addFarmLog);
  const addActivity = useStore(state => state.addActivity);

  const farmId = localStorage.getItem('farmId');
  const userRole = localStorage.getItem('userRole');
  const isExpert = userRole === 'AGRICULTURAL_EXPERT';

  React.useEffect(() => {
    if (farmId) {
      fetchBatches(farmId);
      fetchFarmLogs(farmId);
    }
  }, [farmId, fetchBatches, fetchFarmLogs]);

  const handleSearch = (e) => {
    e.preventDefault();
    if (!search.trim()) {
      setActiveBatch(null);
      return;
    }
    
    const found = batches.find(b => b.batch_code.toUpperCase() === search.toUpperCase());
    if (found) {
      setActiveBatch(found);
    } else {
      toast.error('Không tìm thấy mã lô hàng này');
      setActiveBatch(null);
    }
  };

  const baseUrl = import.meta.env.VITE_PUBLIC_DOMAIN || window.location.origin;
  const shareLink = activeBatch ? `${baseUrl}/traceability?batch=${activeBatch.batch_code}` : '';

  const copyToClipboard = () => {
    navigator.clipboard.writeText(shareLink);
    setCopied(true);
    toast.success("Đã copy link");
    setTimeout(() => setCopied(false), 2000);
  };

  const handleDelete = async () => {
    if (deleteId) {
      try {
        await deleteBatch(deleteId);
        toast.success("Đã xoá lô hàng");
        addActivity({ message: `Đã xoá lô hàng`, type: 'warning' });
        setDeleteId(null);
        if (activeBatch?.id === deleteId) setActiveBatch(null);
      } catch (error) {
        toast.error("Không thể xoá lô hàng");
      }
    }
  };

  const handleSaveBatch = async (batchData) => {
    try {
      if (editingBatch) {
        await updateBatch(editingBatch.id, batchData);
        toast.success("Cập nhật lô hàng thành công");
        addActivity({ message: `Đã cập nhật lô hàng: ${batchData.batch_code}`, type: 'info' });
        if (activeBatch?.id === editingBatch.id) {
          setActiveBatch(batchData);
        }
      } else {
        await addBatch(batchData, farmId);
        toast.success("Tạo lô hàng thành công");
        addActivity({ message: `Tạo lô hàng mới: ${batchData.batch_code}`, type: 'success' });
      }
      setEditingBatch(null);
      setIsFormOpen(false);
    } catch (error) {
      toast.error(error.message || "Không thể lưu lô hàng");
    }
  };

  const handleSaveFarmLog = async (logData) => {
    try {
      await addFarmLog({ ...logData, farm_id: farmId });
      toast.success("Thêm nhật ký thành công");
      setIsLogFormOpen(false);
    } catch (error) {
      toast.error(error.message || "Không thể lưu nhật ký");
    }
  };

  return (
    <div className="space-y-6 pb-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Truy xuất Nguồn gốc</h1>
          <p className="text-muted-foreground mt-1">Quản lý vòng đời nông sản và tạo mã QR chia sẻ.</p>
        </div>
        {!activeBatch && !isExpert && (
          <button onClick={() => { setEditingBatch(null); setIsFormOpen(true); }} className="bg-primary hover:bg-primary-hover text-white px-4 py-2 rounded-xl shadow-md transition-colors flex items-center gap-2 font-medium">
            <Plus size={16} /> Tạo Lô hàng
          </button>
        )}
      </div>

      {!activeBatch ? (
        <>
          {/* List View */}
          <div className="glass-card p-4">
            <form onSubmit={handleSearch} className="flex gap-3">
              <div className="relative flex-1">
                <Search size={20} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
                <input 
                  type="text" 
                  placeholder="Tìm theo mã lô hàng (VD: L01)..." 
                  className="w-full h-12 pl-10 pr-4 bg-slate-100 dark:bg-slate-800/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-colors"
                  value={search}
                  onChange={e => {
                    setSearch(e.target.value);
                    if (!e.target.value) setActiveBatch(null);
                  }}
                />
              </div>
              <button type="submit" className="bg-primary hover:bg-primary-hover text-white px-6 rounded-xl font-medium shadow-md shadow-primary/20 transition-colors">
                Tìm kiếm
              </button>
            </form>
          </div>

          <div className="glass-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm text-left">
                <thead className="text-xs text-muted-foreground bg-slate-50 dark:bg-slate-800/50 border-b border-border">
                  <tr>
                    <th className="px-6 py-4 font-semibold">Mã Lô</th>
                    <th className="px-6 py-4 font-semibold">Tên lô</th>
                    <th className="px-6 py-4 font-semibold">Nông sản</th>
                    <th className="px-6 py-4 font-semibold">Ngày tạo</th>
                    <th className="px-6 py-4 font-semibold">Trạng thái</th>
                    <th className="px-6 py-4 font-semibold text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody>
                  {batches.map(batch => (
                    <tr key={batch.id} className="border-b border-border hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors cursor-pointer" onClick={() => setActiveBatch(batch)}>
                      <td className="px-6 py-4 font-bold text-primary">{batch.batch_code}</td>
                      <td className="px-6 py-4">{batch.name}</td>
                      <td className="px-6 py-4">{batch.crop}</td>
                      <td className="px-6 py-4">{new Date(batch.created_date).toLocaleDateString()}</td>
                      <td className="px-6 py-4">
                        <span className="px-2 py-1 text-xs font-semibold rounded-full bg-blue-500/10 text-blue-500 border border-blue-500/20">
                          {batch.status}
                        </span>
                      </td>
                      <td className="px-6 py-4 text-right flex justify-end gap-2" onClick={e => e.stopPropagation()}>
                        {!isExpert && (
                          <>
                            <button onClick={() => { setEditingBatch(batch); setIsFormOpen(true); }} className="p-2 text-muted-foreground hover:text-primary transition-colors"><Edit size={16} /></button>
                            <button onClick={() => setDeleteId(batch.id)} className="p-2 text-muted-foreground hover:text-danger transition-colors"><Trash2 size={16} /></button>
                          </>
                        )}
                      </td>
                    </tr>
                  ))}
                  {batches.length === 0 && (
                    <tr>
                      <td colSpan="6" className="text-center py-8 text-muted-foreground">Chưa có lô hàng nào.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : (
        <div className="space-y-6">
          <button onClick={() => setActiveBatch(null)} className="flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground transition-colors">
            <ArrowLeft size={16} /> Quay lại danh sách
          </button>
          
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            
            {/* Timeline Section */}
            <motion.div 
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              className="lg:col-span-2 glass-card p-6"
            >
              <div className="flex justify-between items-start mb-8">
                <div>
                  <h2 className="text-xl font-bold">{activeBatch.name}</h2>
                  <p className="text-muted-foreground mt-1">Mã lô: <strong className="text-foreground">{activeBatch.batch_code}</strong></p>
                </div>
                <div className="flex items-center gap-3">
                  {!isExpert && (
                    <>
                      <button onClick={() => setIsLogFormOpen(true)} className="px-3 py-1.5 text-sm font-medium bg-primary/10 text-primary hover:bg-primary/20 rounded-lg transition-colors flex items-center gap-2">
                        <Plus size={14} /> Thêm Nhật ký
                      </button>
                      <button onClick={() => { setEditingBatch(activeBatch); setIsFormOpen(true); }} className="p-2 text-muted-foreground hover:text-primary bg-slate-100 dark:bg-slate-800 rounded-lg"><Edit size={16} /></button>
                    </>
                  )}
                  <span className="px-3 py-1 text-sm font-semibold rounded-full bg-success/10 text-success border border-success/20">
                    {activeBatch.status}
                  </span>
                </div>
              </div>

              <div className="relative border-l-2 border-slate-200 dark:border-slate-800 ml-4 md:ml-6 space-y-8 pb-4">
                {activeBatch.timeline_events?.map((item) => {
                  const IconComponent = ICON_MAP[item.icon_type] || CheckCircle2;
                  return (
                  <div key={item.id} className="relative pl-8 md:pl-10">
                    <div className={cn(
                      "absolute -left-[17px] top-1 w-8 h-8 rounded-full flex items-center justify-center ring-4 ring-white dark:ring-background z-10 shadow-sm",
                      item.is_completed ? "bg-primary text-white" : "bg-slate-200 dark:bg-slate-800 text-muted-foreground"
                    )}>
                      <IconComponent size={16} />
                    </div>
                    
                    <div className="bg-slate-50 dark:bg-slate-800/40 p-4 rounded-xl border border-border/50 hover:border-primary/30 transition-colors">
                      <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 mb-2">
                        <h3 className="font-bold text-foreground text-base flex items-center gap-2">
                          {item.step}
                          {item.is_completed && <CheckCircle2 size={14} className="text-success" />}
                        </h3>
                        <span className="text-xs font-medium text-muted-foreground bg-white dark:bg-slate-900 px-2 py-1 rounded-md shadow-sm border border-border/50 w-fit">
                          {new Date(item.event_date).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-sm text-muted-foreground leading-relaxed">
                        {item.description}
                      </p>
                    </div>
                  </div>
                )})}
              </div>

              {/* Farm Logs Render */}
              <div className="mt-8 border-t border-border pt-6">
                <h3 className="font-bold text-lg mb-4 flex items-center gap-2">
                  <ClipboardList size={18} className="text-primary" /> Nhật ký Vận hành
                </h3>
                <div className="space-y-4">
                  {farmLogs.filter(log => log.metadata?.batch_id === activeBatch.id).map(log => (
                    <div key={log.id} className="bg-slate-50 dark:bg-slate-800/40 p-4 rounded-xl border border-border/50">
                      <div className="flex justify-between items-start mb-2">
                        <span className="px-2 py-1 text-xs font-semibold rounded-full bg-blue-500/10 text-blue-500 border border-blue-500/20">
                          {log.activity_type}
                        </span>
                        <span className="text-xs text-muted-foreground">{new Date(log.created_at).toLocaleString()}</span>
                      </div>
                      <p className="text-sm font-medium text-foreground">{log.description}</p>
                      {(log.metadata?.resource_used || log.metadata?.quantity) && (
                        <div className="mt-2 text-xs text-muted-foreground flex gap-3">
                          {log.metadata?.resource_used && <span>Tài nguyên: {log.metadata.resource_used}</span>}
                          {log.metadata?.quantity && <span>Số lượng: {log.metadata.quantity} {log.metadata.unit}</span>}
                        </div>
                      )}
                    </div>
                  ))}
                  {farmLogs.filter(log => log.metadata?.batch_id === activeBatch.id).length === 0 && (
                    <p className="text-sm text-muted-foreground italic">Chưa có nhật ký hoạt động nào.</p>
                  )}
                </div>
              </div>
            </motion.div>

            {/* QR Code & Share Section */}
            <motion.div 
              initial={{ opacity: 0, x: 20 }}
              animate={{ opacity: 1, x: 0 }}
              className="space-y-6"
            >
              <div className="glass-card p-6 flex flex-col items-center text-center relative overflow-hidden group">
                <div className="absolute inset-0 bg-gradient-to-br from-primary/5 to-transparent z-0" />
                <div className="relative z-10 w-full flex flex-col items-center">
                  <div className="w-12 h-12 rounded-xl bg-primary/10 text-primary flex items-center justify-center mb-4">
                    <QrCode size={24} />
                  </div>
                  <h3 className="text-lg font-bold mb-1">Mã QR Truy xuất</h3>
                  <p className="text-sm text-muted-foreground mb-6">Quét mã này để xem nhật ký nông nghiệp của lô hàng.</p>
                  
                  <div className="bg-white p-4 rounded-2xl shadow-sm border border-slate-200 mb-6">
                    <QRCodeSVG 
                      value={shareLink} 
                      size={160}
                      level="H"
                      includeMargin={false}
                    />
                  </div>
                  
                  <div className="w-full">
                    <p className="text-xs font-medium text-muted-foreground mb-2 text-left">Link chia sẻ public:</p>
                    <div className="flex items-center gap-2">
                      <div className="flex-1 bg-slate-100 dark:bg-slate-800/50 border border-border/50 text-xs px-3 py-2 rounded-lg truncate text-left text-muted-foreground">
                        {shareLink}
                      </div>
                      <button 
                        onClick={copyToClipboard}
                        className="bg-primary hover:bg-primary-hover text-white p-2 rounded-lg transition-colors flex shrink-0"
                        title="Copy to clipboard"
                      >
                        {copied ? <Check size={16} /> : <Copy size={16} />}
                      </button>
                    </div>
                  </div>
                </div>
              </div>
            </motion.div>
          </div>
        </div>
      )}

      <BatchFormModal 
        isOpen={isFormOpen} 
        onClose={() => setIsFormOpen(false)} 
        onSave={handleSaveBatch}
        initialData={editingBatch}
      />

      <FarmLogModal 
        isOpen={isLogFormOpen} 
        onClose={() => setIsLogFormOpen(false)} 
        onSave={handleSaveFarmLog}
        batchId={activeBatch?.id}
      />

      <ConfirmDialog
        isOpen={!!deleteId}
        onCancel={() => setDeleteId(null)}
        onConfirm={handleDelete}
        title="Xóa lô hàng"
        message="Bạn có chắc chắn muốn xóa lô hàng này không? Dữ liệu không thể phục hồi."
      />
    </div>
  );
}
