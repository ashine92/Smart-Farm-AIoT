import React, { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { FileText, Download, Calendar, Activity, Map } from 'lucide-react';
import toast from 'react-hot-toast';
import useStore from '../store/useStore';

export default function Reports() {
  const [reportType, setReportType] = useState('FARM_OVERVIEW');
  const [format, setFormat] = useState('PDF');
  const [fromDate, setFromDate] = useState(() => {
    const d = new Date();
    d.setMonth(d.getMonth() - 1);
    return d.toISOString().split('T')[0];
  });
  const [toDate, setToDate] = useState(() => new Date().toISOString().split('T')[0]);
  const [isExporting, setIsExporting] = useState(false);

  const userRole = localStorage.getItem('userRole');
  const farmId = localStorage.getItem('farmId');

  if (userRole === 'FARMER') {
    return (
      <div className="flex flex-col items-center justify-center h-[60vh] text-center">
        <FileText size={64} className="text-muted-foreground/30 mb-4" />
        <h2 className="text-2xl font-bold text-foreground">Không có quyền truy cập</h2>
        <p className="text-muted-foreground mt-2 max-w-md">
          Vai trò nông dân không có quyền xuất báo cáo. Vui lòng liên hệ quản lý.
        </p>
      </div>
    );
  }

  const handleExport = async (e) => {
    e.preventDefault();
    if (!farmId) {
      toast.error('Vui lòng chọn Farm trước khi xuất báo cáo');
      return;
    }
    
    if (new Date(fromDate) > new Date(toDate)) {
      toast.error('Ngày bắt đầu phải trước ngày kết thúc');
      return;
    }

    setIsExporting(true);
    
    try {
      const token = localStorage.getItem('accessToken');
      const response = await fetch('/api/v1/reports/export', {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          farm_id: farmId,
          report_type: reportType,
          from_date: new Date(fromDate).toISOString(),
          to_date: new Date(toDate).toISOString(),
          format: format
        })
      });

      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}));
        throw new Error(errorData.detail || 'Không thể xuất báo cáo');
      }

      // Handle file download
      const blob = await response.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      
      const contentDisposition = response.headers.get('Content-Disposition');
      let filename = `report_${new Date().getTime()}.${format.toLowerCase()}`;
      if (contentDisposition && contentDisposition.includes('filename=')) {
        filename = contentDisposition.split('filename=')[1].replace(/"/g, '');
      }
      
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
      
      toast.success('Xuất báo cáo thành công');
      useStore.getState().addActivity({ message: `Đã xuất báo cáo ${reportType}`, type: 'success' });
      
    } catch (error) {
      toast.error(error.message);
    } finally {
      setIsExporting(false);
    }
  };

  return (
    <div className="space-y-6 pb-8 max-w-4xl mx-auto">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
            <FileText className="text-primary" /> Xuất Báo Cáo
          </h1>
          <p className="text-muted-foreground mt-1">
            Tổng hợp dữ liệu và xuất báo cáo dưới dạng PDF hoặc CSV.
          </p>
        </div>
      </div>

      <motion.div 
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass-card p-6 md:p-8"
      >
        <form onSubmit={handleExport} className="space-y-6">
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Report Type */}
            <div className="space-y-2">
              <label className="text-sm font-semibold flex items-center gap-2">
                <Activity size={16} className="text-primary" /> Loại Báo cáo
              </label>
              <select 
                value={reportType}
                onChange={e => setReportType(e.target.value)}
                className="w-full h-12 px-4 bg-slate-50 dark:bg-slate-900/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-colors"
              >
                <option value="FARM_OVERVIEW">Tổng quan Nông trại</option>
                <option value="CULTIVATION_ACTIVITY">Hoạt động Canh tác (Nhật ký)</option>
              </select>
            </div>

            {/* Format */}
            <div className="space-y-2">
              <label className="text-sm font-semibold flex items-center gap-2">
                <FileText size={16} className="text-primary" /> Định dạng
              </label>
              <select 
                value={format}
                onChange={e => setFormat(e.target.value)}
                className="w-full h-12 px-4 bg-slate-50 dark:bg-slate-900/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-colors"
              >
                <option value="PDF">PDF Document (.pdf)</option>
                <option value="CSV">Excel / CSV (.csv)</option>
              </select>
            </div>

            {/* Date Range */}
            <div className="space-y-2">
              <label className="text-sm font-semibold flex items-center gap-2">
                <Calendar size={16} className="text-primary" /> Từ ngày
              </label>
              <input 
                type="date"
                value={fromDate}
                onChange={e => setFromDate(e.target.value)}
                required
                className="w-full h-12 px-4 bg-slate-50 dark:bg-slate-900/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-colors"
              />
            </div>
            
            <div className="space-y-2">
              <label className="text-sm font-semibold flex items-center gap-2">
                <Calendar size={16} className="text-primary" /> Đến ngày
              </label>
              <input 
                type="date"
                value={toDate}
                onChange={e => setToDate(e.target.value)}
                required
                className="w-full h-12 px-4 bg-slate-50 dark:bg-slate-900/50 border border-border/50 rounded-xl focus:outline-none focus:ring-2 focus:ring-primary/50 text-sm transition-colors"
              />
            </div>
          </div>

          <div className="pt-6 border-t border-border/50 flex justify-end">
            <button 
              type="submit"
              disabled={isExporting}
              className="bg-primary hover:bg-primary-hover disabled:bg-primary/50 text-white px-8 py-3 rounded-xl shadow-md shadow-primary/20 transition-colors flex items-center gap-2 font-medium"
            >
              {isExporting ? (
                <>
                  <div className="w-5 h-5 border-2 border-white/30 border-t-white rounded-full motion-safe:animate-spin" />
                  Đang tạo file…
                </>
              ) : (
                <>
                  <Download size={18} />
                  Xuất Báo cáo
                </>
              )}
            </button>
          </div>
        </form>
      </motion.div>
    </div>
  );
}
