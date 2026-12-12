import React, { useState, useId, useRef, useMemo } from 'react';
import {
  Activity,
  AlertTriangle,
  Wifi,
  WifiOff,
  Clock,
  History,
  Database,
  Info,
  RefreshCw,
  ServerCrash,
  CloudOff,
  Layers,
} from 'lucide-react';
import StationTelemetryCard from './telemetry/StationTelemetryCard';
import {
  formatVietnamTimestamp,
  getSensorPresentationMeta,
  parseNumericFromFormatted,
} from './telemetry/sensorUiMeta';
import './SensorTelemetryLedger.css';

function HistoricalEnvelopeSection({ stats, hoursRequested }) {
  if (!Array.isArray(stats) || stats.length === 0) return null;

  return (
    <section
      className="ag-history-section"
      aria-label={`Thống kê lịch sử trong ${hoursRequested} giờ qua`}
    >
      <div className="ag-section-heading">
        <div className="ag-section-heading__left">
          <History size={14} aria-hidden="true" />
          <h4 className="ag-section-heading__title">
            Biên độ lịch sử trong {hoursRequested} giờ qua
          </h4>
        </div>
        <span className="ag-section-heading__sub">
          Tổng hợp từ các bản ghi hợp lệ trong khung truy vấn
        </span>
      </div>

      <div
<<<<<<< HEAD
        className={`ag-history-grid ${stats.length === 1 ? 'ag-history-grid--single' : 'ag-history-grid--multi'
          }`}
=======
        className={`ag-history-grid ${
          stats.length === 1 ? 'ag-history-grid--single' : 'ag-history-grid--multi'
        }`}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
      >
        {stats.map((st, idx) => {
          const meta = getSensorPresentationMeta(st.key);
          const IconComp = meta.icon;
          const minNum = parseNumericFromFormatted(st.min);
          const avgNum = parseNumericFromFormatted(st.avg);
          const maxNum = parseNumericFromFormatted(st.max);

          let avgRatioPct = 50;
          if (
            minNum !== null &&
            avgNum !== null &&
            maxNum !== null &&
            maxNum > minNum
          ) {
            const rawPct = ((avgNum - minNum) / (maxNum - minNum)) * 100;
            avgRatioPct = Math.min(96, Math.max(4, rawPct));
          }

          const isTrailingOdd =
            stats.length > 1 && stats.length % 2 === 1 && idx === stats.length - 1;

          return (
            <div
              key={st.key || idx}
              className={`ag-history-card ${isTrailingOdd ? 'ag-history-card--span-full' : ''}`}
            >
              <div className="ag-history-card__top">
                <div className="ag-history-card__label-wrap">
                  <IconComp size={14} aria-hidden="true" />
                  <span className="ag-history-card__label">{st.label}</span>
                </div>
                <span className="ag-history-card__samples">
                  {st.sample_count} mẫu đo
                </span>
              </div>

              <div
                className="ag-history-track"
                role="img"
                aria-label={`Biên độ ${st.label}: thấp nhất ${st.min}, trung bình ${st.avg}, cao nhất ${st.max}`}
              >
                <div className="ag-history-track__rail">
                  <div
                    className="ag-history-track__fill"
                    style={{ width: `${avgRatioPct}%` }}
                  />
                  <span
                    className="ag-history-track__marker"
                    style={{ left: `${avgRatioPct}%` }}
                  />
                </div>
              </div>

              <dl className="ag-history-card__metrics">
                <div className="ag-history-card__stat">
                  <dt>Thấp nhất</dt>
                  <dd>{st.min}</dd>
                </div>
                <div className="ag-history-card__stat ag-history-card__stat--avg">
                  <dt>Trung bình</dt>
                  <dd>{st.avg}</dd>
                </div>
                <div className="ag-history-card__stat ag-history-card__stat--end">
                  <dt>Cao nhất</dt>
                  <dd>{st.max}</dd>
                </div>
              </dl>
            </div>
          );
        })}
      </div>
    </section>
  );
}

