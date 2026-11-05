import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Bell, ShieldAlert, UserCheck, Sliders, Cpu, FileCheck, AlertOctagon,
  Save, RotateCcw, Check, AlertTriangle, Moon, Volume2, Globe, Clock,
  Smartphone, Mail, Send, CheckCircle2, Info, ChevronRight, RefreshCw,
  Lock, Sparkles, Filter
} from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';
import { cn } from '../lib/utils';

const SETTING_GROUPS = [
  { id: 'alarm', label: 'Cảnh báo cảm biến (Alarm)', icon: ShieldAlert, desc: 'Cấp độ, sự kiện kích hoạt, thời gian chờ & giờ yên tĩnh' },
  { id: 'alarm_assignment', label: 'Phân công xử lý (Assignment)', icon: UserCheck, desc: 'Sự kiện phân công, bàn giao, xử lý & bộ lọc trang trại' },
  { id: 'general', label: 'Cài đặt chung (General)', icon: Sliders, desc: 'Bật/tắt thông báo, âm thanh, múi giờ, ngôn ngữ & email tóm tắt' },
  { id: 'usage_limit', label: 'Giới hạn tài nguyên (Usage)', icon: Cpu, desc: 'Ngưỡng cảnh báo Token AI, hạn mức API & chi phí đám mây' },
  { id: 'report_generated', label: 'Báo cáo canh tác (Reports)', icon: FileCheck, desc: 'Trạng thái xuất báo cáo, thông báo link tải & quyền truy cập' },
  { id: 'task_failure', label: 'Tác vụ thất bại (Failures)', icon: AlertOctagon, desc: 'Cảnh báo lỗi suy luận AI, RAG ingestion, phân tích tài liệu & nền' },
];

