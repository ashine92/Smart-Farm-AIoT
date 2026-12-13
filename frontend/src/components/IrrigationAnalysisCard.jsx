import React from 'react';
import { Droplets, Info, AlertTriangle, ChevronDown, CheckCircle2, AlertCircle } from 'lucide-react';
import { displayNumber, distinctWarnings, warningText, numeric, quantityView, readableText } from '../lib/irrigationAnalysis';
import './IrrigationAnalysisCard.css';
import IrrigationDeliveryHistory from './IrrigationDeliveryHistory';

const decisions = {
  NO_IRRIGATION_NEEDED:'Chưa cần tưới', IRRIGATION_RECOMMENDED:'Nên tưới',
  POSSIBLE_WATER_STRESS:'Có thể đang thiếu nước', POSSIBLE_EXCESS_WATER:'Có thể đang thừa nước',
  INSUFFICIENT_DATA:'Chưa đủ dữ liệu', MODEL_UNCALIBRATED:'Cần hiệu chuẩn mô hình',
  SENSOR_CONFLICT:'Cần kiểm tra dữ liệu mâu thuẫn', MODEL_ERROR:'Chưa phân tích được',
};
const sources={measured:'Dữ liệu đo',configured:'Cấu hình',forecast:'Dự báo',forecast_model:'Mô hình dự báo',derived:'Tính toán',default:'Giả định mặc định',missing:'Thiếu dữ liệu',API:'Dữ liệu API',FORECAST:'Dự báo',ESTIMATED:'Ước tính'};
const textValue=value=>{
  if(value==null)return 'Chưa có dữ liệu';
  if(numeric(value))return displayNumber(value);
  if(typeof value==='string')return value;
  if(typeof value==='boolean')return value?'Có':'Không';
  if(Array.isArray(value))return value.map(textValue).join(' · ');
  if(typeof value==='object')return Object.entries(value).map(([key,item])=>`${key}: ${textValue(item)}`).join(' · ');
  return 'Chưa có dữ liệu';
};
function localDate(value, timezone, dateOnly=false) {
  if(!value)return null;
  const date=new Date(dateOnly?`${value}T12:00:00+07:00`:value);
  if(Number.isNaN(date.getTime()))return value;
  try{return new Intl.DateTimeFormat('vi-VN',{dateStyle:'medium',...(!dateOnly?{timeStyle:'short'}:{}),timeZone:timezone||'Asia/Ho_Chi_Minh'}).format(date);}
  catch{return value;}
}