function TelemetryLoadingSkeleton() {
  return (
    <section
      className="ag-ledger not-prose"
      aria-busy="true"
      aria-live="polite"
      aria-label="Đang đồng bộ số liệu cảm biến IoT"
    >
      <div className="ag-ledger__header">
        <div className="ag-ledger__header-main">
          <div className="ag-skel ag-skel--eyebrow" />
          <div className="ag-skel ag-skel--title" />
        </div>
        <div className="ag-ledger__status-cluster">
          <div className="ag-skel ag-skel--pill" />
          <div className="ag-skel ag-skel--pill" />
        </div>
      </div>

      <div className="ag-station-grid ag-station-grid--multi">
        {[0, 1].map((idx) => (
          <div key={idx} className="ag-skel-card">
            <div className="ag-skel-card__top">
              <div className="ag-skel ag-skel--station-name" />
              <div className="ag-skel ag-skel--badge" />
            </div>
            <div className="ag-skel-card__metric" />
            <div className="ag-skel-card__footer">
              <div className="ag-skel ag-skel--timestamp" />
              <div className="ag-skel ag-skel--age" />
            </div>
          </div>
        ))}
      </div>

      <div className="ag-skel-footer">
        <div className="ag-skel ag-skel--meta" />
        <div className="ag-skel ag-skel--meta" />
        <div className="ag-skel ag-skel--meta" />
      </div>
    </section>
  );
}

