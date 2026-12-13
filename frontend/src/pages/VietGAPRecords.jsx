import React, { useState, useEffect, useCallback } from 'react';
import {
  FileText, Download, Printer, Plus, CheckCircle2, AlertTriangle,
  RefreshCw, Filter, Sparkles, ChevronRight, X, Calendar, Layers, ShieldCheck, Trash2, HelpCircle, Edit2
} from 'lucide-react';
import api from '../lib/api';
import toast from 'react-hot-toast';

const C1_INDICATOR_OPTIONS = [
  {
    value: "Kim loại nặng trong đất/giá thể",
    targetType: "SOIL",
    label: "a) Kim loại nặng trong đất/giá thể"
  },
  {
    value: "Kim loại nặng/vi sinh vật trong nước tưới, nước sản xuất rau mầm, nấm và nước sử dụng sau thu hoạch",
    targetType: "WATER",
    label: "b) Kim loại nặng/vi sinh vật trong nước tưới, nước sản xuất rau mầm, nấm và nước sử dụng sau thu hoạch"
  },
  {
    value: "Kim loại nặng, dư lượng thuốc BVTV, vi sinh vật, độc tố vi nấm trong sản phẩm",
    targetType: "PRODUCT",
    label: "c) Kim loại nặng, dư lượng thuốc BVTV, vi sinh vật, độc tố vi nấm trong sản phẩm"
  }
];

