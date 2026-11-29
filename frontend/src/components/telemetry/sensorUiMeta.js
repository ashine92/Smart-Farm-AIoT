import {
  Thermometer,
  Droplets,
  Sprout,
  FlaskConical,
  Zap,
  Waves,
  Leaf,
  Sun,
  Power,
  Activity,
  Gauge,
} from 'lucide-react';

/**
 * Purely presentational metadata for IoT sensor categories and icons.
 * Contains ZERO hardcoded sensor values, device states, or agronomic business thresholds.
 */
const SENSOR_PRESENTATION_MAP = {
  temperature: {
    icon: Thermometer,
    domainKey: 'air',
    domainLabel: 'Vi khí hậu không khí',
    shortTag: 'Không khí',
    tone: 'emerald',
  },
  humidity: {
    icon: Droplets,
    domainKey: 'air',
    domainLabel: 'Vi khí hậu không khí',
    shortTag: 'Không khí',
    tone: 'teal',
  },
  light: {
    icon: Sun,
    domainKey: 'air',
    domainLabel: 'Bức xạ & Ánh sáng',
    shortTag: 'Ánh sáng',
    tone: 'amber',
  },
  soil_temperature: {
    icon: Thermometer,
    domainKey: 'soil',
    domainLabel: 'Vật lý đất vùng rễ',
    shortTag: 'Đất vùng rễ',
    tone: 'emerald',
  },
  soil_temp: {
    icon: Thermometer,
    domainKey: 'soil',
    domainLabel: 'Vật lý đất vùng rễ',
    shortTag: 'Đất vùng rễ',
    tone: 'emerald',
  },
  soil_moisture: {
    icon: Sprout,
    domainKey: 'soil',
    domainLabel: 'Vật lý đất vùng rễ',
    shortTag: 'Đất vùng rễ',
    tone: 'emerald',
  },
  moisture: {
    icon: Sprout,
    domainKey: 'soil',
    domainLabel: 'Vật lý đất vùng rễ',
    shortTag: 'Đất vùng rễ',
    tone: 'emerald',
  },
  ph: {
    icon: FlaskConical,
    domainKey: 'soil_chemistry',
    domainLabel: 'Hóa lý đất',
    shortTag: 'Hóa lý · pH',
    defaultUnitTag: 'pH',
    tone: 'teal',
  },
  ec: {
    icon: Zap,
    domainKey: 'soil_chemistry',
    domainLabel: 'Hóa lý đất',
    shortTag: 'Hóa lý · EC',
    tone: 'teal',
  },
  conductivity: {
    icon: Zap,
    domainKey: 'soil_chemistry',
    domainLabel: 'Hóa lý đất',
    shortTag: 'Hóa lý · EC',
    tone: 'teal',
  },
  salinity: {
    icon: Waves,
    domainKey: 'soil_chemistry',
    domainLabel: 'Hóa lý đất',
    shortTag: 'Hóa lý · Độ mặn',
    tone: 'teal',
  },
  npk_n: {
    icon: Leaf,
    domainKey: 'soil_nutrient',
    domainLabel: 'Dinh dưỡng đa lượng',
    shortTag: 'NPK · Đạm (N)',
    chemicalSymbol: 'N',
    tone: 'emerald',
  },
  npk_p: {
    icon: Sprout,
    domainKey: 'soil_nutrient',
    domainLabel: 'Dinh dưỡng đa lượng',
    shortTag: 'NPK · Lân (P)',
    chemicalSymbol: 'P',
    tone: 'emerald',
  },
  npk_k: {
    icon: Activity,
    domainKey: 'soil_nutrient',
    domainLabel: 'Dinh dưỡng đa lượng',
    shortTag: 'NPK · Kali (K)',
    chemicalSymbol: 'K',
    tone: 'emerald',
  },
  pump: {
    icon: Power,
    domainKey: 'actuator',
    domainLabel: 'Thiết bị chấp hành',
    shortTag: 'Hệ thống tưới',
    isActuator: true,
    tone: 'emerald',
  },
};

const DEFAULT_PRESENTATION = {
  icon: Gauge,
  domainKey: 'general',
  domainLabel: 'Thông số quan trắc',
  shortTag: 'Cảm biến IoT',
  tone: 'neutral',
};

