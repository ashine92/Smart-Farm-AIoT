import React, { useState, useEffect } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { 
  Sprout, Droplets, Leaf, Package, CheckCircle2, 
  MapPin, Calendar, Activity, QrCode
} from 'lucide-react';
import { cn } from '../lib/utils';
import { QRCodeSVG } from 'qrcode.react';

const ICON_MAP = {
  'Sprout': Sprout,
  'Droplets': Droplets,
  'Leaf': Leaf,
  'Package': Package,
  'CheckCircle2': CheckCircle2
};

export default function PublicTraceability() {
  const [searchParams] = useSearchParams();
  const batchCode = searchParams.get('batch');
  const navigate = useNavigate();
  
  const [batch, setBatch] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!batchCode) {
      setError("Không tìm thấy mã lô hàng (batch_code).");
      setLoading(false);
      return;
    }

    const fetchBatch = async () => {
      try {
        const response = await fetch(`/api/v1/batches/${encodeURIComponent(batchCode)}/public`);
        if (!response.ok) {
          throw new Error('Lô hàng không tồn tại hoặc đã bị xoá.');
        }
        const data = await response.json();
        setBatch({...data,name:data.product_name,crop:data.variety || 'Chưa xác minh giống',created_date:data.published_at,timeline_events:data.timeline || []});
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    };

    fetchBatch();
  }, [batchCode]);

  if (loading) {
    return (
      <div className="agri-public min-h-screen flex items-center justify-center p-4">
        <div className="w-10 h-10 border-4 border-primary/30 border-t-primary rounded-full motion-safe:animate-spin"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="agri-public min-h-screen flex flex-col items-center justify-center p-4 text-center">
        <div className="w-20 h-20 bg-red-100 dark:bg-red-900/20 text-red-500 rounded-full flex items-center justify-center mb-6 shadow-sm">
          <Activity size={32} />
        </div>
        <h1 className="text-2xl font-bold mb-2">Lỗi Truy Xuất</h1>
        <p className="text-muted-foreground max-w-md mb-8">{error}</p>
        <button 
          onClick={() => navigate('/')}
          className="bg-primary text-white px-6 py-2.5 rounded-xl font-medium shadow-md shadow-primary/20 hover:bg-primary-hover active:scale-95 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Trở về Trang chủ
        </button>
      </div>
    );
  }

  return (
    <div className="agri-public min-h-screen overflow-hidden relative">
      <div className="noise-overlay" />
      
      {/* Header */}
      <header className="h-[72px] flex items-center justify-between px-6 bg-transparent border-b border-border/50 backdrop-blur-xl sticky top-0 z-30">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-primary flex items-center justify-center text-white shadow-soft">
            <Sprout size={20} className="text-white" />
          </div>
          <span className="font-bold text-lg tracking-tight text-foreground">SATY Smart Farm</span>
        </div>
        <button 
          onClick={() => navigate('/login')}
          className="text-sm font-medium text-primary hover:text-primary-hover active:opacity-90 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Đăng nhập Quản trị
        </button>
      </header>

      <main className="max-w-4xl mx-auto p-4 py-8 md:p-8">
        <motion.div 
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-card p-6 md:p-8 relative overflow-hidden"
        >
          <div className="flex flex-col md:flex-row gap-8">
            <div className="flex-1">
              <div className="flex items-center gap-3 mb-2">
                <h1 className="text-3xl font-bold tracking-tight text-foreground">{batch.name}</h1>
                <span className="inline-flex items-center px-2.5 py-0.5 text-xs font-medium rounded-full bg-primary/10 text-primary border border-primary/20">
                  {batch.simulated ? 'SIMULATED — dữ liệu mô phỏng' : 'Dữ liệu được chủ farm công khai'}
                </span>
              </div>
              <p className="text-muted-foreground text-lg mb-6">Mã lô hàng: <strong className="text-foreground">{batch.batch_code}</strong></p>
              <p className="text-sm text-muted-foreground mb-4">{batch.disclaimer}</p>
              
              <div className="grid grid-cols-2 gap-4 mb-8">
                <div className="bg-slate-100 dark:bg-slate-800/50 p-4 rounded-xl border border-border/50">
                  <div className="text-muted-foreground text-sm flex items-center gap-2 mb-1">
                    <Sprout size={16} /> Nông sản
                  </div>
                  <div className="font-semibold text-foreground text-lg">{batch.crop}</div>
                </div>
                <div className="bg-slate-100 dark:bg-slate-800/50 p-4 rounded-xl border border-border/50">
                  <div className="text-muted-foreground text-sm flex items-center gap-2 mb-1">
                    <Calendar size={16} /> Ngày tạo
                  </div>
                  <div className="font-semibold text-foreground text-lg">{new Date(batch.created_date).toLocaleDateString('vi-VN')}</div>
                </div>
                <div className="bg-slate-100 dark:bg-slate-800/50 p-4 rounded-xl border border-border/50 col-span-2">
                  <div className="text-muted-foreground text-sm flex items-center gap-2 mb-1">
                    <MapPin size={16} /> Trạng thái
                  </div>
                  <div className="font-semibold text-success text-lg">{batch.status}</div>
                </div>
              </div>
            </div>
            
            <div className="shrink-0 flex flex-col items-center justify-center p-6 bg-slate-50 dark:bg-slate-800/30 rounded-2xl border border-border/50">
              <div className="bg-white p-3 rounded-xl shadow-sm border border-slate-200 mb-4">
                <QRCodeSVG 
                  value={window.location.href} 
                  size={120}
                  level="H"
                  includeMargin={false}
                />
              </div>
              <p className="text-xs text-muted-foreground text-center font-medium max-w-[150px]">
                Mã QR chứa thông tin chi tiết lô hàng này
              </p>
            </div>
          </div>

          <div className="mt-10 pt-8 border-t border-border/50">
            <h2 className="text-xl font-bold mb-8 flex items-center gap-2">
              <Activity className="text-primary" /> Trục Thời Gian (Timeline)
            </h2>
            
            {(!batch.timeline_events || batch.timeline_events.length === 0) ? (
              <div className="text-center py-10 bg-slate-50 dark:bg-slate-800/30 rounded-2xl border border-border/50 border-dashed">
                <QrCode size={40} className="mx-auto text-muted-foreground/30 mb-3" />
                <p className="text-muted-foreground">Chưa có sự kiện nào được ghi nhận cho lô hàng này.</p>
              </div>
            ) : (
              <div className="relative border-l-2 border-slate-200 dark:border-slate-700 ml-4 md:ml-6 space-y-8 pb-4">
                {batch.timeline_events.map((item) => {
                  const IconComponent = ICON_MAP[item.icon_type] || CheckCircle2;
                  return (
                    <div key={item.id} className="relative pl-8 md:pl-10">
                      <div className={cn(
                        "absolute -left-[17px] top-1 w-8 h-8 rounded-full flex items-center justify-center ring-4 ring-slate-50 dark:ring-background z-10 shadow-sm",
                        item.is_completed ? "bg-primary text-white" : "bg-slate-200 dark:bg-slate-800 text-muted-foreground"
                      )}>
                        <IconComponent size={16} />
                      </div>
                      
                      <div className="bg-white dark:bg-slate-800/60 p-5 rounded-xl border border-border/50 shadow-sm hover:shadow-md hover:border-primary/30 transition-colors transition-shadow">
                        <div className="flex flex-col sm:flex-row sm:justify-between sm:items-center gap-2 mb-3">
                          <h3 className="font-bold text-foreground text-lg flex items-center gap-2">
                            {item.step}
                            {item.is_completed && <CheckCircle2 size={16} className="text-success" />}
                          </h3>
                          <span className="text-xs font-semibold text-muted-foreground bg-slate-100 dark:bg-slate-900 px-3 py-1.5 rounded-lg border border-border/50">
                            {new Date(item.event_date).toLocaleString('vi-VN')}
                          </span>
                        </div>
                        <p className="text-sm text-slate-600 dark:text-slate-400 leading-relaxed">
                          {item.description}
                        </p>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </motion.div>
      </main>
    </div>
  );
}
