import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { 
  Search, QrCode, Link as LinkIcon, CheckCircle2, 
  Sprout, Droplets, Leaf, Package, Share2, Copy, Check
} from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { cn } from '../lib/utils';

// Mock data for farm batches
const BATCH_DATA = {
  'L01': {
    id: 'L01',
    name: 'Xà Lách Thủy Canh',
    farm: 'SATY Smart Farm',
    seedDate: '2026-06-01',
    harvestDate: '2026-07-20',
    status: 'Đã đóng gói',
    timeline: [
      { id: 1, step: 'Gieo hạt', date: '01/06/2026 08:30', description: 'Gieo hạt giống xà lách chịu nhiệt Lolo Bionda.', icon: Sprout, completed: true },
      { id: 2, step: 'Chăm sóc & Dinh dưỡng', date: '05/06/2026 - 15/07/2026', description: 'Kiểm soát TDS 800ppm, pH 6.0, phun sương làm mát tự động.', icon: Droplets, completed: true },
      { id: 3, step: 'Thu hoạch', date: '19/07/2026 06:00', description: 'Thu hoạch sớm tránh héo rũ, kiểm tra dư lượng Nitrat đạt chuẩn an toàn.', icon: Leaf, completed: true },
      { id: 4, step: 'Đóng gói', date: '20/07/2026 09:00', description: 'Đóng gói màng bọc chống mờ, dán mã QR truy xuất.', icon: Package, completed: true },
    ]
  }
};

export default function Traceability() {
  const [search, setSearch] = useState('');
  const [activeBatch, setActiveBatch] = useState(BATCH_DATA['L01']);
  const [copied, setCopied] = useState(false);

  const handleSearch = (e) => {
    e.preventDefault();
    const batch = BATCH_DATA[search.toUpperCase()];
    if (batch) {
      setActiveBatch(batch);
    } else {
      alert('Không tìm thấy lô hàng này (Hãy thử "L01")');
    }
  };

  const shareLink = `${window.location.origin}/traceability?batch=${activeBatch?.id}`;

  const copyToClipboard = () => {
    navigator.clipboard.writeText(shareLink);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-6 pb-8">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Truy xuất Nguồn gốc</h1>
          <p className="text-muted-foreground mt-1">Quản lý vòng đời nông sản và tạo mã QR chia sẻ.</p>
        </div>
      </div>

      {/* Search Bar */}
      <div className="glass-card p-4">
        <form onSubmit={handleSearch} className="flex gap-3">
          <div className="relative flex-1">
            <Search size={20} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground" />
            <input 
              type="text" 
              placeholder="Nhập mã lô hàng (VD: L01)..." 
              className="w-full h-12 pl-10 pr-4 bg-slate-100 dark:bg-slate-800/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-all"
              value={search}
              onChange={e => setSearch(e.target.value)}
            />
          </div>
          <button type="submit" className="bg-primary hover:bg-primary-hover text-white px-6 rounded-xl font-medium shadow-md shadow-primary/20 transition-all">
            Tìm kiếm
          </button>
        </form>
      </div>

      {activeBatch ? (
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
                <p className="text-muted-foreground mt-1">Mã lô: <strong className="text-foreground">{activeBatch.id}</strong> • Nông trại: {activeBatch.farm}</p>
              </div>
              <span className="px-3 py-1 text-xs font-semibold rounded-full bg-success/10 text-success border border-success/20">
                {activeBatch.status}
              </span>
            </div>

            <div className="relative border-l-2 border-slate-200 dark:border-slate-800 ml-4 md:ml-6 space-y-8 pb-4">
              {activeBatch.timeline.map((item, index) => (
                <div key={item.id} className="relative pl-8 md:pl-10">
                  {/* Timeline Dot */}
                  <div className={cn(
                    "absolute -left-[17px] top-1 w-8 h-8 rounded-full flex items-center justify-center ring-4 ring-white dark:ring-[#0F172A] z-10 shadow-sm",
                    item.completed ? "bg-primary text-white" : "bg-slate-200 dark:bg-slate-800 text-muted-foreground"
                  )}>
                    <item.icon size={16} />
                  </div>
                  
                  {/* Content */}
                  <div className="bg-slate-50 dark:bg-slate-800/40 p-4 rounded-xl border border-border/50 hover:border-primary/30 transition-colors">
                    <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 mb-2">
                      <h3 className="font-bold text-foreground text-base flex items-center gap-2">
                        {item.step}
                        {item.completed && <CheckCircle2 size={14} className="text-success" />}
                      </h3>
                      <span className="text-xs font-medium text-muted-foreground bg-white dark:bg-slate-900 px-2 py-1 rounded-md shadow-sm border border-border/50 w-fit">
                        {item.date}
                      </span>
                    </div>
                    <p className="text-sm text-muted-foreground leading-relaxed">
                      {item.description}
                    </p>
                  </div>
                </div>
              ))}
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
                    className="rounded-lg"
                  />
                </div>
                
                <button className="w-full bg-primary hover:bg-primary-hover text-white py-2.5 rounded-xl font-medium transition-all shadow-md shadow-primary/20 flex items-center justify-center gap-2">
                  Tải QR Code xuống
                </button>
              </div>
            </div>

            <div className="glass-card p-6">
              <h3 className="text-sm font-bold flex items-center gap-2 mb-4">
                <Share2 size={16} className="text-primary" /> Chia sẻ Liên kết
              </h3>
              <div className="flex items-center gap-2 p-2 bg-slate-100 dark:bg-slate-800/50 rounded-xl border border-border/50">
                <div className="flex-1 overflow-hidden">
                  <p className="text-xs text-muted-foreground truncate font-mono select-all pl-2">{shareLink}</p>
                </div>
                <button 
                  onClick={copyToClipboard}
                  className={cn(
                    "p-2 rounded-lg transition-all flex items-center justify-center text-white",
                    copied ? "bg-success" : "bg-slate-900 dark:bg-slate-700 hover:bg-slate-800 dark:hover:bg-slate-600"
                  )}
                  title="Copy link"
                >
                  {copied ? <Check size={16} /> : <Copy size={16} />}
                </button>
              </div>
            </div>
          </motion.div>

        </div>
      ) : (
        <div className="glass-card p-12 flex flex-col items-center justify-center text-center min-h-[400px]">
          <div className="w-16 h-16 rounded-2xl bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-muted-foreground mb-4">
            <Search size={32} />
          </div>
          <h3 className="text-lg font-bold mb-2">Chưa chọn lô hàng</h3>
          <p className="text-muted-foreground max-w-sm">Vui lòng nhập mã lô hàng (Ví dụ: L01) vào thanh tìm kiếm bên trên để tra cứu nguồn gốc và xem QR code.</p>
        </div>
      )}

    </div>
  );
}