export function getSensorPresentationMeta(metricKey) {
  const normalized = String(metricKey || '').trim().toLowerCase();
  return SENSOR_PRESENTATION_MAP[normalized] || DEFAULT_PRESENTATION;
}

/**
 * Separates numeric readout and unit from a backend reading entry while preserving
 * exact precision and formatting delivered by `sensor_registry.py`.
 */
export function parseReadingDisplay(reading) {
  if (!reading || typeof reading !== 'object') {
    return {
      isMissing: true,
      isActuator: false,
      isActiveActuator: false,
      primaryValue: 'Thiếu dữ liệu',
      unitText: '',
      rawFormatted: 'Thiếu dữ liệu',
    };
  }

  const key = String(reading.key || '').trim().toLowerCase();
  const meta = getSensorPresentationMeta(key);
  const rawFormatted = String(reading.formatted ?? '').trim();
  const hasNullValue = reading.value === null || reading.value === undefined || reading.value === '';

  if (reading.missing || (hasNullValue && (!rawFormatted || rawFormatted === 'Thiếu dữ liệu'))) {
    return {
      isMissing: true,
      isActuator: Boolean(meta.isActuator),
      isActiveActuator: false,
      primaryValue: rawFormatted || 'Thiếu dữ liệu',
      unitText: '',
      rawFormatted: rawFormatted || 'Thiếu dữ liệu',
    };
  }

  if (key === 'pump' || meta.isActuator) {
    const numVal = Number(reading.value);
    const isOn = !Number.isNaN(numVal)
      ? numVal > 0.5
      : /bật|\bon\b/i.test(rawFormatted);
    return {
      isMissing: false,
      isActuator: true,
      isActiveActuator: isOn,
      primaryValue: isOn ? 'Đang BẬT' : 'Đang TẮT',
      unitText: isOn ? 'ON' : 'OFF',
      rawFormatted: rawFormatted || (isOn ? 'Đang BẬT (ON)' : 'Đang TẮT (OFF)'),
    };
  }

  const unit = String(reading.unit || '').trim();
  if (rawFormatted && unit && rawFormatted.endsWith(unit)) {
    const numPart = rawFormatted.slice(0, rawFormatted.length - unit.length).trim();
    if (numPart) {
      return {
        isMissing: false,
        isActuator: false,
        isActiveActuator: false,
        primaryValue: numPart,
        unitText: unit,
        rawFormatted,
      };
    }
  }

  const fallbackUnit = unit || meta.defaultUnitTag || '';
  const primaryValue = rawFormatted || String(reading.value ?? '');

  return {
    isMissing: false,
    isActuator: false,
    isActiveActuator: false,
    primaryValue,
    unitText: fallbackUnit,
    rawFormatted: rawFormatted || `${primaryValue}${fallbackUnit ? ` ${fallbackUnit}` : ''}`,
  };
}

/**
 * Deterministic Vietnam Timezone (`Asia/Ho_Chi_Minh`, GMT+7) formatter.
 * Handles:
 * - Backend formatted strings: `DD/MM/YYYY HH:MM:SS` or `DD-MM-YYYY HH:MM:SS`
 * - ISO-8601 strings (`Z` or explicit offset or naive)
 * - Epoch seconds / milliseconds
 * Returns unified `DD/MM/YYYY · HH:MM:SS` display text + valid ISO-8601 `dateTime` (`+07:00`) for `<time>`.
 */
