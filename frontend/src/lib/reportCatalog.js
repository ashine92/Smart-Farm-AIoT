export const REPORT_CATEGORIES = [
  { id: 'ALL', label: 'Tất cả (23)' },
  { id: 'OVERVIEW', label: 'Tổng quan (2)' },
  { id: 'PRODUCTION', label: 'Sản xuất (6)' },
  { id: 'FINANCIAL', label: 'Tài chính (6)' },
  { id: 'ENVIRONMENT_IOT', label: 'Môi trường — IoT (4)' },
  { id: 'AI_CAMERA', label: 'Camera AI (2)' },
  { id: 'TRACEABILITY', label: 'Truy xuất (3)' },
];

export const CATEGORY_COLORS = {
  OVERVIEW: 'bg-blue-500/10 text-blue-500 border-blue-500/20',
  PRODUCTION: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/20',
  FINANCIAL: 'bg-amber-500/10 text-amber-500 border-amber-500/20',
  ENVIRONMENT_IOT: 'bg-teal-500/10 text-teal-500 border-teal-500/20',
  AI_CAMERA: 'bg-purple-500/10 text-purple-500 border-purple-500/20',
  TRACEABILITY: 'bg-cyan-500/10 text-cyan-500 border-cyan-500/20',
};

export const DATA_PERIODS = [
  { value: 'YESTERDAY', label: 'Ngày hôm qua' },
  { value: 'PREVIOUS_WEEK', label: 'Tuần trước' },
  { value: 'PREVIOUS_MONTH', label: 'Tháng trước' },
  { value: 'PREVIOUS_QUARTER', label: 'Quý trước' },
];

export const FREQUENCIES = [
  { value: 'DAILY', label: 'Hằng ngày' },
  { value: 'WEEKLY', label: 'Hằng tuần' },
  { value: 'MONTHLY', label: 'Hằng tháng' },
  { value: 'QUARTERLY', label: 'Hằng quý' },
];