export default function NotificationSettings() {
  const [activeGroup, setActiveGroup] = useState('alarm');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [resetting, setResetting] = useState(false);
  
  // Persistent DB state and local dirty state
  const [serverSettings, setServerSettings] = useState(null);
  const [formData, setFormData] = useState(null);

  const fetchSettings = useCallback(async () => {
    try {
      setLoading(true);
      const res = await api.get('/notifications/settings');
      const data = res?.data || res;
      setServerSettings(data);
      setFormData(JSON.parse(JSON.stringify(data)));
    } catch (err) {
      console.error('Failed to load notification settings:', err);
      toast.error('Không thể tải cấu hình thông báo');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSettings();
  }, [fetchSettings]);

  // Dirty state tracking
  const isDirty = useMemo(() => {
    if (!serverSettings || !formData) return false;
    return JSON.stringify(serverSettings) !== JSON.stringify(formData);
  }, [serverSettings, formData]);

  const handleSave = async () => {
    if (!formData) return;
    try {
      setSaving(true);
      const payload = {
        alarm: formData.alarm,
        alarm_assignment: formData.alarm_assignment,
        general: formData.general,
        usage_limit: formData.usage_limit,
        report_generated: formData.report_generated,
        task_failure: formData.task_failure,
      };
      const res = await api.patch('/notifications/settings', payload);
      const updated = res?.data || res;
      setServerSettings(updated);
      setFormData(JSON.parse(JSON.stringify(updated)));
      toast.success('Đã lưu cấu hình thông báo thành công!');
    } catch (err) {
      console.error('Save error:', err);
      toast.error(err.response?.data?.detail || 'Lỗi khi lưu cấu hình');
    } finally {
      setSaving(false);
    }
  };

  const handleReset = async () => {
    if (!window.confirm('Bạn có chắc chắn muốn đặt lại tất cả cài đặt thông báo về mặc định hệ thống?')) {
      return;
    }
    try {
      setResetting(true);
      const res = await api.post('/notifications/settings/reset');
      const resetData = res?.data || res;
      setServerSettings(resetData);
      setFormData(JSON.parse(JSON.stringify(resetData)));
      toast.success('Đã khôi phục cài đặt thông báo mặc định!');
    } catch (err) {
      console.error('Reset error:', err);
      toast.error('Lỗi khi khôi phục mặc định');
    } finally {
      setResetting(false);
    }
  };

  if (loading || !formData) {
    return (
      <div className="flex flex-col items-center justify-center p-12 space-y-3 bg-card/60 backdrop-blur-md rounded-2xl border border-border/50">
        <RefreshCw className="w-8 h-8 text-primary animate-spin" />
        <p className="text-sm text-muted-foreground">Đang tải cấu hình thông báo...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Action Header & Dirty Notification */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 bg-card/70 backdrop-blur-md p-4 rounded-2xl border border-border/60">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-primary/10 text-primary flex items-center justify-center font-bold">
            <Sliders size={20} />
          </div>
          <div>
            <h2 className="text-lg font-bold text-foreground">Tùy biến Cấu hình Thông báo</h2>
            <p className="text-xs text-muted-foreground">
              Quản lý kênh phân phối (In-app, Email, Web Push), độ nhạy cảnh báo và giới hạn hệ thống
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {isDirty && (
            <span className="flex items-center gap-1.5 text-xs text-amber-500 bg-amber-500/10 px-3 py-1.5 rounded-lg font-medium border border-amber-500/20 animate-pulse">
              <AlertTriangle size={14} /> Có thay đổi chưa lưu
            </span>
          )}
          <button
            type="button"
            onClick={handleReset}
            disabled={resetting || saving}
            className="flex items-center gap-1.5 px-3 py-2 text-xs font-semibold rounded-lg border border-border/60 bg-muted/40 hover:bg-muted text-muted-foreground hover:text-foreground transition-all cursor-pointer"
          >
            <RotateCcw size={14} className={resetting ? "animate-spin" : ""} />
            <span>Mặc định</span>
          </button>
          <button
            type="button"
            onClick={handleSave}
            disabled={!isDirty || saving}
            className={cn(
              "flex items-center gap-1.5 px-4 py-2 text-xs font-bold rounded-lg transition-all shadow-sm cursor-pointer",
              isDirty
                ? "bg-primary text-primary-foreground hover:bg-primary/90 shadow-primary/20"
                : "bg-muted text-muted-foreground cursor-not-allowed opacity-60"
            )}
          >
            <Save size={14} className={saving ? "animate-spin" : ""} />
            <span>{saving ? 'Đang lưu...' : 'Lưu thay đổi'}</span>
          </button>
        </div>
      </div>

      {/* Main 2-column Layout: Sidebar Navigation + Group Config Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Navigation Pills */}
        <div className="lg:col-span-4 space-y-2">
          {SETTING_GROUPS.map((g) => {
            const Icon = g.icon;
            const isActive = activeGroup === g.id;
            return (
              <button
                key={g.id}
                type="button"
                onClick={() => setActiveGroup(g.id)}
                className={cn(
                  "w-full text-left p-3.5 rounded-xl border transition-all flex items-start gap-3 cursor-pointer",
                  isActive
                    ? "bg-primary/10 border-primary/40 text-primary shadow-sm"
                    : "bg-card/60 hover:bg-card border-border/50 text-foreground"
                )}
              >
                <div className={cn(
                  "w-9 h-9 rounded-lg flex items-center justify-center shrink-0 mt-0.5",
                  isActive ? "bg-primary text-white" : "bg-muted text-muted-foreground"
                )}>
                  <Icon size={18} />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="font-semibold text-xs sm:text-sm tracking-tight truncate">{g.label}</div>
                  <div className="text-[11px] text-muted-foreground line-clamp-2 mt-0.5">{g.desc}</div>
                </div>
                {isActive && <ChevronRight size={16} className="text-primary shrink-0 self-center" />}
              </button>
            );
          })}
        </div>

        {/* Right Settings Configuration Card */}
        <div className="lg:col-span-8 bg-card/70 backdrop-blur-md rounded-2xl border border-border/60 p-6 shadow-sm">
          <AnimatePresence mode="wait">
            <motion.div
              key={activeGroup}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.15 }}
            >
              {/* GROUP 1: ALARM NOTIFICATIONS */}
              {activeGroup === 'alarm' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Cấu hình Cảnh báo Cảm biến (Alarm)</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Tùy chỉnh kênh nhận tin theo cấp độ nghiêm trọng, sự kiện kích hoạt và thời gian làm mát.
                    </p>
                  </div>

                  {/* Severity Levels Table */}
                  <div className="space-y-3">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Kênh nhận theo cấp độ nghiêm trọng
                    </label>
                    <div className="rounded-xl border border-border/60 overflow-hidden">
                      <div className="grid grid-cols-12 bg-muted/40 p-3 text-xs font-semibold text-muted-foreground border-b border-border/60">
                        <div className="col-span-5">Cấp độ cảnh báo</div>
                        <div className="col-span-7 flex justify-around">
                          <span>In-app</span>
                          <span>Email</span>
                          <span>Web Push</span>
                        </div>
                      </div>

                      {['critical', 'major', 'minor', 'warning'].map((lvl) => {
                        const labels = {
                          critical: { name: 'Nguy cấp (Critical)', color: 'text-red-500' },
                          major: { name: 'Nghiêm trọng (Major)', color: 'text-orange-500' },
                          minor: { name: 'Đáng chú ý (Minor)', color: 'text-amber-500' },
                          warning: { name: 'Cảnh báo (Warning)', color: 'text-blue-500' },
                        };
                        return (
                          <div key={lvl} className="grid grid-cols-12 p-3 text-xs items-center border-b border-border/40 last:border-b-0 hover:bg-muted/20">
                            <div className={cn("col-span-5 font-semibold", labels[lvl].color)}>
                              {labels[lvl].name}
                            </div>
                            <div className="col-span-7 flex justify-around">
                              {['in_app', 'email', 'web_push'].map((ch) => (
                                <input
                                  key={ch}
                                  type="checkbox"
                                  checked={formData.alarm?.[lvl]?.[ch] ?? false}
                                  onChange={(e) => {
                                    setFormData(prev => ({
                                      ...prev,
                                      alarm: {
                                        ...prev.alarm,
                                        [lvl]: {
                                          ...prev.alarm[lvl],
                                          [ch]: e.target.checked
                                        }
                                      }
                                    }));
                                  }}
                                  className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                                />
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Trigger Events */}
                  <div className="space-y-3">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Sự kiện kích hoạt thông báo
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {[
                        { key: 'created', label: 'Cảnh báo mới phát sinh' },
                        { key: 'severity_changed', label: 'Cấp độ cảnh báo thay đổi' },
                        { key: 'acknowledged', label: 'Đã có người tiếp nhận (Ack)' },
                        { key: 'cleared', label: 'Cảnh báo đã được giải tỏa' },
                      ].map((ev) => (
                        <label key={ev.key} className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer hover:bg-muted/30">
                          <input
                            type="checkbox"
                            checked={formData.alarm?.events?.[ev.key] ?? true}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                alarm: {
                                  ...prev.alarm,
                                  events: {
                                    ...prev.alarm.events,
                                    [ev.key]: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">{ev.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  {/* Cooldown & Quiet Hours */}
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-border/40">
                    <div>
                      <label className="block text-xs font-semibold text-foreground mb-1">
                        Thời gian chờ giữa 2 lần báo lặp (Cooldown)
                      </label>
                      <div className="flex items-center gap-2">
                        <input
                          type="number"
                          min="1"
                          max="1440"
                          value={formData.alarm?.cooldown_minutes || 15}
                          onChange={(e) => {
                            const val = parseInt(e.target.value) || 15;
                            setFormData(prev => ({
                              ...prev,
                              alarm: { ...prev.alarm, cooldown_minutes: val }
                            }));
                          }}
                          className="w-24 px-3 py-1.5 text-xs rounded-lg border border-border bg-card text-foreground"
                        />
                        <span className="text-xs text-muted-foreground">phút</span>
                      </div>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <label className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                          <Moon size={14} className="text-indigo-400" /> Giờ yên tĩnh (Quiet Hours)
                        </label>
                        <input
                          type="checkbox"
                          checked={formData.alarm?.quiet_hours_enabled ?? false}
                          onChange={(e) => {
                            setFormData(prev => ({
                              ...prev,
                              alarm: { ...prev.alarm, quiet_hours_enabled: e.target.checked }
                            }));
                          }}
                          className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                        />
                      </div>
                      {formData.alarm?.quiet_hours_enabled && (
                        <div className="flex items-center gap-2 text-xs">
                          <input
                            type="time"
                            value={formData.alarm?.quiet_hours_start || '22:00'}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                alarm: { ...prev.alarm, quiet_hours_start: e.target.value }
                              }));
                            }}
                            className="px-2 py-1 rounded border border-border bg-card text-foreground"
                          />
                          <span className="text-muted-foreground">đến</span>
                          <input
                            type="time"
                            value={formData.alarm?.quiet_hours_end || '06:00'}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                alarm: { ...prev.alarm, quiet_hours_end: e.target.value }
                              }));
                            }}
                            className="px-2 py-1 rounded border border-border bg-card text-foreground"
                          />
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* GROUP 2: ALARM ASSIGNMENT */}
              {activeGroup === 'alarm_assignment' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Phân công & Điều phối Xử lý Cảnh báo</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Nhận thông báo khi bạn hoặc đồng nghiệp được giao nhiệm vụ xử lý cảnh báo tại trang trại.
                    </p>
                  </div>

                  <div className="space-y-3">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Sự kiện phân công
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {[
                        { key: 'assigned_to_me', label: 'Cảnh báo được phân công cho tôi' },
                        { key: 'assigned_to_other', label: 'Cảnh báo phân công cho thành viên khác' },
                        { key: 'reassigned', label: 'Cảnh báo được chuyển giao lại' },
                        { key: 'unassigned', label: 'Hủy phân công cảnh báo' },
                        { key: 'acknowledged_by_assignee', label: 'Người được giao đã xác nhận tiếp nhận' },
                        { key: 'resolved', label: 'Cảnh báo đã được giải quyết xong' },
                        { key: 'overdue', label: 'Cảnh báo quá hạn xử lý (Overdue SLA)' },
                      ].map((item) => (
                        <label key={item.key} className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer hover:bg-muted/30">
                          <input
                            type="checkbox"
                            checked={formData.alarm_assignment?.events?.[item.key] ?? true}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                alarm_assignment: {
                                  ...prev.alarm_assignment,
                                  events: {
                                    ...prev.alarm_assignment.events,
                                    [item.key]: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">{item.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2 pt-2 border-t border-border/40">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Kênh thông báo phân công
                    </label>
                    <div className="flex gap-4">
                      {['in_app', 'email', 'web_push'].map((ch) => (
                        <label key={ch} className="flex items-center gap-2 text-xs font-medium cursor-pointer">
                          <input
                            type="checkbox"
                            checked={formData.alarm_assignment?.channels?.[ch] ?? false}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                alarm_assignment: {
                                  ...prev.alarm_assignment,
                                  channels: {
                                    ...prev.alarm_assignment.channels,
                                    [ch]: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                          <span className="capitalize">{ch.replace('_', ' ')}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* GROUP 3: GENERAL SETTINGS */}
              {activeGroup === 'general' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Cài đặt Thông báo Chung (General)</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Quản lý công tắc chính, ngôn ngữ, múi giờ, âm báo và tần suất nhận email tóm tắt.
                    </p>
                  </div>

                  <div className="flex items-center justify-between p-4 rounded-xl border border-primary/20 bg-primary/5">
                    <div>
                      <div className="text-sm font-bold text-foreground">Bật toàn bộ hệ thống thông báo</div>
                      <div className="text-xs text-muted-foreground">Tắt mục này sẽ tạm dừng mọi thông báo đẩy tới tài khoản của bạn</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={formData.general?.enabled ?? true}
                      onChange={(e) => {
                        setFormData(prev => ({
                          ...prev,
                          general: { ...prev.general, enabled: e.target.checked }
                        }));
                      }}
                      className="w-5 h-5 rounded text-primary focus:ring-primary cursor-pointer"
                    />
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <label className="block text-xs font-semibold text-foreground mb-1.5 flex items-center gap-1.5">
                        <Volume2 size={14} /> Âm thanh thông báo
                      </label>
                      <select
                        value={formData.general?.sound_theme || 'default'}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            general: { ...prev.general, sound_theme: e.target.value }
                          }));
                        }}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-border bg-card text-foreground"
                      >
                        <option value="default">Mặc định (Chime)</option>
                        <option value="subtle">Nhẹ nhàng (Subtle)</option>
                        <option value="alarm">Chuông dồn dập (High Alert)</option>
                        <option value="none">Tắt âm thanh</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-foreground mb-1.5 flex items-center gap-1.5">
                        <Globe size={14} /> Ngôn ngữ hiển thị
                      </label>
                      <select
                        value={formData.general?.language || 'vi'}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            general: { ...prev.general, language: e.target.value }
                          }));
                        }}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-border bg-card text-foreground"
                      >
                        <option value="vi">Tiếng Việt (vi-VN)</option>
                        <option value="en">English (en-US)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-foreground mb-1.5 flex items-center gap-1.5">
                        <Clock size={14} /> Múi giờ
                      </label>
                      <select
                        value={formData.general?.timezone || 'Asia/Ho_Chi_Minh'}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            general: { ...prev.general, timezone: e.target.value }
                          }));
                        }}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-border bg-card text-foreground"
                      >
                        <option value="Asia/Ho_Chi_Minh">Việt Nam (GMT+7)</option>
                        <option value="Asia/Bangkok">Bangkok (GMT+7)</option>
                        <option value="UTC">UTC (GMT+0)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-foreground mb-1.5 flex items-center gap-1.5">
                        <Mail size={14} /> Email tổng hợp (Digest)
                      </label>
                      <select
                        value={formData.general?.digest_frequency || 'none'}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            general: { ...prev.general, digest_frequency: e.target.value }
                          }));
                        }}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-border bg-card text-foreground"
                      >
                        <option value="none">Không gửi tóm tắt (Real-time only)</option>
                        <option value="daily">Mỗi ngày 1 lần (07:00 sáng)</option>
                        <option value="weekly">Mỗi tuần 1 lần (Thứ Hai)</option>
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {/* GROUP 4: USAGE LIMIT */}
              {activeGroup === 'usage_limit' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Giới hạn Tài nguyên & Hạn mức (Usage Limit)</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Cảnh báo sớm khi mức tiêu thụ Token AI, dung lượng IoT hoặc hạn mức API vượt ngưỡng.
                    </p>
                  </div>

                  <div className="space-y-4">
                    {[
                      { key: 'ai_tokens', label: 'AI Token Usage (Azure GPT / Ollama)', defaultThresholds: [70, 85, 95, 100] },
                      { key: 'request_quota', label: 'API Request Quota (ThingsBoard & Backend)', defaultThresholds: [85, 100] },
                      { key: 'cloud_spending', label: 'Ngân sách Đám mây (Monthly Budget)', defaultThresholds: [80, 95, 100] },
                      { key: 'telemetry_quota', label: 'Dung lượng Lưu trữ Dữ liệu Cảm biến', defaultThresholds: [90, 100] },
                    ].map((item) => (
                      <div key={item.key} className="p-4 rounded-xl border border-border/50 bg-card/40 space-y-2">
                        <div className="flex items-center justify-between">
                          <label className="text-xs font-bold text-foreground">{item.label}</label>
                          <input
                            type="checkbox"
                            checked={formData.usage_limit?.[item.key]?.enabled ?? true}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                usage_limit: {
                                  ...prev.usage_limit,
                                  [item.key]: {
                                    ...prev.usage_limit[item.key],
                                    enabled: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                        </div>
                        {formData.usage_limit?.[item.key]?.enabled && (
                          <div className="flex items-center gap-2 pt-1 text-xs text-muted-foreground">
                            <span>Ngưỡng cảnh báo:</span>
                            {(formData.usage_limit?.[item.key]?.thresholds || item.defaultThresholds).map((th) => (
                              <span key={th} className="px-2 py-0.5 bg-primary/10 text-primary font-mono font-bold rounded">
                                {th}%
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* GROUP 5: REPORT GENERATED */}
              {activeGroup === 'report_generated' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Thông báo Xuất Báo cáo Canh tác</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Theo dõi tiến trình lập báo cáo VietGAP, phân tích FAO-56 và nhận đường link tải tức thời.
                    </p>
                  </div>

                  <div className="space-y-3">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Trạng thái báo cáo cần thông báo
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {[
                        { key: 'queued', label: 'Báo cáo đã đưa vào hàng đợi xử lý' },
                        { key: 'processing', label: 'Đang trích xuất dữ liệu & tính toán' },
                        { key: 'generated_successfully', label: 'Xuất báo cáo thành công' },
                        { key: 'failed', label: 'Xuất báo cáo thất bại' },
                        { key: 'ready_for_download', label: 'Đã sẵn sàng tải xuống (Download ready)' },
                      ].map((item) => (
                        <label key={item.key} className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer hover:bg-muted/30">
                          <input
                            type="checkbox"
                            checked={formData.report_generated?.events?.[item.key] ?? false}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                report_generated: {
                                  ...prev.report_generated,
                                  events: {
                                    ...prev.report_generated.events,
                                    [item.key]: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">{item.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="p-4 rounded-xl border border-border/40 bg-muted/20 flex items-center justify-between">
                    <div>
                      <div className="text-xs font-bold text-foreground">Tự động đính kèm liên kết tải trực tiếp</div>
                      <div className="text-[11px] text-muted-foreground">Nhấp vào thông báo sẽ mở file PDF/Excel ngay lập tức</div>
                    </div>
                    <input
                      type="checkbox"
                      checked={formData.report_generated?.auto_download_link ?? true}
                      onChange={(e) => {
                        setFormData(prev => ({
                          ...prev,
                          report_generated: {
                            ...prev.report_generated,
                            auto_download_link: e.target.checked
                          }
                        }));
                      }}
                      className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                    />
                  </div>
                </div>
              )}

              {/* GROUP 6: TASK PROCESSING FAILURE */}
              {activeGroup === 'task_failure' && (
                <div className="space-y-6">
                  <div>
                    <h3 className="text-base font-bold text-foreground">Cảnh báo Tác vụ Nền & AI Thất bại</h3>
                    <p className="text-xs text-muted-foreground mt-0.5">
                      Giám sát độ tin cậy của pipeline xử lý tri thức RAG, mô hình học máy và đồng bộ thiết bị.
                    </p>
                  </div>

                  <div className="space-y-3">
                    <label className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                      Loại tác vụ nền cần theo dõi
                    </label>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {[
                        { key: 'ai_inference', label: 'Suy luận AI Agent & LLM Tool Calling' },
                        { key: 'rag_ingestion', label: 'Nạp tài liệu RAG & vector hóa Qdrant' },
                        { key: 'doc_parsing', label: 'Document Intelligence & bóc tách PDF' },
                        { key: 'embeddings', label: 'Mô hình Embedding (bge-m3 / text-embedding)' },
                        { key: 'sync', label: 'Đồng bộ hóa dữ liệu ThingsBoard Cloud' },
                        { key: 'telemetry_background', label: 'Tác vụ kiểm tra vi khí hậu định kỳ' },
                      ].map((task) => (
                        <label key={task.key} className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer hover:bg-muted/30">
                          <input
                            type="checkbox"
                            checked={formData.task_failure?.tasks?.[task.key] ?? true}
                            onChange={(e) => {
                              setFormData(prev => ({
                                ...prev,
                                task_failure: {
                                  ...prev.task_failure,
                                  tasks: {
                                    ...prev.task_failure.tasks,
                                    [task.key]: e.target.checked
                                  }
                                }
                              }));
                            }}
                            className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                          />
                          <span className="text-xs font-medium text-foreground">{task.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-border/40">
                    <label className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={formData.task_failure?.alert_on_retry ?? false}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            task_failure: { ...prev.task_failure, alert_on_retry: e.target.checked }
                          }));
                        }}
                        className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                      />
                      <div>
                        <div className="text-xs font-semibold text-foreground">Báo cả khi tác vụ đang tự thử lại (Retry)</div>
                        <div className="text-[10px] text-muted-foreground">Mặc định chỉ báo khi thất bại hoàn toàn</div>
                      </div>
                    </label>

                    <label className="flex items-center gap-2.5 p-3 rounded-xl border border-border/50 bg-card/40 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={formData.task_failure?.sanitize_error_details ?? true}
                        onChange={(e) => {
                          setFormData(prev => ({
                            ...prev,
                            task_failure: { ...prev.task_failure, sanitize_error_details: e.target.checked }
                          }));
                        }}
                        className="w-4 h-4 rounded text-primary focus:ring-primary cursor-pointer"
                      />
                      <div>
                        <div className="text-xs font-semibold text-foreground">Lọc bỏ mã bí mật & Stack trace (Bảo mật)</div>
                        <div className="text-[10px] text-muted-foreground">Ẩn API key và traceback nhạy cảm khỏi thông báo</div>
                      </div>
                    </label>
                  </div>
                </div>
              )}
            </motion.div>
          </AnimatePresence>
        </div>
      </div>
    </div>
  );
}