export default function IrrigationAnalysisCard({data}) {
  const rec=data.recommendation || {};
  const failed=data.analysis_status==='error' || rec.decision_status==='MODEL_ERROR';
  const running=data.analysis_status==='processing';
  const warnings=distinctWarnings(data);
  const assumptions=Array.isArray(data.assumptions)?data.assumptions:[];
  const calibration=data.calibration_status || rec.calibration_status;
  const uncalibrated=calibration && calibration!=='CALIBRATED';
  const limited=uncalibrated || warnings.length>0 || assumptions.length>0 || ['INSUFFICIENT_DATA','SENSOR_CONFLICT','MODEL_UNCALIBRATED'].includes(rec.decision_status);
  const volume=quantityView(data,'volume_m3','volume','m³');
  const duration=quantityView(data,'duration_minutes','duration','phút');
  const sharedQuantityReason=volume.reason && volume.reason===duration.reason;
  const metrics=[
    ['Dr','Thiếu hụt nước vùng rễ',rec.root_zone_depletion_mm,'mm'],
    ['RAW','Ngưỡng nước dễ sử dụng',rec.readily_available_water_mm,'mm'],
    ['Ks','Hệ số stress nước',rec.water_stress_coefficient_ks,''],
  ].filter(item=>numeric(item[2]));
  const rawProvenance=Array.isArray(data.input_provenance)?data.input_provenance:data.input_provenance?.items;
  const provenance=(Array.isArray(rawProvenance)?rawProvenance:[]).filter(row=>row && typeof row==='object');
  const omitted=data.omitted_provenance_rows || data.input_provenance?.omitted_count;
  const rationale=readableText(rec.rationale_vi);
  const basis=rec.decision_status==='NO_IRRIGATION_NEEDED' && numeric(rec.root_zone_depletion_mm) && numeric(rec.readily_available_water_mm) && rec.root_zone_depletion_mm < rec.readily_available_water_mm
    ? 'Dr thấp hơn RAW theo bộ tham số đang sử dụng.' : rationale;
  return <section className="irrigation-analysis" aria-label="Phân tích tưới" data-analysis-status={failed?'error':running?'processing':'completed'}>
    <header className="irrigation-heading">
      <div className="irrigation-title"><Droplets size={19} aria-hidden="true"/><h3>Phân tích tưới</h3></div>
      <span className={`irrigation-status ${failed?'is-error':''}`}>{failed?<AlertCircle size={13}/>:running?<Info size={13}/>:<CheckCircle2 size={13}/>} {failed?'Lỗi phân tích':running?'Đang xử lý':'Hoàn tất phân tích'}</span>
      {(data.farm_name || data.plot_id || data.target_date) && <p className="irrigation-meta">{[readableText(data.farm_name),readableText(data.plot_id),localDate(readableText(data.target_date),readableText(data.timezone),true)].filter(Boolean).join(' · ')}</p>}
      {data.data_mode==='SIMULATED' && <span className="irrigation-simulated">SIMULATED · Dữ liệu mô phỏng</span>}
    </header>
    <div className={`irrigation-conclusion ${failed?'is-error':''}`}>
      <p className="irrigation-eyebrow">Gợi ý từ mô hình</p>
      <p className="irrigation-verdict">{failed?'Chưa có kết luận hợp lệ':running?'Đang phân tích':decisions[rec.decision_status] || 'Chưa xác định'}</p>
      {(failed?readableText(data.error_message):basis) && <p>{failed?readableText(data.error_message):basis}</p>}
      {limited && !failed && <p className="irrigation-caution"><AlertTriangle size={15} aria-hidden="true"/> Kết quả tham khảo{uncalibrated?' · Tham số chưa hiệu chuẩn đầy đủ':' · Cần đối chiếu giới hạn dữ liệu'}</p>}
    </div>
    {metrics.length>0 && <dl className="irrigation-metrics">{metrics.map(([key,label,value,unit])=><div key={key}>
      <dt><abbr title={label}>{key}</abbr><span>{label}</span></dt><dd><span>{displayNumber(value)}</span>{unit && <small> {unit}</small>}</dd>
    </div>)}</dl>}
    {!failed && !running && <><dl className="irrigation-quantity">{[['Lượng nước',volume],['Thời gian tưới',duration]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{value.label}{value.reason && !sharedQuantityReason && <p>{value.reason}</p>}</dd></div>)}</dl>{sharedQuantityReason && <p className="irrigation-quantity-note">{volume.reason}</p>}</>}
    {(warnings.length>0 || assumptions.length>0 || uncalibrated) && <aside className="irrigation-limits" aria-label="Giới hạn và chất lượng dữ liệu">
      <h4><AlertTriangle size={16} aria-hidden="true"/> Giới hạn và chất lượng dữ liệu</h4>
      <ul>{warnings.map((warning,i)=><li key={`warning-${i}`}>{warningText(warning)}</li>)}
        {!warnings.length && uncalibrated && <li>Tham số đất/cây chưa được hiệu chuẩn đầy đủ. Cần đối chiếu số đo và kiểm tra thực địa trước khi tưới.</li>}
        {assumptions.filter(item=>typeof item==='string' && !warnings.includes(item)).map((item,i)=><li key={`assumption-${i}`}>{warningText(item)}</li>)}
      </ul>
    </aside>}
    <IrrigationDeliveryHistory history={data.irrigation_history} />
    <details className="irrigation-details">
      <summary><ChevronDown size={16} aria-hidden="true"/> Xem căn cứ và dữ liệu đầu vào</summary>
      <div className="irrigation-detail-content">
        {rationale && rationale!==basis && <p>{rationale}</p>}
        {readableText(data.model_version) && <p><strong>Mô hình:</strong> {readableText(data.model_version)}</p>}
        <p><strong>Múi giờ:</strong> {readableText(data.timezone) || 'Chưa có thông tin trong kết quả'}</p>
        {readableText(rec.sensor_notes) && <p>{warningText(readableText(rec.sensor_notes))}</p>}
        {numeric(rec.forecast_rain_mm) && <p><strong>Mưa dự báo trong cửa sổ phân tích:</strong> {displayNumber(rec.forecast_rain_mm)} mm. Đây là dữ liệu dự báo, không phải xác nhận mưa tại ruộng.</p>}
        {provenance.length>0?<dl className="irrigation-inputs">{provenance.map((row,i)=><div key={`${row.parameter}-${i}`}>
          <dt>{readableText(row.parameter) || 'Đầu vào'}</dt><dd><strong>{textValue(row.value)} {readableText(row.unit)}</strong><span>{sources[row.source_type] || readableText(row.source_type) || 'Chưa phân loại nguồn'}{readableText(row.source)?` · ${readableText(row.source)}`:''}</span>
            {readableText(row.timestamp) && <time dateTime={row.timestamp}>{localDate(row.timestamp,data.timezone)}</time>}
            {row.quality && <span>Chất lượng: {textValue(row.quality)}</span>}{row.freshness && <span>Độ mới: {textValue(row.freshness)}</span>}
            {numeric(row.age_seconds) && <span>Tuổi dữ liệu: {displayNumber(row.age_seconds)} giây</span>}
            {row.normalization && <span>Chuẩn hóa: {readableText(row.normalization) || textValue(row.normalization)}</span>}{row.fallback_reason && <span>Giới hạn: {readableText(row.fallback_reason) || textValue(row.fallback_reason)}</span>}
          </dd></div>)}</dl>:<p>Kết quả chưa cung cấp bảng nguồn đầu vào chi tiết.</p>}
        {omitted>0 && <p>Còn {omitted} dòng nguồn không được đưa vào bản xem này; xem trace đầy đủ ở backend.</p>}
        {data.water_balance && <dl className="irrigation-inputs">{Object.entries(data.water_balance).map(([key,value])=><div key={key}><dt>{key}</dt><dd>{textValue(value)}</dd></div>)}</dl>}
        {warnings.some(w=>warningText(w)!==w) && <details><summary>Mã cảnh báo kỹ thuật</summary><ul>{warnings.filter(w=>warningText(w)!==w).map((w,i)=><li key={i}>{w}</li>)}</ul></details>}
      </div>
    </details>
    <footer><Info size={14} aria-hidden="true"/> Kết quả hỗ trợ quyết định; phân tích này chưa gửi lệnh bật bơm.</footer>
  </section>;
}