function TelemetryErrorState({ error, onRetry }) {
  const errObj =
    typeof error === 'string'
      ? { message: error }
      : error || { message: 'Không thể kết nối tới dịch vụ truy vấn cảm biến.' };
  const queryTs = errObj.queryTimestamp
    ? formatVietnamTimestamp(errObj.queryTimestamp)
    : null;

  return (
    <section
      className="ag-ledger not-prose"
      role="alert"
      aria-label="Lỗi truy xuất dữ liệu cảm biến"
    >
      <div className="ag-error-state">
        <div className="ag-error-state__icon" aria-hidden="true">
          <ServerCrash size={20} strokeWidth={2} />
        </div>
        <div className="ag-error-state__body">
          <div className="ag-error-state__header">
            <span className="ag-error-state__eyebrow">GIÁN ĐOẠN TRUY VẤN IOT</span>
            <h3 className="ag-error-state__title">
              Không thể đồng bộ dữ liệu cảm biến từ hệ thống
            </h3>
          </div>
          <p className="ag-error-state__desc">{errObj.message}</p>
          <p className="ag-error-state__guard">
            Để bảo đảm tính chính xác nông học, hệ thống không tự suy đoán hoặc lấy thông số khác thay thế khi kết nối gặp sự cố.
          </p>

          <div className="ag-error-state__footer">
            {queryTs && queryTs.isValid && (
              <span className="ag-error-state__time">
                Thời điểm thử truy vấn:{' '}
                <time dateTime={queryTs.iso}>{queryTs.display}</time> {queryTs.tzLabel}
              </span>
            )}
            {typeof onRetry === 'function' && (
              <button
                type="button"
                onClick={onRetry}
                className="ag-retry-btn"
              >
                <RefreshCw size={14} aria-hidden="true" />
                <span>Thử truy vấn lại</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  );
}

export default function SensorTelemetryLedger({
  ledger,
  isLoading = false,
  error = null,
  onRetry = null,
}) {
  const headingId = useId();
  const tabRefs = useRef([]);
  const [selectedStationFilter, setSelectedStationFilter] = useState('ALL');

  const safePrimaryRows = Array.isArray(ledger?.primary_rows) ? ledger.primary_rows : [];
  const safeSecondaryRows = Array.isArray(ledger?.secondary_stale_rows)
    ? ledger.secondary_stale_rows
    : [];
  const safeTemporalStatus = ledger?.overall_temporal_status || 'NO_DATA';
  const safeAllMissing = Boolean(ledger?.all_requested_missing);
  const safeAnyOnline = Boolean(ledger?.any_device_online);
  const safeIsEmpty = safeTemporalStatus === 'NO_DATA' || safeAllMissing;

  const allStationRows = useMemo(
    () => [...safePrimaryRows, ...safeSecondaryRows],
    [safePrimaryRows, safeSecondaryRows]
  );

  const filterOptions = useMemo(() => {
    if (safeIsEmpty || allStationRows.length < 2) return [];
    return [
      {
        key: 'ALL',
        label: `Tất cả trạm (${allStationRows.length})`,
        isOnline: safeAnyOnline,
      },
      ...allStationRows.map((st) => ({
        key: st.station_name,
        label: `Trạm ${st.station_name}`,
        isOnline: Boolean(st.is_online),
        isStale: Boolean(st.is_out_of_window),
      })),
    ];
  }, [allStationRows, safeAnyOnline, safeIsEmpty]);

  if (isLoading) {
    return <TelemetryLoadingSkeleton />;
  }

  if (error || ledger?.status === 'error' || ledger?.error) {
    return (
      <TelemetryErrorState
        error={error || ledger?.error || 'Truy vấn cảm biến không thành công.'}
        onRetry={onRetry}
      />
    );
  }

  if (!ledger) return null;

  const {
    title = 'Số liệu quan trắc cảm biến',
    hours_requested = 24,
    query_timestamp = 'N/A',
    window_start_timestamp = 'N/A',
    overall_temporal_status = 'NO_DATA',
    any_device_online = false,
    source_label = 'ThingsBoard Cloud',
    raw_source = '',
    freshness_window_minutes = 10,
    primary_rows = [],
    secondary_stale_rows = [],
    historical_stats = [],
    missing_metric_labels = [],
    all_requested_missing = false,
    validation_warnings = [],
  } = ledger;

  const queryTs = formatVietnamTimestamp(query_timestamp);
  const windowStartTs = formatVietnamTimestamp(window_start_timestamp);
  const isPostgresFallback =
    /postgres|dự phòng/i.test(source_label) || /postgres/i.test(raw_source);

  const isStaleFallback =
    overall_temporal_status === 'NO_DATA_IN_WINDOW_HISTORICAL_FALLBACK';
  const isFresh = overall_temporal_status === 'CURRENT_FRESH';
  const isInWindowHistorical = overall_temporal_status === 'IN_WINDOW_HISTORICAL';
  const isNoData = overall_temporal_status === 'NO_DATA';
  const isEmpty = isNoData || all_requested_missing;

  const onlineStationCount = allStationRows.filter((s) => Boolean(s?.is_online)).length;
  const totalStationCount = allStationRows.length;

  // Ensure active station filter resets gracefully if ledger changes
  const effectiveStationFilter =
    selectedStationFilter === 'ALL' ||
<<<<<<< HEAD
      allStationRows.some((r) => r.station_name === selectedStationFilter)
=======
    allStationRows.some((r) => r.station_name === selectedStationFilter)
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
      ? selectedStationFilter
      : 'ALL';

  const filteredPrimaryRows =
    effectiveStationFilter === 'ALL'
      ? primary_rows
      : primary_rows.filter((r) => r.station_name === effectiveStationFilter);

  const filteredSecondaryRows =
    effectiveStationFilter === 'ALL'
      ? secondary_stale_rows
      : secondary_stale_rows.filter((r) => r.station_name === effectiveStationFilter);

  const maxPrimaryReadings = filteredPrimaryRows.reduce(
    (max, r) => Math.max(max, Array.isArray(r?.readings) ? r.readings.length : 0),
    0
  );
  const maxSecondaryReadings = filteredSecondaryRows.reduce(
    (max, r) => Math.max(max, Array.isArray(r?.readings) ? r.readings.length : 0),
    0
  );

  // Determine primary temporal status badge
  let statusBadgeLabel = `Trong khung ${hours_requested} giờ`;
  let statusBadgeVariant = 'in-window';
  if (isEmpty) {
    statusBadgeLabel = all_requested_missing
      ? 'Thiếu thông số yêu cầu'
      : 'Chưa có bản ghi';
    statusBadgeVariant = 'empty';
  } else if (isStaleFallback) {
    statusBadgeLabel = `Lịch sử ngoài khung ${hours_requested} giờ`;
    statusBadgeVariant = 'stale';
  } else if (isFresh) {
    statusBadgeLabel = 'Dữ liệu thời gian thực';
    statusBadgeVariant = 'fresh';
  }

  const handleFilterKeyDown = (e, idx) => {
    if (!filterOptions.length) return;
    let nextIdx = null;
    if (e.key === 'ArrowRight') {
      nextIdx = (idx + 1) % filterOptions.length;
    } else if (e.key === 'ArrowLeft') {
      nextIdx = (idx - 1 + filterOptions.length) % filterOptions.length;
    } else if (e.key === 'Home') {
      nextIdx = 0;
    } else if (e.key === 'End') {
      nextIdx = filterOptions.length - 1;
    }
    if (nextIdx !== null) {
      e.preventDefault();
      const targetOpt = filterOptions[nextIdx];
      setSelectedStationFilter(targetOpt.key);
      tabRefs.current[nextIdx]?.focus();
    }
  };

  return (
    <section className="ag-ledger not-prose" aria-labelledby={headingId}>
      {/* 1. Redesigned Header Zone: Eyebrow, Title, Temporal & Connectivity Status Cluster */}
      <header className="ag-ledger__header">
        <div className="ag-ledger__header-main">
          <div className="ag-ledger__eyebrow">
            <Activity size={13} aria-hidden="true" />
            <span>QUAN TRẮC CẢM BIẾN IOT · KHUNG {hours_requested} GIỜ</span>
          </div>
          <h3 id={headingId} className="ag-ledger__title">
            {title}
          </h3>
        </div>

        <div className="ag-ledger__status-cluster" role="status" aria-live="polite">
          <span className={`ag-status-badge ag-status-badge--${statusBadgeVariant}`}>
            {statusBadgeVariant === 'fresh' ? (
              <span className="ag-live-dot" aria-hidden="true" />
            ) : statusBadgeVariant === 'stale' ? (
              <AlertTriangle size={13} aria-hidden="true" />
            ) : statusBadgeVariant === 'in-window' ? (
              <Clock size={13} aria-hidden="true" />
            ) : (
              <Info size={13} aria-hidden="true" />
            )}
            <span>{statusBadgeLabel}</span>
          </span>

          {totalStationCount > 0 && (
            <span
<<<<<<< HEAD
              className={`ag-status-badge ${onlineStationCount > 0
                ? 'ag-status-badge--conn-online'
                : 'ag-status-badge--conn-offline'
                }`}
=======
              className={`ag-status-badge ${
                onlineStationCount > 0
                  ? 'ag-status-badge--conn-online'
                  : 'ag-status-badge--conn-offline'
              }`}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
              title="Trạng thái kết nối hiện tại của các trạm quan trắc"
            >
              {onlineStationCount > 0 ? (
                <Wifi size={13} aria-hidden="true" />
              ) : (
                <WifiOff size={13} aria-hidden="true" />
              )}
              <span>
                {onlineStationCount > 0
                  ? `${onlineStationCount}/${totalStationCount} trạm trực tuyến`
                  : `${totalStationCount} trạm ngoại tuyến`}
              </span>
            </span>
          )}
        </div>
      </header>

      {/* 2. Accessible Station Filter Bar (when >= 2 stations exist) */}
      {filterOptions.length >= 2 && (
        <div
          className="ag-filter-bar"
          role="tablist"
          aria-label="Lọc hiển thị theo trạm quan trắc"
        >
          {filterOptions.map((opt, idx) => {
            const isSelected = effectiveStationFilter === opt.key;
            return (
              <button
                key={opt.key}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                role="tab"
                aria-selected={isSelected}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => setSelectedStationFilter(opt.key)}
                onKeyDown={(e) => handleFilterKeyDown(e, idx)}
                className={`ag-filter-tab ${isSelected ? 'is-active' : ''}`}
              >
                {opt.key === 'ALL' ? (
                  <Layers size={13} aria-hidden="true" />
                ) : (
                  <span
<<<<<<< HEAD
                    className={`ag-filter-tab__dot ${opt.isOnline ? 'is-online' : 'is-offline'
                      }`}
=======
                    className={`ag-filter-tab__dot ${
                      opt.isOnline ? 'is-online' : 'is-offline'
                    }`}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
                    aria-hidden="true"
                  />
                )}
                <span>{opt.label}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* 3. Dedicated Empty States (NO_DATA or All Requested Metrics Missing) */}
      {isNoData && (
        <div className="ag-empty-state" role="region" aria-label="Chưa có dữ liệu cảm biến">
          <div className="ag-empty-state__icon" aria-hidden="true">
            <CloudOff size={22} strokeWidth={1.8} />
          </div>
          <div className="ag-empty-state__content">
            <h4 className="ag-empty-state__title">
              Không tìm thấy bản ghi trong {hours_requested} giờ gần nhất
            </h4>
            <p className="ag-empty-state__desc">
              Hệ thống chưa nhận được gói tin telemetry nào trong khoảng từ{' '}
              <strong>{windowStartTs.display}</strong> đến{' '}
              <strong>{queryTs.display}</strong>
              {queryTs.tzLabel ? ` (${queryTs.tzLabel})` : ''}.
            </p>
            <p className="ag-empty-state__hint">
              Gợi ý kiểm tra: nguồn pin/solar tại trạm đo ngoài đồng, kết nối mạng của gateway, hoặc thử mở rộng khung thời gian tra cứu lịch sử.
            </p>
          </div>
        </div>
      )}

      {!isNoData && all_requested_missing && (
        <div
          className="ag-empty-state ag-empty-state--missing-metric"
          role="region"
          aria-label="Thiếu thông số cảm biến yêu cầu"
        >
          <div className="ag-empty-state__icon" aria-hidden="true">
            <AlertTriangle size={22} strokeWidth={1.8} />
          </div>
          <div className="ag-empty-state__content">
            <h4 className="ag-empty-state__title">
              Chưa ghi nhận giá trị hợp lệ cho thông số được yêu cầu
            </h4>
            <p className="ag-empty-state__desc">
              Tính đến thời điểm truy vấn <strong>{queryTs.display}</strong>
              {queryTs.tzLabel ? ` (${queryTs.tzLabel})` : ''}, các trạm chưa gửi số liệu hợp lệ cho:{' '}
              <strong>{missing_metric_labels.join(', ')}</strong>.
            </p>
            <p className="ag-empty-state__hint">
              Nguyên tắc minh bạch dữ liệu IoT: hệ thống tuyệt đối không tự ý dùng thông số khác để thay thế cho cảm biến đang thiếu.
            </p>
          </div>
        </div>
      )}

      {/* 4. Semantic Temporal & Connectivity Warning Banners */}
      {!isEmpty && isStaleFallback && (
        <div
          className="ag-banner ag-banner--stale"
          role="region"
          aria-label="Cảnh báo độ tươi dữ liệu"
        >
          <AlertTriangle size={17} className="ag-banner__icon" aria-hidden="true" />
          <div className="ag-banner__body">
            <p className="ag-banner__title">
              Cảnh báo dữ liệu cũ — Không có bản ghi mới trong {hours_requested} giờ qua
            </p>
            <p className="ag-banner__text">
              Khung truy vấn từ <strong>{windowStartTs.display}</strong> đến{' '}
              <strong>{queryTs.display}</strong> không có dữ liệu mới
              {!any_device_online ? ' và các trạm hiện đang ngoại tuyến' : ''}. Các thẻ dưới đây chỉ hiển thị{' '}
              <strong>số liệu lịch sử ghi nhận lần cuối</strong> để tham khảo, không phản ánh điều kiện tức thời ngoài đồng.
            </p>
          </div>
        </div>
      )}

      {!isEmpty && !isStaleFallback && !any_device_online && (
        <div
          className="ag-banner ag-banner--offline"
          role="region"
          aria-label="Thông báo kết nối thiết bị"
        >
          <WifiOff size={16} className="ag-banner__icon" aria-hidden="true" />
          <div className="ag-banner__body">
            <p className="ag-banner__title">
              Các trạm quan trắc hiện đang ngoại tuyến
            </p>
            <p className="ag-banner__text">
              Số liệu hiển thị bên dưới là gói tin hợp lệ gần nhất đã đồng bộ trong khung{' '}
              <strong>{hours_requested} giờ</strong> trước khi thiết bị tạm ngắt kết nối.
            </p>
          </div>
        </div>
      )}

      {!isEmpty && isInWindowHistorical && any_device_online && (
        <div
          className="ag-banner ag-banner--info"
          role="region"
          aria-label="Thông tin độ tươi dữ liệu"
        >
          <Clock size={16} className="ag-banner__icon" aria-hidden="true" />
          <div className="ag-banner__body">
            <p className="ag-banner__text">
              Bản ghi nằm trong khung <strong>{hours_requested} giờ</strong> yêu cầu nhưng đã qua ngưỡng thời gian thực ({freshness_window_minutes} phút). Kiểm tra thời điểm cảm biến ghi nhận trên từng thẻ trạm.
            </p>
          </div>
        </div>
      )}

      {/* 5. Primary Station Sensor Cards */}
      {!all_requested_missing && filteredPrimaryRows.length > 0 && (
        <div className="ag-stations-section">
          <div className="ag-section-heading">
            <div className="ag-section-heading__left">
              {isStaleFallback ? (
                <History size={14} aria-hidden="true" />
              ) : (
                <Activity size={14} aria-hidden="true" />
              )}
              <h4 className="ag-section-heading__title">
                {isStaleFallback
                  ? 'Bản ghi lịch sử gần nhất (ngoài khung thời gian yêu cầu)'
                  : isFresh
                    ? 'Số liệu trạm quan trắc hiện tại'
                    : `Số liệu trạm quan trắc trong khung ${hours_requested} giờ`}
              </h4>
            </div>
          </div>

          <div
<<<<<<< HEAD
            className={`ag-station-grid ${filteredPrimaryRows.length === 1
              ? 'ag-station-grid--single'
              : maxPrimaryReadings > 2
                ? 'ag-station-grid--multi ag-station-grid--rich'
                : 'ag-station-grid--multi'
              }`}
=======
            className={`ag-station-grid ${
              filteredPrimaryRows.length === 1
                ? 'ag-station-grid--single'
                : maxPrimaryReadings > 2
                  ? 'ag-station-grid--multi ag-station-grid--rich'
                  : 'ag-station-grid--multi'
            }`}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
          >
            {filteredPrimaryRows.map((row, idx) => (
              <StationTelemetryCard
                key={`${row.station_name}-${idx}`}
                station={row}
                hoursRequested={hours_requested}
                index={idx}
              />
            ))}
          </div>
        </div>
      )}

      {/* 6. Secondary Out-of-Window Station Cards (Mixed Freshness Across Fleet) */}
      {!all_requested_missing && filteredSecondaryRows.length > 0 && (
        <div className="ag-stations-section ag-stations-section--secondary">
          <div className="ag-section-heading">
            <div className="ag-section-heading__left">
              <History size={14} aria-hidden="true" />
              <h4 className="ag-section-heading__title">
                Trạm chỉ có dữ liệu lịch sử cũ ngoài khung {hours_requested} giờ
              </h4>
            </div>
          </div>

          <div
<<<<<<< HEAD
            className={`ag-station-grid ${filteredSecondaryRows.length === 1
              ? 'ag-station-grid--single'
              : maxSecondaryReadings > 2
                ? 'ag-station-grid--multi ag-station-grid--rich'
                : 'ag-station-grid--multi'
              }`}
=======
            className={`ag-station-grid ${
              filteredSecondaryRows.length === 1
                ? 'ag-station-grid--single'
                : maxSecondaryReadings > 2
                  ? 'ag-station-grid--multi ag-station-grid--rich'
                  : 'ag-station-grid--multi'
            }`}
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
          >
            {filteredSecondaryRows.map((row, idx) => (
              <StationTelemetryCard
                key={`stale-${row.station_name}-${idx}`}
                station={row}
                hoursRequested={hours_requested}
                index={idx}
              />
            ))}
          </div>
        </div>
      )}

      {/* 7. Historical Statistical Summary (Strictly Separated from Latest Readings) */}
      {!all_requested_missing && historical_stats.length > 0 && (
        <HistoricalEnvelopeSection
          stats={historical_stats}
          hoursRequested={hours_requested}
        />
      )}

      {/* 8. Partial Missing Metrics or Physical Validation Warnings */}
      {!all_requested_missing && missing_metric_labels.length > 0 && (
        <div className="ag-banner ag-banner--offline">
          <Info size={16} className="ag-banner__icon" aria-hidden="true" />
          <div className="ag-banner__body">
            <p className="ag-banner__text">
              Thông số chưa có bản ghi hợp lệ tại thời điểm truy vấn:{' '}
              <strong>{missing_metric_labels.join(', ')}</strong>.
            </p>
          </div>
        </div>
      )}

      {validation_warnings.length > 0 && (
        <div
          className="ag-banner ag-banner--stale"
          role="region"
          aria-label="Cảnh báo kiểm định vật lý cảm biến"
        >
          <AlertTriangle size={16} className="ag-banner__icon" aria-hidden="true" />
          <div className="ag-banner__body">
            <p className="ag-banner__title">Cảnh báo kiểm định chất lượng dữ liệu</p>
            <ul className="ag-banner__list">
              {validation_warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {/* 9. Provenance & Temporal Grounding Audit Footer */}
      <footer className="ag-provenance" aria-label="Thông tin truy vết nguồn dữ liệu">
        <dl className="ag-provenance__grid">
          <div className="ag-provenance__item">
            <dt>
              <Clock size={12} aria-hidden="true" />
              <span>Thời điểm truy vấn AI</span>
            </dt>
            <dd>
              {queryTs.isValid ? (
                <>
                  <time dateTime={queryTs.iso}>{queryTs.display}</time>
                  <span className="ag-tz-tag">{queryTs.tzLabel}</span>
                </>
              ) : (
                <span>{queryTs.display}</span>
              )}
            </dd>
          </div>

          <div className="ag-provenance__item">
            <dt>
              <Database size={12} aria-hidden="true" />
              <span>Nguồn đồng bộ</span>
            </dt>
            <dd>
              <span>{source_label}</span>
              {isPostgresFallback && (
                <span className="ag-provenance__fallback-chip">Dự phòng</span>
              )}
            </dd>
          </div>

          <div className="ag-provenance__item">
            <dt>
              <Activity size={12} aria-hidden="true" />
              <span>Chu kỳ dữ liệu tươi</span>
            </dt>
            <dd>≤ {freshness_window_minutes} phút (gửi mẫu mỗi 5 phút)</dd>
          </div>
        </dl>
      </footer>
    </section>
  );
}
