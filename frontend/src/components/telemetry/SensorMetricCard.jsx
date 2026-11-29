import React from 'react';
import { AlertCircle } from 'lucide-react';
import { getSensorPresentationMeta, parseReadingDisplay } from './sensorUiMeta';

/**
 * Modular AgriTech Sensor Card representing a single canonical telemetry reading
 * (air temperature, soil temperature, soil moisture, air humidity, pH, EC, salinity,
 * NPK nutrients, light intensity, or pump state).
 */
export default function SensorMetricCard({
  reading,
  variant = 'tile', // 'spotlight' | 'tile' | 'wide'
  isStale = false,
}) {
  if (!reading) return null;

  const meta = getSensorPresentationMeta(reading.key);
  const IconComponent = meta.icon;
  const display = parseReadingDisplay(reading);

  const cardClasses = [
    'ag-metric-card',
    `ag-metric-card--${variant}`,
    `ag-metric-card--tone-${meta.tone || 'neutral'}`,
    display.isMissing ? 'is-missing' : '',
    isStale ? 'is-stale' : '',
  ]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={cardClasses} role="group" aria-label={reading.label || reading.key}>
      <div className="ag-metric-card__info">
        <div className="ag-metric-card__top-row">
          <div className="ag-metric-card__icon-box" aria-hidden="true">
            {meta.chemicalSymbol ? (
              <span className="ag-metric-card__chem-symbol">{meta.chemicalSymbol}</span>
            ) : (
              <IconComponent size={variant === 'spotlight' ? 17 : 14} strokeWidth={2} />
            )}
          </div>
          <span className="ag-metric-card__domain">{meta.shortTag}</span>
        </div>

        <span className="ag-metric-card__label">{reading.label}</span>
      </div>

      <div className="ag-metric-card__value-wrap">
        {display.isMissing ? (
          <span className="ag-metric-card__missing">
            <AlertCircle size={13} aria-hidden="true" />
            <span>{display.primaryValue}</span>
          </span>
        ) : display.isActuator ? (
          <span
            className={`ag-metric-card__actuator-pill ${
              display.isActiveActuator ? 'is-on' : 'is-off'
            }`}
          >
            <span className="ag-metric-card__actuator-dot" aria-hidden="true" />
            <span>{display.primaryValue}</span>
            <span className="ag-metric-card__actuator-code">{display.unitText}</span>
          </span>
        ) : (
          <div className="ag-metric-card__figure-row">
            <span className="ag-metric-card__figure">{display.primaryValue}</span>
            {display.unitText && (
              <span className="ag-metric-card__unit">{display.unitText}</span>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
