import React, { useId } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Radio, Wifi, WifiOff, Clock, History } from 'lucide-react';
import DeviceIdCopyChip from './DeviceIdCopyChip';
import SensorMetricCard from './SensorMetricCard';
import { formatVietnamTimestamp } from './sensorUiMeta';

/**
 * Physical Field Station Card (`<article>`).
 * Clearly separates station identity, live connectivity (`Trực tuyến` / `Ngoại tuyến`),
 * data freshness (`Thời gian thực` / `Trong khung` / `Ngoài khung`), modular sensor metric cards,
 * and exact sensor measurement timestamp (`Cảm biến ghi nhận` in GMT+7).
 */
export default function StationTelemetryCard({
  station,
  hoursRequested = 24,
  index = 0,
}) {
  const headingId = useId();
  const prefersReducedMotion = useReducedMotion();

  if (!station) return null;

  const {
    station_name = 'Trạm quan trắc',
    device_id = '',
    is_online = false,
    recorded_at = 'N/A',
    age_human_vi = '',
    is_fresh = false,
    is_out_of_window = false,
    readings = [],
  } = station;

  const validReadings = Array.isArray(readings) ? readings : [];
  const recordedTs = formatVietnamTimestamp(recorded_at);
  const isSingleMetric = validReadings.length === 1;
  const hasOddMultiCount = validReadings.length > 1 && validReadings.length % 2 === 1;

  let freshnessLabel = `Trong khung ${hoursRequested}h`;
  let freshnessModifier = 'in-window';
  if (is_out_of_window) {
    freshnessLabel = 'Lịch sử ngoài khung';
    freshnessModifier = 'stale';
  } else if (is_fresh) {
    freshnessLabel = 'Thời gian thực';
    freshnessModifier = 'fresh';
  }

  const motionProps = prefersReducedMotion
    ? {}
    : {
        initial: { opacity: 0, y: 8 },
        animate: { opacity: 1, y: 0 },
        transition: {
          type: 'spring',
          stiffness: 100,
          damping: 20,
          delay: Math.min(index * 0.045, 0.18),
        },
      };

  return (
    <motion.article
      {...motionProps}
      aria-labelledby={headingId}
      className={`ag-station-card ${is_out_of_window ? 'ag-station-card--stale' : ''} ${
        !is_online ? 'ag-station-card--offline' : ''
      }`}
    >
      {/* 1. Station Identity & Status Badges */}
      <header className="ag-station-card__header">
        <div className="ag-station-card__identity">
          <div className="ag-station-card__node-icon" aria-hidden="true">
            <Radio size={15} strokeWidth={2} />
          </div>
          <div className="ag-station-card__title-group">
            <h4 id={headingId} className="ag-station-card__name">
              Trạm {station_name}
            </h4>
            {device_id && device_id !== station_name && (
              <DeviceIdCopyChip deviceId={device_id} />
            )}
          </div>
        </div>

        <div className="ag-station-card__badges">
          <span
            className={`ag-pill ag-pill--freshness-${freshnessModifier}`}
            title={
              is_out_of_window
                ? `Bản ghi nằm ngoài khung ${hoursRequested} giờ yêu cầu`
                : is_fresh
                  ? 'Dữ liệu mới trong ngưỡng thời gian thực'
                  : `Bản ghi hợp lệ trong khung ${hoursRequested} giờ`
            }
          >
            {is_out_of_window ? (
              <History size={12} aria-hidden="true" />
            ) : is_fresh ? (
              <span className="ag-live-dot" aria-hidden="true" />
            ) : (
              <Clock size={12} aria-hidden="true" />
            )}
            <span>{freshnessLabel}</span>
          </span>

          <span
            className={`ag-pill ${
              is_online ? 'ag-pill--conn-online' : 'ag-pill--conn-offline'
            }`}
          >
            {is_online ? (
              <Wifi size={12} aria-hidden="true" />
            ) : (
              <WifiOff size={12} aria-hidden="true" />
            )}
            <span>{is_online ? 'Trực tuyến' : 'Ngoại tuyến'}</span>
          </span>
        </div>
      </header>

      {/* 2. Responsive Sensor Metric Cards */}
      <div
        className={`ag-metric-grid ${
          isSingleMetric ? 'ag-metric-grid--single' : 'ag-metric-grid--multi'
        }`}
      >
        {validReadings.map((reading, rIdx) => {
          const isTrailingOdd = hasOddMultiCount && rIdx === validReadings.length - 1;
          const cardVariant = isSingleMetric
            ? 'spotlight'
            : isTrailingOdd
              ? 'wide'
              : 'tile';
          return (
            <SensorMetricCard
              key={`${reading.key}-${rIdx}`}
              reading={reading}
              variant={cardVariant}
              isStale={is_out_of_window}
            />
          );
        })}
      </div>

      {/* 3. Explicit Sensor Measurement Timestamp Footer (Strictly separated from Query Time) */}
      <footer className="ag-station-card__footer">
        <div className="ag-station-card__time-block">
          <span className="ag-station-card__time-caption">
            <Clock size={12} aria-hidden="true" />
            <span>Cảm biến ghi nhận:</span>
          </span>
          <div className="ag-station-card__time-val-wrap">
            {recordedTs.isValid ? (
              <>
                <time dateTime={recordedTs.iso} className="ag-station-card__timestamp">
                  {recordedTs.display}
                </time>
                <span className="ag-tz-tag">{recordedTs.tzLabel}</span>
              </>
            ) : (
              <span className="ag-station-card__timestamp">{recordedTs.display}</span>
            )}
          </div>
        </div>

        {age_human_vi && (
          <div className="ag-station-card__age-pill" title="Độ trễ tính từ lúc cảm biến đo đến thời điểm truy vấn">
            <span>Cách truy vấn {age_human_vi}</span>
          </div>
        )}
      </footer>
    </motion.article>
  );
}