export function formatVietnamTimestamp(rawTs) {
  if (rawTs === null || rawTs === undefined) {
    return {
      isValid: false,
      display: 'Chưa xác định',
      datePart: '',
      timePart: '',
      iso: undefined,
      tzLabel: '',
    };
  }

  if (typeof rawTs === 'number' && Number.isFinite(rawTs) && rawTs > 0) {
    const ms = rawTs > 1e11 ? rawTs : rawTs * 1000;
    return formatDateInHoChiMinh(new Date(ms));
  }

  const rawStr = String(rawTs).trim();
  if (!rawStr || /^(?:n\/a|none|null|unknown|--)$/i.test(rawStr)) {
    return {
      isValid: false,
      display: 'Chưa xác định',
      datePart: '',
      timePart: '',
      iso: undefined,
      tzLabel: '',
    };
  }

  // 1. Canonical Vietnam format from backend `format_vn_timestamp`: DD/MM/YYYY HH:MM:SS
  const vnMatch = rawStr.match(
    /^(\d{2})[/-](\d{2})[/-](\d{4})(?:\s*(?:·|-|,)?\s*(\d{2}):(\d{2})(?::(\d{2}))?)?$/
  );
  if (vnMatch) {
    const [, dd, mm, yyyy, hh = '00', mi = '00', ss = '00'] = vnMatch;
    const hasTime = vnMatch[4] !== undefined;
    const datePart = `${dd}/${mm}/${yyyy}`;
    const timePart = hasTime ? `${hh}:${mi}:${ss}` : '';
    return {
      isValid: true,
      display: hasTime ? `${datePart} · ${timePart}` : datePart,
      datePart,
      timePart,
      iso: `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}+07:00`,
      tzLabel: 'GMT+7',
    };
  }

  // 2. Pure numeric string (epoch s or ms)
  if (/^\d{10,13}(?:\.\d+)?$/.test(rawStr)) {
    const num = Number(rawStr);
    const ms = num > 1e11 ? num : num * 1000;
    return formatDateInHoChiMinh(new Date(ms));
  }

  // 3. ISO-8601 or YYYY-MM-DD HH:MM:SS
  let isoCandidate = rawStr;
  if (/^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}/.test(isoCandidate)) {
    isoCandidate = isoCandidate.replace(/\s+/, 'T');
  }
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(isoCandidate)) {
    isoCandidate = `${isoCandidate}+07:00`;
  }

  const parsedDate = new Date(isoCandidate);
  if (!Number.isNaN(parsedDate.getTime())) {
    return formatDateInHoChiMinh(parsedDate);
  }

  // 4. Descriptive fallback string (e.g. "24 giờ trước")
  return {
    isValid: false,
    display: rawStr,
    datePart: '',
    timePart: '',
    iso: undefined,
    tzLabel: '',
  };
}

function formatDateInHoChiMinh(dateObj) {
  if (!(dateObj instanceof Date) || Number.isNaN(dateObj.getTime())) {
    return {
      isValid: false,
      display: 'Chưa xác định',
      datePart: '',
      timePart: '',
      iso: undefined,
      tzLabel: '',
    };
  }

  try {
    const formatter = new Intl.DateTimeFormat('en-GB', {
      timeZone: 'Asia/Ho_Chi_Minh',
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
    });
    const parts = formatter.formatToParts(dateObj);
    const partMap = {};
    for (const p of parts) {
      if (p.type !== 'literal') {
        partMap[p.type] = p.value;
      }
    }
    const dd = partMap.day || '01';
    const mm = partMap.month || '01';
    const yyyy = partMap.year || '1970';
    const hh = partMap.hour === '24' ? '00' : (partMap.hour || '00');
    const mi = partMap.minute || '00';
    const ss = partMap.second || '00';

    const datePart = `${dd}/${mm}/${yyyy}`;
    const timePart = `${hh}:${mi}:${ss}`;
    return {
      isValid: true,
      display: `${datePart} · ${timePart}`,
      datePart,
      timePart,
      iso: `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}+07:00`,
      tzLabel: 'GMT+7',
    };
  } catch {
    return {
      isValid: false,
      display: dateObj.toISOString(),
      datePart: '',
      timePart: '',
      iso: dateObj.toISOString(),
      tzLabel: 'UTC',
    };
  }
}

/**
 * Extracts numeric float from formatted historical stat strings (e.g. "27.7°C" -> 27.7)
 * strictly for proportional min-avg-max range bar geometry without hardcoded bounds.
 */
export function parseNumericFromFormatted(raw) {
  if (typeof raw === 'number' && Number.isFinite(raw)) return raw;
  if (!raw) return null;
  const match = String(raw).match(/[+-]?\d+(?:\.\d+)?/);
  if (!match) return null;
  const val = Number(match[0]);
  return Number.isFinite(val) ? val : null;
}

export function shortenDeviceIdentifier(rawId) {
  const s = String(rawId || '').trim();
  if (!s || s === 'N/A' || s === 'unknown_device') return '';
  if (s.length <= 16) return s;
  return `${s.slice(0, 8)}…${s.slice(-4)}`;
}
