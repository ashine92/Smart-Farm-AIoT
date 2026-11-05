import React, { useState, useEffect } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ListChecks, FileText } from 'lucide-react';
import VietGAPRecords from './VietGAPRecords.jsx';
import Reports from './Reports.jsx';

export default function CultivationRecords() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialTab = searchParams.get('tab') === 'reports' ? 'reports' : 'vietgap';
  const [activeTab, setActiveTab] = useState(initialTab);

  useEffect(() => {
    const tabFromUrl = searchParams.get('tab');
    if (tabFromUrl === 'reports') {
      setActiveTab('reports');
    } else if (tabFromUrl === 'vietgap') {
      setActiveTab('vietgap');
    }
  }, [searchParams]);

  const handleTabChange = (tabKey) => {
    setActiveTab(tabKey);
    setSearchParams({ tab: tabKey });
  };

  return (
    <div className="space-y-6">
      {/* Consolidated Header Tab Switcher */}
      <div className="bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-xl p-2 shadow-sm">
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => handleTabChange('vietgap')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-lg font-medium text-sm transition-all ${
              activeTab === 'vietgap'
                ? 'bg-emerald-600 text-white shadow'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <ListChecks className="w-4 h-4" />
            <span>Nhật ký VietGAP (Phụ lục C.1 - C.4)</span>
          </button>

          <button
            onClick={() => handleTabChange('reports')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-lg font-medium text-sm transition-all ${
              activeTab === 'reports'
                ? 'bg-emerald-600 text-white shadow'
                : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800'
            }`}
          >
            <FileText className="w-4 h-4" />
            <span>Báo cáo Canh tác & Xuất file</span>
          </button>
        </div>
      </div>

      {/* Tab Contents */}
      <div>
        {activeTab === 'vietgap' && <VietGAPRecords />}
        {activeTab === 'reports' && <Reports />}
      </div>
    </div>
  );
}

