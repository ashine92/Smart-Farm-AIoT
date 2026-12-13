import { useState, useEffect, useRef, useCallback } from 'react';
import useStore from '../store/useStore';
import api from '../lib/api';

/**
 * Production-ready Telemetry hook:
 * - Automatic background HTTP polling (10s interval) from Thingsboard/Hardware history.
 * - Parses and normalizes all sensor telemetry: climate (temp, hum, SHT30), soil (moisture, temp, pH, EC, salinity),
 *   nutrients (NPK), and pump state (with requested/acknowledged/observed distinction).
 * - WebSocket completely removed to avoid connection failure spam and ensure clean reliable polling.
 */
export function useTelemetry(farmId) {
  const liveData = useStore(state => state.telemetry);
  const updateTelemetry = useStore(state => state.updateTelemetry);

  const [isConnected, setIsConnected] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const isMountedRef = useRef(true);
  const pollAbortRef = useRef(null);
  const pollSeqRef = useRef(0);
  const lastAppliedTsRef = useRef(0);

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

  const handleRawTelemetry = useCallback((rawData) => {
    if (!rawData || !isMountedRef.current) return;

    const parsedFields = {
      temperature: parseNumber(rawData.temperature ?? rawData.sht_temp ?? rawData.temp ?? rawData.air_temp),
      sht_temp: parseNumber(rawData.sht_temp),
      humidity: parseNumber(rawData.humidity ?? rawData.sht_hum ?? rawData.hum ?? rawData.air_hum),
      sht_hum: parseNumber(rawData.sht_hum),
      soilMoisture: parseNumber(rawData.soilMoisture ?? rawData.soil_moisture ?? rawData.moisture ?? rawData.soilHumidity),
      soilTemperature: parseNumber(rawData.soilTemperature ?? rawData.soil_temperature ?? rawData.soil_temp ?? rawData.soilTemp),
      soil_temp: parseNumber(rawData.soil_temp ?? rawData.soil_temperature ?? rawData.soilTemperature ?? rawData.soilTemp),
      light: parseNumber(rawData.light ?? rawData.light_level),
      ph: parseNumber(rawData.ph ?? rawData.pH ?? rawData.soil_ph),
      ec: parseNumber(rawData.ec ?? rawData.conductivity ?? rawData.soil_ec ?? rawData.soilEC),
      salinity: parseNumber(rawData.salinity ?? rawData.soil_salinity),
      n: parseNumber(rawData.n ?? rawData.npk_n ?? rawData.nitrogen ?? rawData.N),
      p: parseNumber(rawData.p ?? rawData.npk_p ?? rawData.phosphorus ?? rawData.P),
      k: parseNumber(rawData.k ?? rawData.npk_k ?? rawData.potassium ?? rawData.K),
      pump: parseNumber(rawData.pump ?? rawData.pump_status ?? rawData.pumpStatus ?? rawData.pump_state ?? rawData.pumpState),
      execution_state: rawData.execution_state,
      observed: rawData.observed,
      timestamp: rawData.timestamp || rawData.recorded_at || Date.now(),
      thingsboard_device_id: rawData.thingsboard_device_id,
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
  }, [parseNumber, updateTelemetry]);

  const fetchLatestTelemetry = useCallback(async () => {
    if (!farmId) return;
    pollAbortRef.current?.abort();
    const controller = new AbortController();
    pollAbortRef.current = controller;
    const seq = ++pollSeqRef.current;
    try {
      let rawData = null;
      try {
        const now = new Date();
        const fromDate = new Date(now.getTime() - 24 * 60 * 60 * 1000);
        const res = await api.get('/hardware/history', {
          params: {
            farm_id: farmId,
            limit: 1,
            from: fromDate.toISOString(),
            to: now.toISOString(),
          },
          signal: controller.signal,
        });
        const resData = res?.data?.data || res?.data;
        if (resData?.latest) {
          rawData = resData.latest;
        } else if (Array.isArray(resData) && resData.length > 0) {
          rawData = resData[resData.length - 1];
        } else if (Array.isArray(resData?.items) && resData.items.length > 0) {
          rawData = resData.items[resData.items.length - 1];
        }
      } catch (err) {
        if (controller.signal.aborted || err?.code === 'ERR_CANCELED') return;
        try {
          const res = await api.get(`/telemetry/farm/${farmId}/latest`, {
            params: { limit: 1 },
            signal: controller.signal,
          });
          const items = res?.data || [];
          if (Array.isArray(items) && items.length > 0) {
            rawData = items[0];
          }
        } catch {
          // ignore
        }
      }

      if (!isMountedRef.current || controller.signal.aborted || seq !== pollSeqRef.current) return;
      if (rawData) {
        const tsVal = typeof rawData.timestamp === 'number'
          ? (rawData.timestamp < 1e10 ? rawData.timestamp * 1000 : rawData.timestamp)
          : Date.parse(rawData.recorded_at || rawData.timestamp || '') || 0;
        if (tsVal > 0 && tsVal < lastAppliedTsRef.current) return;
        if (tsVal > lastAppliedTsRef.current) lastAppliedTsRef.current = tsVal;
        handleRawTelemetry(rawData);
      }
    } catch {
      // fallback
    }
  }, [farmId, handleRawTelemetry]);

  // Periodic HTTP polling for real-time telemetry updates
  useEffect(() => {
    isMountedRef.current = true;
    lastAppliedTsRef.current = 0;

    // Fetch immediately on mount / farmId change
    fetchLatestTelemetry();

    // Regular polling interval (every 10s)
    const pollInterval = setInterval(fetchLatestTelemetry, 10000);

    return () => {
      isMountedRef.current = false;
      pollAbortRef.current?.abort();
      clearInterval(pollInterval);
    };
  }, [farmId, fetchLatestTelemetry]);

  return {
    liveData,
    isConnected,
    isReconnecting: false,
    lastUpdated,
    isPolling: true,
  };
}

export const useTelemetryWebSocket = useTelemetry;
