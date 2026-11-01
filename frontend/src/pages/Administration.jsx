import React, { useMemo } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Users, UserCheck, Map, ShieldCheck, ChevronRight, Settings, BarChart3 } from 'lucide-react';
import { cn } from '../lib/utils';
import UserManagement from './UserManagement.jsx';
import Staff from './Staff.jsx';
import FarmManagement from './FarmManagement.jsx';
import EvaluationDashboard from './EvaluationDashboard.jsx';

export default function Administration() {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const userRole = localStorage.getItem('userRole') || 'FARMER';
  const isAdmin = userRole === 'ADMIN';
  const isManager = userRole === 'FARM_MANAGER';
  const isFarmer = userRole === 'FARMER';

  // Define tab definitions with RBAC permissions
  const tabs = useMemo(() => [
    {
      id: 'users',
      label: 'Người dùng',
      shortLabel: 'Users',
      description: 'Quản lý tài khoản, phân quyền RBAC và trạng thái kích hoạt',
      icon: Users,
      allowed: isAdmin,
    },
    {
      id: 'staff',
      label: 'Nhân công',
      shortLabel: 'Staff',
      description: 'Phân công nhân sự theo nông trại và quản lý hồ sơ lao động',
      icon: UserCheck,
      allowed: isAdmin || isManager,
    },
    {
      id: 'farms',
      label: 'Nông trại',
      shortLabel: 'Farms',
      description: 'Danh sách nông trại, định vị tọa độ, thửa đất và cây trồng',
      icon: Map,
      allowed: isAdmin || isManager || isFarmer,
    },
    {
      id: 'evaluation',
      label: 'Đánh giá AI & RAG',
      shortLabel: 'Evaluation',
      description: 'Bảng điều khiển đánh giá thực nghiệm No-RAG vs Basic RAG vs Agentic RAG, chẩn đoán lỗi, thanh tra truy xuất và kiểm định thống kê',
      icon: BarChart3,
      allowed: isAdmin || isManager,
    },
  ], [isAdmin, isManager, isFarmer]);

  // Determine active tab: query param `tab` or first permitted tab
  const activeTabParam = searchParams.get('tab');
  const availableTabs = tabs.filter(t => t.allowed);

  const activeTab = useMemo(() => {
    const found = availableTabs.find(t => t.id === activeTabParam);
    if (found) return found.id;
    return availableTabs[0]?.id || 'farms';
  }, [availableTabs, activeTabParam]);

  const handleSelectTab = (tabId) => {
    setSearchParams({ tab: tabId });
  };

  const currentTabObj = tabs.find(t => t.id === activeTab);

  return (
    <div className="space-y-6">
      {/* Header & Breadcrumb */}
      <div className="bg-card/70 backdrop-blur-md border border-border/60 rounded-2xl p-5 shadow-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            {/* Breadcrumb */}
            <div className="flex items-center gap-2 text-xs text-muted-foreground mb-2">
              <span className="flex items-center gap-1.5 font-medium">
                <Settings size={14} className="text-primary" />
                Hệ thống
              </span>
              <ChevronRight size={12} />
              <span className="font-semibold text-foreground">Quản lý hệ thống</span>
              {currentTabObj && (
                <>
                  <ChevronRight size={12} />
                  <span className="text-primary font-medium">{currentTabObj.label}</span>
                </>
              )}
            </div>

            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center font-bold">
                <ShieldCheck size={22} />
              </div>
              <div>
                <h1 className="text-2xl font-bold tracking-tight text-foreground">
                  Quản lý hệ thống
                </h1>
                <p className="text-xs text-muted-foreground mt-0.5">
                  Quản trị tập trung người dùng, phân công nhân công, danh mục nông trại và đánh giá khoa học AI/RAG
                </p>
              </div>
            </div>
          </div>

          {/* Role badge indicator */}
          <div className="flex items-center gap-2 self-start sm:self-auto">
            <span className="text-xs text-muted-foreground">Vai trò của bạn:</span>
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-primary/10 text-primary border border-primary/20">
              {isAdmin ? 'Quản trị viên (Admin)' : isManager ? 'Quản lý trang trại' : isFarmer ? 'Nông dân' : userRole}
            </span>
          </div>
        </div>

        {/* Tab Navigation Bar */}
        <div className="mt-6 border-t border-border/40 pt-4">
          <div className="flex items-center gap-2 overflow-x-auto pb-1 no-scrollbar">
            {availableTabs.map((tab) => {
              const Icon = tab.icon;
              const isActive = tab.id === activeTab;
              return (
                <button
                  key={tab.id}
                  onClick={() => handleSelectTab(tab.id)}
                  className={cn(
                    "flex items-center gap-2.5 px-4 py-2.5 rounded-xl font-medium text-sm transition-all whitespace-nowrap cursor-pointer",
                    isActive
                      ? "bg-primary text-primary-foreground shadow-sm shadow-primary/25"
                      : "bg-muted/50 hover:bg-muted text-muted-foreground hover:text-foreground border border-border/40"
                  )}
                >
                  <Icon size={16} />
                  <span>{tab.label}</span>
                  {isActive && (
                    <span className="w-1.5 h-1.5 rounded-full bg-primary-foreground animate-pulse" />
                  )}
                </button>
              );
            })}
          </div>
          {currentTabObj && (
            <p className="text-xs text-muted-foreground mt-2 pl-1">
              {currentTabObj.description}
            </p>
          )}
        </div>
      </div>

      {/* Tab Content Display */}
      <div className="transition-all">
        {activeTab === 'users' && (
          isAdmin ? (
            <UserManagement />
          ) : (
            <div className="p-8 text-center bg-card rounded-2xl border border-border/60">
              <p className="text-danger font-medium">Bạn không có quyền truy cập tab Quản lý người dùng.</p>
            </div>
          )
        )}

        {activeTab === 'staff' && (
          (isAdmin || isManager) ? (
            <Staff />
          ) : (
            <div className="p-8 text-center bg-card rounded-2xl border border-border/60">
              <p className="text-danger font-medium">Bạn không có quyền truy cập tab Quản lý nhân công.</p>
            </div>
          )
        )}

        {activeTab === 'farms' && (
          <FarmManagement />
        )}

        {activeTab === 'evaluation' && (
          (isAdmin || isManager) ? (
            <EvaluationDashboard />
          ) : (
            <div className="p-8 text-center bg-card rounded-2xl border border-border/60">
              <p className="text-danger font-medium">Bạn không có quyền truy cập tab Đánh giá AI & RAG.</p>
            </div>
          )
        )}
      </div>
    </div>
  );
}