export default function VietGAPRecords() {
  const [activeTab, setActiveTab] = useState('c3'); // default C.3 (Production & Sales)
  const [loading, setLoading] = useState(false);
  const [dataRecords, setDataRecords] = useState([]);
  const [headerInfo, setHeaderInfo] = useState(null);
  const [completeness, setCompleteness] = useState(null);
  const [showModal, setShowModal] = useState(false);
  const [editingRecordId, setEditingRecordId] = useState(null);
  const [farms, setFarms] = useState([]);
  const [selectedFarmId, setSelectedFarmId] = useState('');
  const [filterPlot, setFilterPlot] = useState('');
  const [filterStartDate, setFilterStartDate] = useState('');
  const [filterEndDate, setFilterEndDate] = useState('');

  // Form State for Mode B (Modal)
  const [formData, setFormData] = useState({});

  // 1. Fetch available farms
  useEffect(() => {
    api.get('/farms')
      .then(res => {
        const farmList = Array.isArray(res) ? res : (res?.data || res?.items || []);
        setFarms(farmList);
        if (farmList.length > 0 && !selectedFarmId) {
          setSelectedFarmId(farmList[0].id);
        }
      })
      .catch(err => {
        console.error('Failed to fetch farms:', err);
      });
  }, []);

  // 2. Fetch Completeness Audit
  const fetchCompleteness = useCallback(async () => {
    if (!selectedFarmId) return;
    try {
      const res = await api.get(`/vietgap/completeness?farm_id=${selectedFarmId}`);
      const compData = res?.data !== undefined ? res.data : res;
      setCompleteness(compData);
    } catch (e) {
      console.error('Completeness fetch error:', e);
    }
  }, [selectedFarmId]);

  // 3. Fetch Tab Data
  const fetchData = useCallback(async () => {
    if (!selectedFarmId) return;
    setLoading(true);
    try {
      let query = `?farm_id=${selectedFarmId}`;
      if (filterPlot) {
        if (activeTab === 'c1') query += `&target_type=${encodeURIComponent(filterPlot)}`;
        else query += `&plot_reference=${encodeURIComponent(filterPlot)}`;
      }
      if (filterStartDate) query += `&start_date=${filterStartDate}`;
      if (filterEndDate) query += `&end_date=${filterEndDate}`;

      const res = await api.get(`/vietgap/${activeTab}${query}`);
      const raw = res?.data !== undefined ? res.data : res;
      const rows = Array.isArray(raw)
        ? raw
        : (Array.isArray(raw?.rows) ? raw.rows : (Array.isArray(res) ? res : []));

      setDataRecords(rows);
      setHeaderInfo(raw?.header_info || null);
    } catch (err) {
      console.error(`Lỗi tải dữ liệu biểu mẫu ${activeTab.toUpperCase()}:`, err);
      toast.error(`Lỗi tải dữ liệu biểu mẫu ${activeTab.toUpperCase()}`);
      setDataRecords([]);
      setHeaderInfo(null);
    } finally {
      setLoading(false);
    }
  }, [selectedFarmId, activeTab, filterPlot, filterStartDate, filterEndDate]);

  useEffect(() => {
    fetchData();
    fetchCompleteness();
  }, [fetchData, fetchCompleteness]);

  // 4. Export Handlers
  const handleExport = async (format) => {
    if (!selectedFarmId) {
      toast.error('Vui lòng chọn trang trại');
      return;
    }
    const token = localStorage.getItem('accessToken');
    const formCode = activeTab.toUpperCase();
    const url = `/api/v1/vietgap/export/${format}?farm_id=${selectedFarmId}&form_code=${formCode}`;
    try {
      toast.loading(`Đang khởi tạo file ${format.toUpperCase()}...`, { id: 'export' });
      const response = await fetch(url, {
        headers: {
          Authorization: `Bearer ${token}`
        }
      });
      if (!response.ok) throw new Error('Export failed');
      const blob = await response.blob();
      const downloadUrl = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = downloadUrl;
      a.download = `VietGAP_${formCode}_${new Date().toISOString().slice(0, 10)}.${format === 'pdf' ? 'pdf' : 'xlsx'}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      toast.success(`Đã xuất biểu mẫu ${formCode} (${format.toUpperCase()}) thành công!`, { id: 'export' });
    } catch (e) {
      toast.error('Lỗi khi tải file xuất', { id: 'export' });
    }
  };

  const handlePrint = () => {
    window.print();
  };

  // 5. Open Edit Mode for Draft or Existing Record
  const handleOpenEdit = (record) => {
    setEditingRecordId(record.id);
    if (activeTab === 'c1') {
      setFormData({
        evaluation_date: record.evaluation_date || '',
        indicator: record.indicator || 'Kim loại nặng trong đất/giá thể',
        target_type: record.target_type || 'SOIL',
        result_passed: record.result_pass === true,
        cause_and_corrective_action: record.cause_and_corrective_action || '',
        notes: record.notes || '',
      });
    } else if (activeTab === 'c2') {
      setFormData({
        purchase_or_production_date: record.purchase_or_production_date || '',
        material_name: record.material_name || '',
        quantity: record.quantity || '',
        supplier_name_address: record.supplier_name_address || '',
        expiry_date: record.expiry_date || '',
        is_self_produced: Boolean(record.is_self_produced),
        production_ingredients: record.production_ingredients || '',
        processing_method: record.processing_method || '',
        processing_chemicals: record.processing_chemicals || '',
        processor: record.processor || '',
      });
    } else if (activeTab === 'c3') {
      setFormData({
        activity_date: record.activity_date || '',
        product_name_variety: record.product_name_variety || 'Dứa MD2',
        plot_reference: record.plot_reference || 'Lô A1',
        area_m2: record.area_m2 || 10000.0,
        planting_date: record.planting_date || '',
        fertilizer_name: record.fertilizer_name || '',
        fertilizer_quantity: record.fertilizer_quantity || '',
        pesticide_name_and_active_ingredient: record.pesticide_name_and_active_ingredient || '',
        pesticide_concentration_quantity: record.pesticide_concentration_quantity || '',
        pre_harvest_interval: record.pre_harvest_interval ?? '',
        application_reason: record.application_reason || '',
        harvest_quantity: record.harvest_quantity ?? '',
        processing_location_method: record.processing_location_method || '',
        product_dispatch_date: record.product_dispatch_date || '',
        buyer_name_address: record.buyer_name_address || '',
        sold_quantity: record.sold_quantity ?? '',
      });
    } else if (activeTab === 'c4') {
      setFormData({
        product_name: record.product_name || '',
        plot_reference: record.plot_reference || '',
        sale_date: record.sale_date || '',
        sold_quantity_kg: record.sold_quantity_kg ?? '',
        contamination_detected_date: record.contamination_detected_date || '',
        buyer_notification_date: record.buyer_notification_date || '',
        recall_date: record.recall_date || '',
        recalled_quantity_kg: record.recalled_quantity_kg ?? '',
        investigation_results: record.investigation_results || '',
        preventive_actions: record.preventive_actions || '',
      });
    }
    setShowModal(true);
  };

  // 6. Submit Form in Mode B (Modal): isDraft = true (Lưu nháp) vs isDraft = false (Lưu chính thức)
  const handleSubmitForm = async (e, isDraft = false) => {
    if (e && e.preventDefault) e.preventDefault();
    if (!selectedFarmId) {
      toast.error('Vui lòng chọn trang trại');
      return;
    }
    try {
      setLoading(true);
      let payload = {
        is_draft: isDraft,
        verification_status: isDraft ? 'DRAFT' : 'FINALIZED',
      };

      if (activeTab === 'c1') {
        const indVal = formData.indicator || 'Kim loại nặng trong đất/giá thể';
        const matchedOpt = C1_INDICATOR_OPTIONS.find(o => o.value === indVal);
        payload = {
          ...payload,
          evaluation_date: formData.evaluation_date || new Date().toISOString().slice(0, 10),
          target_type: formData.target_type || (matchedOpt ? matchedOpt.targetType : 'SOIL'),
          indicator: indVal,
          result_pass: formData.result_passed === true,
          result_fail: formData.result_passed === false,
          cause_and_corrective_action: formData.cause_and_corrective_action || null,
          notes: formData.notes || null,
          farm_id: selectedFarmId
        };
      } else if (activeTab === 'c2') {
        payload = {
          ...payload,
          purchase_or_production_date: formData.purchase_or_production_date || new Date().toISOString().slice(0, 10),
          material_name: formData.material_name || '',
          quantity: formData.quantity ? `${formData.quantity}` : '',
          supplier_name_address: !formData.is_self_produced ? (formData.supplier_name_address || null) : null,
          expiry_date: formData.expiry_date || null,
          is_self_produced: Boolean(formData.is_self_produced),
          production_ingredients: formData.is_self_produced ? (formData.production_ingredients || null) : null,
          processing_method: formData.is_self_produced ? (formData.processing_method || null) : null,
          processing_chemicals: formData.is_self_produced ? (formData.processing_chemicals || null) : null,
          processor: formData.is_self_produced ? (formData.processor || null) : null,
          farm_id: selectedFarmId
        };
      } else if (activeTab === 'c3') {
        payload = {
          ...payload,
          activity_date: formData.activity_date || new Date().toISOString().slice(0, 10),
          product_name_variety: formData.product_name_variety || 'Dứa MD2',
          plot_reference: formData.plot_reference || 'Lô A1',
          area_m2: parseFloat(formData.area_m2 || 10000.0),
          planting_date: formData.planting_date || null,
          fertilizer_name: formData.fertilizer_name || null,
          fertilizer_quantity: formData.fertilizer_quantity || null,
          pesticide_name_and_active_ingredient: formData.pesticide_name_and_active_ingredient || null,
          pesticide_concentration_quantity: formData.pesticide_concentration_quantity || null,
          pre_harvest_interval: formData.pre_harvest_interval ? parseInt(formData.pre_harvest_interval) : null,
          application_reason: formData.application_reason || null,
          harvest_quantity: formData.harvest_quantity ? parseFloat(formData.harvest_quantity) : null,
          processing_location_method: formData.processing_location_method || null,
          product_dispatch_date: formData.product_dispatch_date || null,
          buyer_name_address: formData.buyer_name_address || null,
          sold_quantity: (formData.sold_quantity !== undefined && formData.sold_quantity !== '' && formData.sold_quantity !== null) ? parseFloat(formData.sold_quantity) : null,
          farm_id: selectedFarmId
        };
      } else if (activeTab === 'c4') {
        payload = {
          ...payload,
          product_name: formData.product_name || '',
          plot_reference: formData.plot_reference || '',
          sale_date: formData.sale_date || new Date().toISOString().slice(0, 10),
          sold_quantity_kg: parseFloat(formData.sold_quantity_kg || 0),
          contamination_detected_date: formData.contamination_detected_date || new Date().toISOString().slice(0, 10),
          buyer_notification_date: formData.buyer_notification_date || null,
          recall_date: formData.recall_date || null,
          recalled_quantity_kg: formData.recalled_quantity_kg ? parseFloat(formData.recalled_quantity_kg) : null,
          investigation_results: formData.investigation_results || null,
          preventive_actions: formData.preventive_actions || null,
          farm_id: selectedFarmId
        };
      }

      if (editingRecordId) {
        await api.put(`/vietgap/${activeTab}/${editingRecordId}?farm_id=${selectedFarmId}`, payload);
        toast.success(isDraft ? `Đã cập nhật bản nháp ${activeTab.toUpperCase()} thành công!` : `Đã hoàn tất & cập nhật chính thức ${activeTab.toUpperCase()}!`);
      } else {
        await api.post(`/vietgap/${activeTab}?farm_id=${selectedFarmId}`, payload);
        toast.success(isDraft ? `Đã lưu bản nháp ${activeTab.toUpperCase()} thành công!` : `Đã hoàn tất & lưu chính thức ${activeTab.toUpperCase()}!`);
      }
      setShowModal(false);
      setFormData({});
      setEditingRecordId(null);
      fetchData();
      fetchCompleteness();
    } catch (err) {
      console.error('Submit form error:', err);
      const detail = err.response?.data?.message || err.response?.data?.detail;
      if (detail && typeof detail === 'object' && detail.errors) {
        const errorList = detail.errors.map(e => `• ${e.message}`).join('\n');
        toast.error(`${detail.message}:\n${errorList}`, { duration: 6000 });
      } else if (typeof detail === 'string') {
        toast.error(detail);
      } else {
        toast.error(err.message || 'Lỗi khi lưu bản ghi VietGAP');
      }
    } finally {
      setLoading(false);
    }
  };

  // 7. Delete Record Handler
  const handleDeleteRecord = async (recordId) => {
    if (!window.confirm("Bạn có chắc chắn muốn xóa bản ghi này?")) return;
    try {
      await api.delete(`/vietgap/${activeTab}/${recordId}?farm_id=${selectedFarmId}`);
      toast.success("Đã xóa bản ghi thành công.");
      fetchData();
      fetchCompleteness();
    } catch (err) {
      toast.error("Không thể xóa: " + (err.response?.data?.detail || err.message));
    }
  };

  // 8. Render Row Action Buttons (Edit / Delete)
  const renderRowActions = (r) => {
    const isDraft = r.is_draft || r.verification_status === 'DRAFT';
    return (
      <div className="flex items-center justify-center gap-1">
        {isDraft ? (
          <>
            <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-300">
              Nháp
            </span>
            <button
              onClick={() => handleOpenEdit(r)}
              title="Chỉnh sửa bản ghi nháp"
              className="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700 text-blue-600 dark:text-blue-400 transition"
            >
              <Edit2 className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => handleDeleteRecord(r.id)}
              title="Xóa bản ghi nháp"
              className="p-1 rounded hover:bg-red-50 dark:hover:bg-red-950/40 text-red-600 dark:text-red-400 transition"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </>
        ) : (
          <>
            <span className="px-1.5 py-0.5 text-[10px] font-semibold rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300">
              Chính thức
            </span>
            <button
              onClick={() => handleOpenEdit(r)}
              title="Sửa bản ghi"
              className="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-400 hover:text-blue-600 transition"
            >
              <Edit2 className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => handleDeleteRecord(r.id)}
              title="Xóa bản ghi"
              className="p-1 rounded hover:bg-red-50 dark:hover:bg-red-950/40 text-gray-400 hover:text-red-600 transition"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </>
        )}
      </div>
    );
  };

  const activeFarm = farms.find(f => f.id === selectedFarmId);

  // Safely compute completeness summary stats
  const completenessScore = typeof completeness?.overall_compliance === 'number'
    ? Math.round(completeness.overall_compliance * (completeness.overall_compliance <= 1 ? 100 : 1))
    : (completeness?.completeness_score ?? null);

  const formsList = Array.isArray(completeness?.forms) ? completeness.forms : [];
  const c1Count = formsList.find(f => f.form_code === 'C1')?.total_records ?? completeness?.breakdown?.c1_assessment?.count ?? 0;
  const c2Count = formsList.find(f => f.form_code === 'C2')?.total_records ?? completeness?.breakdown?.c2_material?.count ?? 0;
  const c3Count = formsList.find(f => f.form_code === 'C3')?.total_records ?? completeness?.breakdown?.c3_production?.count ?? 0;
  const c4Count = formsList.find(f => f.form_code === 'C4')?.total_records ?? completeness?.breakdown?.c4_contamination?.count ?? 0;

  const completenessRecs = [
    ...formsList.flatMap(f => f.recommendations || []),
    ...(Array.isArray(completeness?.recommendations) ? completeness.recommendations : [])
  ].filter(Boolean);

  const getTargetTypeLabel = (t) => {
    if (!t) return 'Đất / Nước';
    if (t === 'SOIL') return 'Kim loại nặng trong đất/giá thể';
    if (t === 'IRRIGATION_WATER' || t === 'WATER') return 'Kim loại nặng/vi sinh vật trong nước';
    if (t === 'PROCESSING_WATER') return 'Nước phục vụ sơ chế';
    if (t === 'PRODUCT') return 'Sản phẩm trồng trọt';
    return t;
  };

  const safeRecords = Array.isArray(dataRecords) ? dataRecords : [];

  return (
    <div className="space-y-6 pb-12 print:p-0 print:space-y-2">
      {/* Page Header (Hidden in Print) */}
      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4 print:hidden">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
              <ShieldCheck className="h-7 w-7 text-emerald-600 dark:text-emerald-400" />
              Nhật Ký & Hồ Sơ VietGAP Trồng Trọt
            </h1>
            <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-300">
              TCVN 11892-1:2026
            </span>
          </div>
          <p className="text-sm text-gray-600 dark:text-gray-400 mt-1">
            Bốn biểu mẫu chuẩn Phụ lục C phục vụ lưu trữ, kiểm toán chứng nhận và truy xuất nguồn gốc.
          </p>
        </div>

        {/* Global Toolbar */}
        <div className="flex items-center flex-wrap gap-2">
          {/* Farm Selector */}
          <select
            value={selectedFarmId}
            onChange={(e) => setSelectedFarmId(e.target.value)}
            className="text-sm rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-gray-900 dark:text-white focus:ring-emerald-500"
          >
            {farms.length === 0 ? (
              <option value="">Đang tải trang trại...</option>
            ) : (
              farms.map(f => (
                <option key={f.id} value={f.id}>{f.name || f.code || 'Trang trại'}</option>
              ))
            )}
          </select>

          {/* Add Record Button */}
          <button
            onClick={() => {
              setEditingRecordId(null);
              setFormData({
                activity_date: new Date().toISOString().slice(0, 10),
                assessment_date: new Date().toISOString().slice(0, 10),
                evaluation_date: new Date().toISOString().slice(0, 10),
                purchase_date: new Date().toISOString().slice(0, 10),
                purchase_or_production_date: new Date().toISOString().slice(0, 10),
                discovery_date: new Date().toISOString().slice(0, 10),
                contamination_detected_date: new Date().toISOString().slice(0, 10),
                sale_date: new Date().toISOString().slice(0, 10),
                result_passed: true,
                target_type: 'SOIL',
                indicator: C1_INDICATOR_OPTIONS[0].value
              });
              setShowModal(true);
            }}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium text-sm transition shadow-sm"
          >
            <Plus className="h-4 w-4" />
            Thêm bản ghi {activeTab.toUpperCase()}
          </button>

          {/* Export PDF */}
          <button
            onClick={() => handleExport('pdf')}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 text-sm hover:bg-gray-50 dark:hover:bg-gray-700 transition"
            title="Xuất PDF A4 Khổ Ngang chuẩn TCVN"
          >
            <Download className="h-4 w-4 text-red-500" />
            PDF (A4)
          </button>

          {/* Export Excel */}
          <button
            onClick={() => handleExport('excel')}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 text-sm hover:bg-gray-50 dark:hover:bg-gray-700 transition"
            title="Xuất bảng tính Excel (.xlsx)"
          >
            <Download className="h-4 w-4 text-emerald-600" />
            Excel
          </button>

          {/* Print */}
          <button
            onClick={handlePrint}
            className="flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white dark:bg-gray-800 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 text-sm hover:bg-gray-50 dark:hover:bg-gray-700 transition"
          >
            <Printer className="h-4 w-4 text-gray-500" />
            In
          </button>
        </div>
      </div>

      {/* Tabs Selector (Hidden in Print) */}
      <div className="border-b border-gray-200 dark:border-gray-700 print:hidden">
        <nav className="flex space-x-2 sm:space-x-8 overflow-x-auto pb-px">
          {[
            { id: 'c1', label: 'Bảng C.1 — Chỉ tiêu Đất, Nước, SP', desc: 'Đất, giá thể, nước tưới, nước sơ chế & SP' },
            { id: 'c2', label: 'Bảng C.2 — Vật tư đầu vào', desc: 'Mua hoặc tự sản xuất phân bón, thuốc BVTV' },
            { id: 'c3', label: 'Bảng C.3 — Sản xuất & Tiêu thụ', desc: 'Canh tác, bón phân, BVTV, thu hoạch, xuất bán' },
            { id: 'c4', label: 'Bảng C.4 — Sản phẩm ô nhiễm', desc: 'Theo dõi ô nhiễm, thu hồi và phòng ngừa' },
          ].map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`py-3 px-2 border-b-2 font-medium text-sm whitespace-nowrap transition-colors flex flex-col items-start ${activeTab === tab.id
                ? 'border-emerald-600 text-emerald-600 dark:border-emerald-400 dark:text-emerald-400'
                : 'border-transparent text-gray-500 hover:text-gray-700 hover:border-gray-300 dark:text-gray-400 dark:hover:text-gray-300'
                }`}
            >
              <span>{tab.label}</span>
              <span className="text-[11px] opacity-70 font-normal">{tab.desc}</span>
            </button>
          ))}
        </nav>
      </div>

      {/* Filter Bar (Hidden in Print) */}
      <div className="flex flex-wrap items-center gap-3 bg-white dark:bg-gray-800 p-3 rounded-lg border border-gray-200 dark:border-gray-700 print:hidden">
        <Filter className="h-4 w-4 text-gray-400" />
        <span className="text-xs font-medium text-gray-500 dark:text-gray-400">Bộ lọc nhanh:</span>
        <input
          type="text"
          placeholder="Lọc theo Lô/Thửa hoặc đối tượng..."
          value={filterPlot}
          onChange={(e) => setFilterPlot(e.target.value)}
          className="text-xs rounded border border-gray-300 dark:border-gray-600 bg-transparent px-2.5 py-1.5 text-gray-900 dark:text-white focus:ring-emerald-500"
        />
        <div className="flex items-center gap-1 text-xs text-gray-500">
          <span>Từ:</span>
          <input
            type="date"
            value={filterStartDate}
            onChange={(e) => setFilterStartDate(e.target.value)}
            className="text-xs rounded border border-gray-300 dark:border-gray-600 bg-transparent px-2 py-1 text-gray-900 dark:text-white"
          />
          <span>Đến:</span>
          <input
            type="date"
            value={filterEndDate}
            onChange={(e) => setFilterEndDate(e.target.value)}
            className="text-xs rounded border border-gray-300 dark:border-gray-600 bg-transparent px-2 py-1 text-gray-900 dark:text-white"
          />
        </div>
        {(filterPlot || filterStartDate || filterEndDate) && (
          <button
            onClick={() => { setFilterPlot(''); setFilterStartDate(''); setFilterEndDate(''); }}
            className="text-xs text-red-500 hover:underline ml-auto"
          >
            Xóa bộ lọc
          </button>
        )}
      </div>

      {/* ========================================================================= */}
      {/* MODE A: STANDARD TCVN 11892-1:2026 ANNEX C TABLES                          */}
      {/* ========================================================================= */}

      <div className="bg-white dark:bg-gray-900 p-6 rounded-xl border border-gray-200 dark:border-gray-700 shadow-sm print:p-0 print:border-none print:shadow-none">

        {/* Printable Official Header */}
        <div className="text-center mb-6">
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-widest">
            TIÊU CHUẨN QUỐC GIA TCVN 11892-1:2026 (VIETGAP TRỒNG TRỌT)
          </p>
          <p className="text-sm font-bold text-gray-700 dark:text-gray-300">
            PHỤ LỤC C (Tham khảo) — CÁC BIỂU MẪU GHI CHÉP
          </p>
          <h2 className="text-lg font-bold text-gray-900 dark:text-white uppercase mt-1">
            {activeTab === 'c1' && 'Bảng C.1 — Biểu mẫu ghi chép các chỉ tiêu về đất/giá thể, nước tưới, nước phục vụ sơ chế và sản phẩm'}
            {activeTab === 'c2' && 'Bảng C.2 — Biểu mẫu ghi chép mua hoặc tự sản xuất vật tư đầu vào'}
            {activeTab === 'c3' && 'Bảng C.3 — Biểu mẫu ghi chép về quá trình sản xuất và tiêu thụ sản phẩm'}
            {activeTab === 'c4' && 'Bảng C.4 — Biểu mẫu ghi chép theo dõi sản phẩm thực phẩm bị ô nhiễm'}
          </h2>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
            Trang trại: <span className="font-semibold text-gray-800 dark:text-gray-200">{activeFarm?.name || 'Trang trại Farm AIoT'}</span> · Mã số: {activeFarm?.code || 'FARM-01'}
          </p>
        </div>

        {/* Tab C.3 Header Metadata Block */}
        {activeTab === 'c3' && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs bg-gray-50 dark:bg-gray-800/60 p-3 rounded-lg border border-gray-200 dark:border-gray-700 mb-4">
            <div><span className="font-semibold text-gray-700 dark:text-gray-300">Sản phẩm & giống:</span> {headerInfo?.product_name_variety || safeRecords[0]?.product_name_variety || safeRecords[0]?.crop_variety || 'Dứa Cayen / MD2'}</div>
            <div><span className="font-semibold text-gray-700 dark:text-gray-300">Mã lô/thửa:</span> {filterPlot || headerInfo?.plot_reference || safeRecords[0]?.plot_reference || safeRecords[0]?.plot_code || 'Lô A1 (Thửa số 01)'}</div>
            <div><span className="font-semibold text-gray-700 dark:text-gray-300">Diện tích:</span> {headerInfo?.area_ha != null ? `${headerInfo.area_ha} ha` : (safeRecords[0]?.area_m2 != null ? `${(safeRecords[0].area_m2 / 10000).toFixed(1)} ha` : 'Chưa có dữ liệu')}</div>
            <div><span className="font-semibold text-gray-700 dark:text-gray-300">Ngày gieo/trồng:</span> {headerInfo?.planting_date || safeRecords[0]?.planting_date || '15/01/2026'}</div>
          </div>
        )}

        {/* Standard Form Table View */}
        <div className="overflow-x-auto">
          {loading ? (
            <div className="py-12 text-center text-gray-500">
              <RefreshCw className="h-6 w-6 animate-spin mx-auto text-emerald-600 mb-2" />
              Đang tải dữ liệu hồ sơ VietGAP...
            </div>
          ) : safeRecords.length === 0 ? (
            <div className="py-12 text-center text-gray-500 bg-gray-50 dark:bg-gray-800/40 rounded-lg">
              <FileText className="h-10 w-10 mx-auto text-gray-400 mb-2" />
              <p className="text-sm font-medium">Chưa có bản ghi nào trong biểu mẫu {activeTab.toUpperCase()}.</p>
              <p className="text-xs text-gray-400 mt-1">Nhấn "+ Thêm bản ghi" ở góc trên hoặc yêu cầu Trợ lý AI tự động ghi chép.</p>
            </div>
          ) : (
            <table className="w-full text-xs text-left border-collapse border border-gray-400 dark:border-gray-600">
              {/* TAB C.1 TABLE HEADERS */}
              {activeTab === 'c1' && (
                <thead>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-10">TT</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-28">Thời gian đánh giá<br />(ngày, tháng, năm)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-2">Chỉ tiêu</th>
                    <th colSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-1">Kết quả phân tích so với ngưỡng quy định</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-2">Nguyên nhân, biện pháp khắc phục, xử lý áp dụng (đối với chỉ tiêu không đạt)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-2 w-32">Ghi chú <sup>(a)</sup></th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24 print:hidden">Thao tác</th>
                  </tr>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1 w-16">Đạt</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1 w-28">Không đạt (Chỉ tiêu không đạt)</th>
                  </tr>
                </thead>
              )}

              {/* TAB C.2 TABLE HEADERS */}
              {activeTab === 'c2' && (
                <thead>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-10">TT</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-28">Thời gian mua hoặc sản xuất<br />(ngày, tháng, năm)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-2">Tên vật tư <sup>(b)</sup></th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-20">Số lượng</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-3 py-2">Tên và địa chỉ mua vật tư <sup>(c)</sup></th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Hạn sử dụng<br />(ngày, tháng, năm)</th>
                    <th colSpan={4} className="border border-gray-400 dark:border-gray-600 px-3 py-1">Đối với vật tư tự sản xuất</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24 print:hidden">Thao tác</th>
                  </tr>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Nguyên liệu sản xuất (đối với phân bón, thuốc BVTV)</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Phương pháp xử lý</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Hóa chất xử lý</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1 w-24">Người xử lý</th>
                  </tr>
                </thead>
              )}

              {/* TAB C.3 TABLE HEADERS */}
              {activeTab === 'c3' && (
                <thead>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-8">TT</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Ngày thực hiện</th>
                    <th colSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-1">Bón phân</th>
                    <th colSpan={4} className="border border-gray-400 dark:border-gray-600 px-2 py-1">Sử dụng thuốc BVTV</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-16">Thu hoạch (kg)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2">Sơ chế</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-20">Khối lượng bán (kg)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2">Tiêu thụ (Tên, Đ/C)</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-20">Người thực hiện</th>
                    <th rowSpan={2} className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24 print:hidden">Thao tác</th>
                  </tr>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Tên phân bón</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1 w-20">Lượng bón</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Tên thuốc & Hoạt chất</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1 w-20">Nồng độ / Lượng</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-1 py-1 w-12">Cách ly (ngày)</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-1">Lý do sử dụng</th>
                  </tr>
                </thead>
              )}

              {/* TAB C.4 TABLE HEADERS */}
              {activeTab === 'c4' && (
                <thead>
                  <tr className="bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-white font-semibold text-center">
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-10">TT</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-3 py-2">Tên sản phẩm</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-20">Mã lô/thửa</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Ngày xuất bán</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Khối lượng xuất bán (kg)</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Ngày phát hiện</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Ngày thông báo cho người mua</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24">Ngày thu hồi</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-20">KL thu hồi (kg)</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-3 py-2">Kết quả điều tra nguyên nhân & BP phòng ngừa</th>
                    <th className="border border-gray-400 dark:border-gray-600 px-2 py-2 w-24 print:hidden">Thao tác</th>
                  </tr>
                </thead>
              )}

              {/* TABLE BODY ROWS */}
              <tbody>
                {activeTab === 'c1' && safeRecords.map((r, idx) => (
                  <tr key={r.id || idx} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{idx + 1}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.evaluation_date || r.assessment_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5 font-medium">{r.indicator || getTargetTypeLabel(r.target_type)}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center font-bold text-emerald-600">
                      {(r.result_pass === true || r.result_passed === true) ? 'X' : ''}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center font-bold text-red-600">
                      {(r.result_fail === true || (r.result_pass === false && r.result_fail !== false)) ? 'X' : ''}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5">{r.cause_and_corrective_action || r.corrective_action || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5 text-gray-500">{r.notes || r.target_name || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center print:hidden">
                      {renderRowActions(r)}
                    </td>
                  </tr>
                ))}

                {activeTab === 'c2' && safeRecords.map((r, idx) => (
                  <tr key={r.id || idx} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{idx + 1}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.purchase_or_production_date || r.purchase_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5 font-medium">{r.material_name || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">
                      {r.quantity ? `${r.quantity}` : (r.purchased_quantity ? `${r.purchased_quantity} ${r.unit || ''}` : (r.self_prod_quantity ? `${r.self_prod_quantity} ${r.unit || ''}` : '-'))}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5">
                      {!r.is_self_produced ? (r.supplier_name_address || r.supplier_source || '-') : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.expiry_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">
                      {r.is_self_produced ? (r.production_ingredients || r.self_prod_raw_material || '-') : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">
                      {r.is_self_produced ? (r.processing_method || r.self_prod_method || '-') : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">
                      {r.is_self_produced ? (r.processing_chemicals || '-') : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">
                      {r.is_self_produced ? (r.processor || r.self_prod_completed_date || '-') : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center print:hidden">
                      {renderRowActions(r)}
                    </td>
                  </tr>
                ))}

                {activeTab === 'c3' && safeRecords.map((r, idx) => (
                  <tr key={r.id || idx} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="border border-gray-400 dark:border-gray-600 px-1 py-1.5 text-center">{idx + 1}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.activity_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">{r.fertilizer_name || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.fertilizer_quantity || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">
                      {r.pesticide_name_and_active_ingredient || (r.pesticide_name ? `${r.pesticide_name}${r.pest_target ? ` (${r.pest_target})` : ''}` : '-')}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">
                      {r.pesticide_concentration_quantity || r.pesticide_dosage || '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-1 py-1.5 text-center">
                      {r.pre_harvest_interval !== null && r.pre_harvest_interval !== undefined ? r.pre_harvest_interval : (r.quarantine_days ?? '-')}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">{r.application_reason || r.pest_target || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center font-medium">
                      {r.harvest_quantity !== null && r.harvest_quantity !== undefined ? r.harvest_quantity : '-'}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">{r.processing_location_method || r.processing_method || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center font-medium">
                      {r.sold_quantity !== null && r.sold_quantity !== undefined ? r.sold_quantity : (r.dispatch_quantity ?? '-')}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5">{r.buyer_name_address || r.buyer_destination || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.operator_name || (r.verification_status ? `Hệ thống (${r.verification_status})` : 'Kỹ thuật viên')}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center print:hidden">
                      {renderRowActions(r)}
                    </td>
                  </tr>
                ))}

                {activeTab === 'c4' && safeRecords.map((r, idx) => (
                  <tr key={r.id || idx} className="hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{idx + 1}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5 font-medium">{r.product_name || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.plot_reference || r.batch_code || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.sale_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.sold_quantity_kg ?? r.sale_quantity ?? '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.contamination_detected_date || r.discovery_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.buyer_notification_date || r.recall_notice_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center">{r.recall_date || '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center font-bold text-red-600">{r.recalled_quantity_kg ?? r.recall_quantity ?? '-'}</td>
                    <td className="border border-gray-400 dark:border-gray-600 px-3 py-1.5">
                      <div className="font-medium text-gray-800 dark:text-gray-200">{r.investigation_results || r.investigation_result || '-'}</div>
                      {(r.preventive_actions || r.preventive_measure) && (
                        <div className="text-[11px] text-gray-500 mt-0.5">BP: {r.preventive_actions || r.preventive_measure}</div>
                      )}
                    </td>
                    <td className="border border-gray-400 dark:border-gray-600 px-2 py-1.5 text-center print:hidden">
                      {renderRowActions(r)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        {/* Footnote for C.1 */}
        {activeTab === 'c1' && (
          <div className="text-[11px] text-gray-600 dark:text-gray-400 mt-4 space-y-1 bg-gray-50 dark:bg-gray-800/40 p-3 rounded-lg border border-gray-200 dark:border-gray-700">
            <p className="font-semibold text-gray-800 dark:text-gray-200">Chú thích:</p>
            <p><strong>a) Ghi thông tin trong các trường hợp sau:</strong></p>
            <p className="pl-4">- Trường hợp có Quyết định phê duyệt quy hoạch vùng sản xuất an toàn, có Giấy chứng nhận đủ điều kiện ATTP hoặc có Thông báo tiếp nhận công bố hợp quy đối với QCVN 01-132:2013/BNNPTNT: Ghi số hiệu văn bản, ngày/tháng/năm phát hành.</p>
            <p className="pl-4">- Trường hợp xử lý đất, giá thể, nước: ghi tên hóa chất sử dụng, phương pháp xử lý, người xử lý.</p>
          </div>
        )}

        {/* Footnote for C.2 */}
        {activeTab === 'c2' && (
          <div className="text-[11px] text-gray-600 dark:text-gray-400 mt-4 space-y-1 bg-gray-50 dark:bg-gray-800/40 p-3 rounded-lg border border-gray-200 dark:border-gray-700">
            <p className="font-semibold text-gray-800 dark:text-gray-200">Chú thích:</p>
            <p><strong>b)</strong> Bao gồm giống cây trồng (hạt giống, củ giống, cây giống, hom giống...), phân bón/chất bổ sung, thuốc BVTV, chế phẩm sinh học, hóa chất khác</p>
            <p><strong>c)</strong> Không ghi với trường hợp vật tư tự sản xuất</p>
          </div>
        )}
      </div>

      {/* ========================================================================= */}
      {/* MODE B: DATA ENTRY MODAL (Form Creation & Editing)                       */}
      {/* ========================================================================= */}

      {showModal && (
        <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6 border border-gray-200 dark:border-gray-700">
            <div className="flex items-center justify-between border-b border-gray-200 dark:border-gray-700 pb-3 mb-4">
              <h3 className="text-lg font-bold text-gray-900 dark:text-white flex items-center gap-2">
                {editingRecordId ? (
                  <>
                    <Edit2 className="h-5 w-5 text-blue-600" />
                    Chỉnh Sửa Bản Ghi Nháp — Biểu Mẫu {activeTab.toUpperCase()}
                  </>
                ) : (
                  <>
                    <Plus className="h-5 w-5 text-emerald-600" />
                    Thêm Bản Ghi Mới — Biểu Mẫu {activeTab.toUpperCase()}
                  </>
                )}
              </h3>
              <button
                onClick={() => {
                  setShowModal(false);
                  setEditingRecordId(null);
                }}
                className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <form onSubmit={handleSubmitForm} className="space-y-4 text-sm">
              {/* C.1 FORM INPUTS */}
              {activeTab === 'c1' && (
                <>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <div>
                        <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                          Thời gian đánh giá (ngày, tháng, năm) *
                        </label>
                        <input
                          type="date"
                          required
                          value={formData.evaluation_date || formData.assessment_date || ''}
                          onChange={e => setFormData({ ...formData, evaluation_date: e.target.value, assessment_date: e.target.value })}
                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                          Chỉ tiêu *
                        </label>
                        <select
                          value={formData.indicator || C1_INDICATOR_OPTIONS[0].value}
                          onChange={e => {
                            const val = e.target.value;
                            const opt = C1_INDICATOR_OPTIONS.find(o => o.value === val);
                            setFormData({
                              ...formData,
                              indicator: val,
                              target_type: opt ? opt.targetType : 'SOIL'
                            });
                          }}
                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-gray-900 dark:text-white text-xs"
                        >
                          {C1_INDICATOR_OPTIONS.map(opt => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                      <div className="flex flex-wrap items-center gap-6 py-2">
                        <span className="text-xs font-semibold text-gray-700 dark:text-gray-300">
                          Kết quả phân tích so với ngưỡng quy định:
                        </span>
                        <label className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="radio"
                            name="result_passed"
                            checked={formData.result_passed !== false}
                            onChange={() => setFormData({ ...formData, result_passed: true })}
                            className="text-emerald-600"
                          />
                          <span className="text-emerald-700 dark:text-emerald-400 font-medium text-xs">Đạt</span>
                        </label>
                        <label className="flex items-center gap-2 cursor-pointer">
                          <input
                            type="radio"
                            name="result_passed"
                            checked={formData.result_passed === false}
                            onChange={() => setFormData({ ...formData, result_passed: false })}
                            className="text-red-600"
                          />
                          <span className="text-red-700 dark:text-red-400 font-medium text-xs">Không đạt (Chỉ tiêu không đạt)</span>
                        </label>
                      </div>

                      <div>
                        <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                          Nguyên nhân, biện pháp khắc phục, xử lý áp dụng (đối với chỉ tiêu không đạt)
                        </label>
                        <textarea
                          rows={2}
                          placeholder="Nêu rõ nguyên nhân ô nhiễm và các biện pháp xử lý, cách ly nguồn nước, xử lý vôi bột..."
                          value={formData.cause_and_corrective_action || formData.corrective_action || ''}
                          onChange={e => setFormData({ ...formData, cause_and_corrective_action: e.target.value, corrective_action: e.target.value })}
                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                        />
                      </div>

                      <div>
                    <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                          Ghi chú <sup>(a)</sup>
                        </label>
                        <textarea
                          rows={3}
                          placeholder="Ghi số hiệu văn bản phê duyệt quy hoạch/GCN ATTP/công bố hợp quy QCVN 01-132:2013/BNNPTNT ngày ban hành; hoặc tên hóa chất, phương pháp xử lý, người xử lý đất, giá thể, nước..."
                          value={formData.notes || formData.target_name || ''}
                          onChange={e => setFormData({ ...formData, notes: e.target.value, target_name: e.target.value })}
                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                        />
                      </div>
                    </>
              )}

                    {/* C.2 FORM INPUTS */}
                    {activeTab === 'c2' && (
                <>
                        <div className="flex items-center gap-4 mb-2">
                          <label className="flex items-center gap-2 cursor-pointer">
                            <input
                              type="checkbox"
                              checked={formData.is_self_produced || false}
                              onChange={e => setFormData({ ...formData, is_self_produced: e.target.checked })}
                              className="rounded text-emerald-600"
                            />
                            <span className="font-semibold text-xs text-gray-800 dark:text-gray-200">
                              Vật tư tự sản xuất (phân ủ hữu cơ, chế phẩm sinh học...)
                            </span>
                          </label>
                        </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div>
                              <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                Thời gian mua hoặc sản xuất (ngày, tháng, năm) *
                              </label>
                              <input
                                type="date"
                                required
                                value={formData.purchase_or_production_date || formData.purchase_date || ''}
                                onChange={e => setFormData({ ...formData, purchase_or_production_date: e.target.value, purchase_date: e.target.value })}
                                className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                              />
                            </div>
                            <div>
                              <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                Tên vật tư <sup>(b)</sup> *
                              </label>
                              <input
                                type="text"
                                required
                                placeholder="Hạt giống, phân bón/chất bổ sung, thuốc BVTV, chế phẩm sinh học..."
                                value={formData.material_name || ''}
                                onChange={e => setFormData({ ...formData, material_name: e.target.value })}
                                className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                              />
                            </div>
                          </div>

                          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                            <div>
                              <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                Số lượng *
                              </label>
                              <input
                                type="text"
                                required
                                placeholder="Ví dụ: 100 kg, 20 bao, 50 lít..."
                                value={formData.quantity || ''}
                                onChange={e => setFormData({ ...formData, quantity: e.target.value })}
                                className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                              />
                            </div>
                            <div>
                              <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                Hạn sử dụng (ngày, tháng, năm)
                              </label>
                              <input
                                type="date"
                                value={formData.expiry_date || ''}
                                onChange={e => setFormData({ ...formData, expiry_date: e.target.value })}
                                className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                              />
                            </div>
                          </div>

                          {!formData.is_self_produced ? (
                              <div>
                                <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                  Tên và địa chỉ mua vật tư <sup>(c)</sup>
                                </label>
                                <input
                                  type="text"
                                  placeholder="Tên đại lý/cơ sở kinh doanh và địa chỉ..."
                                  value={formData.supplier_name_address || formData.supplier_source || ''}
                                  onChange={e => setFormData({ ...formData, supplier_name_address: e.target.value, supplier_source: e.target.value })}
                                  className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                />
                              </div>
                              ) : (
                                  <div className="space-y-3 bg-emerald-50/50 dark:bg-emerald-950/20 p-3 rounded-lg border border-emerald-200 dark:border-emerald-800">
                                    <p className="text-xs font-bold text-emerald-800 dark:text-emerald-300">
                                      Đối với vật tư tự sản xuất, ghi thêm thông tin sau:
                                    </p>
                                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                      <div>
                                        <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                          Nguyên liệu sản xuất (đối với phân bón, thuốc BVTV) *
                                        </label>
                                        <input
                                          type="text"
                                          placeholder="Phân bò khô, vỏ trấu, men vi sinh..."
                                          value={formData.production_ingredients || formData.self_prod_raw_material || ''}
                                          onChange={e => setFormData({ ...formData, production_ingredients: e.target.value, self_prod_raw_material: e.target.value })}
                                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                        />
                                      </div>
                                      <div>
                                        <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                          Phương pháp xử lý *
                                        </label>
                                        <input
                                          type="text"
                                          placeholder="Ủ hiếu khí luống đảo 45 ngày, lên men..."
                                          value={formData.processing_method || formData.self_prod_method || ''}
                                          onChange={e => setFormData({ ...formData, processing_method: e.target.value, self_prod_method: e.target.value })}
                                          className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                        />
                                      </div>
                                    </div>
                                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                        <div>
                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                            Hóa chất xử lý
                                          </label>
                                          <input
                                            type="text"
                                            placeholder="Men Trichoderma, EM, mật rỉ đường..."
                                            value={formData.processing_chemicals || ''}
                                            onChange={e => setFormData({ ...formData, processing_chemicals: e.target.value })}
                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                          />
                                        </div>
                                        <div>
                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                            Người xử lý *
                                          </label>
                                          <input
                                            type="text"
                                            placeholder="Họ tên người thực hiện kỹ thuật..."
                                            value={formData.processor || ''}
                                            onChange={e => setFormData({ ...formData, processor: e.target.value })}
                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                          />
                                        </div>
                                      </div>
                                    </div>
                  )}
                                  </>
              )}

                                  {/* C.3 FORM INPUTS */}
                                  {activeTab === 'c3' && (
                <>
                                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                          <div>
                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Ngày thực hiện *</label>
                                            <input
                                              type="date"
                                              required
                                              value={formData.activity_date || ''}
                                              onChange={e => setFormData({ ...formData, activity_date: e.target.value })}
                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                            />
                                          </div>
                                          <div>
                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Mã Lô/Thửa *</label>
                                            <input
                                              type="text"
                                              required
                                              placeholder="Lô A1"
                                              value={formData.plot_reference || formData.plot_code || ''}
                                              onChange={e => setFormData({ ...formData, plot_reference: e.target.value, plot_code: e.target.value })}
                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                            />
                                          </div>
                                        </div>

                                        {/* Bón phân */}
                                        <div className="p-3 bg-gray-50 dark:bg-gray-800/60 rounded border border-gray-200 dark:border-gray-700">
                                          <p className="text-xs font-bold text-gray-700 dark:text-gray-300 mb-2">Nhóm Bón Phân:</p>
                                            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                              <input
                                                type="text"
                                                placeholder="Tên phân bón (NPK, Hữu cơ...)"
                                                value={formData.fertilizer_name || ''}
                                                onChange={e => setFormData({ ...formData, fertilizer_name: e.target.value })}
                                                className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                              />
                                              <input
                                                type="text"
                                                placeholder="Lượng bón (vd: 25 kg/sào)"
                                                value={formData.fertilizer_quantity || ''}
                                                onChange={e => setFormData({ ...formData, fertilizer_quantity: e.target.value })}
                                                className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                              />
                                            </div>
                                          </div>

                                          {/* Thuốc BVTV */}
                                          <div className="p-3 bg-gray-50 dark:bg-gray-800/60 rounded border border-gray-200 dark:border-gray-700">
                                            <p className="text-xs font-bold text-gray-700 dark:text-gray-300 mb-2">Nhóm Sử Dụng Thuốc BVTV:</p>
                                              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 mb-2">
                                                <input
                                                  type="text"
                                                  placeholder="Tên thuốc & Hoạt chất"
                                                  value={formData.pesticide_name_and_active_ingredient || formData.pesticide_name || ''}
                                                  onChange={e => setFormData({ ...formData, pesticide_name_and_active_ingredient: e.target.value, pesticide_name: e.target.value })}
                                                  className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                />
                                                <input
                                                  type="text"
                                                  placeholder="Nồng độ / Lượng dùng (vd: 20ml / 16L)"
                                                  value={formData.pesticide_concentration_quantity || formData.pesticide_dosage || ''}
                                                  onChange={e => setFormData({ ...formData, pesticide_concentration_quantity: e.target.value, pesticide_dosage: e.target.value })}
                                                  className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                />
                                              </div>
                                                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                                  <input
                                                    type="number"
                                                    placeholder="Thời gian cách ly (ngày)"
                                                    value={formData.pre_harvest_interval !== undefined && formData.pre_harvest_interval !== null ? formData.pre_harvest_interval : ''}
                                                    onChange={e => setFormData({ ...formData, pre_harvest_interval: e.target.value })}
                                                    className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                  />
                                                  <input
                                                    type="text"
                                                    placeholder="Lý do sử dụng (Rệp sáp, thối nõn...)"
                                                    value={formData.application_reason || formData.pest_target || ''}
                                                    onChange={e => setFormData({ ...formData, application_reason: e.target.value, pest_target: e.target.value })}
                                                    className="rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                  />
                                                </div>
                                              </div>

                                                {/* Thu hoạch, Sơ chế, Khối lượng bán */}
                                                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                                                  <div>
                                                    <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Thu hoạch (kg)</label>
                                                    <input
                                                      type="number"
                                                      step="0.1"
                                                      placeholder="Sản lượng thu hoạch"
                                                      value={formData.harvest_quantity !== undefined && formData.harvest_quantity !== null ? formData.harvest_quantity : ''}
                                                      onChange={e => setFormData({ ...formData, harvest_quantity: parseFloat(e.target.value) })}
                                                      className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                    />
                                                  </div>
                                                  <div>
                                                    <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Sơ chế (Địa điểm, cách làm)</label>
                                                    <input
                                                      type="text"
                                                      placeholder="Cắt cuống, rửa ozon..."
                                                      value={formData.processing_location_method || formData.processing_method || ''}
                                                      onChange={e => setFormData({ ...formData, processing_location_method: e.target.value, processing_method: e.target.value })}
                                                      className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                    />
                                                  </div>
                                                  <div>
                                                    <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Khối lượng bán (kg) *</label>
                                                    <input
                                                      type="number"
                                                      step="0.1"
                                                      placeholder="Khối lượng xuất bán"
                                                      value={formData.sold_quantity !== undefined && formData.sold_quantity !== null ? formData.sold_quantity : ''}
                                                      onChange={e => setFormData({ ...formData, sold_quantity: e.target.value })}
                                                      className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-1.5 text-xs text-gray-900 dark:text-white"
                                                    />
                                                  </div>
                                                </div>
                                                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                                    <div>
                                                      <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Tiêu thụ (Tên, địa chỉ nơi mua)</label>
                                                      <input
                                                        type="text"
                                                        placeholder="HTX Nông sản Tân Lập, Siêu thị Co.opmart..."
                                                        value={formData.buyer_name_address || formData.buyer_destination || ''}
                                                        onChange={e => setFormData({ ...formData, buyer_name_address: e.target.value, buyer_destination: e.target.value })}
                                                        className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-xs text-gray-900 dark:text-white"
                                                      />
                                                    </div>
                                                    <div>
                                                      <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Giống / Sản phẩm</label>
                                                      <input
                                                        type="text"
                                                        placeholder="Dứa MD2"
                                                        value={formData.product_name_variety || ''}
                                                        onChange={e => setFormData({ ...formData, product_name_variety: e.target.value })}
                                                        className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-xs text-gray-900 dark:text-white"
                                                      />
                                                    </div>
                                                  </div>
                                                </>
              )}

                                                {/* C.4 FORM INPUTS */}
                                                {activeTab === 'c4' && (
                                                  <>
                                                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                                        <div>
                                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Tên sản phẩm *</label>
                                                          <input
                                                            type="text"
                                                            required
                                                            placeholder="Dứa quả tươi MD2..."
                                                            value={formData.product_name || ''}
                                                            onChange={e => setFormData({ ...formData, product_name: e.target.value })}
                                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                          />
                                                        </div>
                                                        <div>
                                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Mã lô/thửa *</label>
                                                          <input
                                                            type="text"
                                                            required
                                                            placeholder="Lô A1 (Thửa số 01)"
                                                            value={formData.plot_reference || formData.batch_code || ''}
                                                            onChange={e => setFormData({ ...formData, plot_reference: e.target.value, batch_code: e.target.value })}
                                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                          />
                                                        </div>
                                                      </div>

                                                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                                              Ngày xuất bán *
                                                            </label>
                                                            <input
                                                              type="date"
                                                              required
                                                              value={formData.sale_date || ''}
                                                              onChange={e => setFormData({ ...formData, sale_date: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                                              Khối lượng xuất bán (kg) *
                                                            </label>
                                                            <input
                                                              type="number"
                                                              step="0.1"
                                                              required
                                                              placeholder="Ví dụ: 1500"
                                                              value={formData.sold_quantity_kg !== undefined && formData.sold_quantity_kg !== null ? formData.sold_quantity_kg : ''}
                                                              onChange={e => setFormData({ ...formData, sold_quantity_kg: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                        </div>

                                                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                                              Ngày phát hiện ô nhiễm *
                                                            </label>
                                                            <input
                                                              type="date"
                                                              required
                                                              value={formData.contamination_detected_date || formData.discovery_date || ''}
                                                              onChange={e => setFormData({ ...formData, contamination_detected_date: e.target.value, discovery_date: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                                              Ngày thông báo cho người mua
                                                            </label>
                                                            <input
                                                              type="date"
                                                              value={formData.buyer_notification_date || ''}
                                                              onChange={e => setFormData({ ...formData, buyer_notification_date: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">
                                                              Ngày thu hồi
                                                            </label>
                                                            <input
                                                              type="date"
                                                              value={formData.recall_date || ''}
                                                              onChange={e => setFormData({ ...formData, recall_date: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                        </div>

                                                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Khối lượng thu hồi (kg)</label>
                                                            <input
                                                              type="number"
                                                              step="0.1"
                                                              placeholder="Khối lượng thu hồi thực tế"
                                                              value={formData.recalled_quantity_kg !== undefined && formData.recalled_quantity_kg !== null ? formData.recalled_quantity_kg : ''}
                                                              onChange={e => setFormData({ ...formData, recalled_quantity_kg: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                          <div>
                                                            <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Người phụ trách xử lý</label>
                                                            <input
                                                              type="text"
                                                              placeholder="Kỹ thuật viên / Quản lý..."
                                                              value={formData.operator_name || ''}
                                                              onChange={e => setFormData({ ...formData, operator_name: e.target.value })}
                                                              className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                            />
                                                          </div>
                                                        </div>

                                                        <div>
                                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Kết quả điều tra nguyên nhân</label>
                                                          <textarea
                                                            rows={2}
                                                            placeholder="Phân tích nguyên nhân vi sinh vật, kim loại nặng hoặc tồn dư BVTV..."
                                                            value={formData.investigation_results || formData.investigation_result || ''}
                                                            onChange={e => setFormData({ ...formData, investigation_results: e.target.value, investigation_result: e.target.value })}
                                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                          />
                                                        </div>
                                                        <div>
                                                          <label className="block text-xs font-semibold text-gray-700 dark:text-gray-300 mb-1">Biện pháp khắc phục / phòng ngừa</label>
                                                          <textarea
                                                            rows={2}
                                                            placeholder="Nâng cấp quy trình vệ sinh nguồn nước, tiêu hủy lô hàng..."
                                                            value={formData.preventive_actions || formData.preventive_measure || ''}
                                                            onChange={e => setFormData({ ...formData, preventive_actions: e.target.value, preventive_measure: e.target.value })}
                                                            className="w-full rounded border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-gray-900 dark:text-white text-xs"
                                                          />
                                                        </div>
                                                      </>
              )}

                                                      <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-3 pt-3 border-t border-gray-200 dark:border-gray-700">
                                                        <div className="text-[11px] text-gray-500 dark:text-gray-400 flex items-center gap-1.5">
                                                          <span className="w-2 h-2 rounded-full bg-amber-500 flex-shrink-0"></span>
                                                          <span>TCVN 11892-1:2026: <strong>Lưu nháp</strong> cho phép lưu hồ sơ chưa hoàn chỉnh; <strong>Hoàn tất</strong> thẩm định các chỉ tiêu quy định.</span>
                                                        </div>
                                                        <div className="flex items-center gap-2 self-end sm:self-auto">
                                                          <button
                                                            type="button"
                                                            onClick={() => {
                                                              setShowModal(false);
                                                              setEditingRecordId(null);
                                                            }}
                                                            className="px-3.5 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 text-xs hover:bg-gray-50 dark:hover:bg-gray-800 transition"
                                                          >
                                                            Hủy
                                                          </button>
                                                          <button
                                                            type="button"
                                                            disabled={loading}
                                                            onClick={(e) => handleSubmitForm(e, true)}
                                                            className="px-3.5 py-1.5 rounded-lg border border-amber-500 text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 hover:bg-amber-100 font-medium text-xs transition flex items-center gap-1.5"
                                                          >
                                                            {loading ? 'Đang lưu...' : '📝 Lưu nháp (Draft)'}
                                                          </button>
                                                          <button
                                                            type="button"
                                                            disabled={loading}
                                                            onClick={(e) => handleSubmitForm(e, false)}
                                                            className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-medium text-xs transition shadow-sm flex items-center gap-1.5"
                                                          >
                                                            {loading ? 'Đang lưu...' : '✅ Hoàn tất (Finalize)'}
                                                          </button>
                                                        </div>
                                                      </div>
                                                    </form>
                                                  </div>
                                              </div>
      )}
                                            </div>
                                            );
}
