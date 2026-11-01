import { useState, useEffect, useRef, useCallback } from 'react';
import useStore from '../store/useStore';
import api from '../lib/api';

/**
 * Production-ready Polling telemetry hook.
 * Replaces legacy WebSocket with reliable, firewall-friendly HTTP polling (15s interval).
 * Keeps exact same interface so Dashboard.jsx remains 100% compatible.
 */
export function useTelemetryWebSocket(farmId) {
  const liveData = useStore(state => state.telemetry);
  const updateTelemetry = useStore(state => state.updateTelemetry);

  const [isConnected, setIsConnected] = useState(true);
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const isMountedRef = useRef(true);

  const parseNumber = useCallback((value) => {
    if (value == null || value === '') return undefined;
    if (typeof value === 'boolean') return value ? 1 : 0;
    if (typeof value === 'string') {
      const normalized = value.trim().toLowerCase();
      if (['true', 'on', 'open', 'enabled', '1', '1.0'].includes(normalized)) return 1;
      if (['false', 'off', 'close', 'closed', 'disabled', '0', '0.0'].includes(normalized)) return 0;
      const numeric = Number(value);
      return Number.isFinite(numeric) ? numeric : undefined;
    }
    const numeric = Number(value);
    return Number.isFinite(numeric) ? numeric : undefined;
  }, []);

  const fetchLatestTelemetry = useCallback(async () => {
    if (!farmId) return;
    try {
      let rawData = null;
      // Try /hardware/history first (includes device status and latest merged readings)
      try {
        const res = await api.get('/hardware/history', {
          params: { farm_id: farmId, limit: 1 },
        });
        const resData = res?.data?.data || res?.data;
        if (resData?.latest) {
          rawData = resData.latest;
        } else if (Array.isArray(resData) && resData.length > 0) {
          rawData = resData[resData.length - 1];
        } else if (Array.isArray(resData?.items) && resData.items.length > 0) {
          rawData = resData.items[resData.items.length - 1];
        }
      } catch {
        // Fallback to /telemetry/farm/{farm_id}/latest
        try {
          const res = await api.get(`/telemetry/farm/${farmId}/latest`, {
            params: { limit: 1 },
          });
          const items = res?.data || [];
          if (Array.isArray(items) && items.length > 0) {
            rawData = items[0];
          }
        } catch {
          // Ignore fallback error
        }
      }

      if (!isMountedRef.current || !rawData) return;

      const parsedFields = {
        temperature: parseNumber(rawData.temperature ?? rawData.sht_temp ?? rawData.temp ?? rawData.air_temp),
        humidity: parseNumber(rawData.humidity ?? rawData.sht_hum ?? rawData.hum ?? rawData.air_hum),
        soilMoisture: parseNumber(rawData.soilMoisture ?? rawData.soil_moisture ?? rawData.moisture ?? rawData.soilHumidity),
        soilTemperature: parseNumber(rawData.soilTemperature ?? rawData.soil_temperature ?? rawData.soil_temp ?? rawData.soilTemp),
        light: parseNumber(rawData.light ?? rawData.light_level),
        ph: parseNumber(rawData.ph ?? rawData.pH ?? rawData.soil_ph),
        ec: parseNumber(rawData.ec ?? rawData.conductivity ?? rawData.soil_ec ?? rawData.soilEC),
        n: parseNumber(rawData.n ?? rawData.npk_n ?? rawData.nitrogen ?? rawData.N),
        p: parseNumber(rawData.p ?? rawData.npk_p ?? rawData.phosphorus ?? rawData.P),
        k: parseNumber(rawData.k ?? rawData.npk_k ?? rawData.potassium ?? rawData.K),
        pump: parseNumber(rawData.pump ?? rawData.pump_status ?? rawData.pumpStatus ?? rawData.pump_state ?? rawData.pumpState),
      };

      const cleanUpdates = {};
      for (const [k, v] of Object.entries(parsedFields)) {
        if (v !== undefined) cleanUpdates[k] = v;
      }

      if (Object.keys(cleanUpdates).length > 0) {
        updateTelemetry(cleanUpdates);
        setLastUpdated(new Date());
        setIsConnected(true);
      }
    } catch {
      if (isMountedRef.current) {
        setIsConnected(false);
      }
    }
  }, [farmId, parseNumber, updateTelemetry]);

  useEffect(() => {
    isMountedRef.current = true;
    fetchLatestTelemetry();

    // Periodic polling every 15s for fresh telemetry
    const interval = setInterval(fetchLatestTelemetry, 15000);

    return () => {
      isMountedRef.current = false;
      clearInterval(interval);
    };
  }, [fetchLatestTelemetry]);

  return {
    liveData,
    isConnected,
    isReconnecting,
    lastUpdated,
    isPolling: true,
  };
}

export const useTelemetry = useTelemetryWebSocket;
