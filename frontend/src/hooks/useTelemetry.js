import { useState, useEffect, useRef, useCallback } from 'react';
import useStore from '../store/useStore';
import api from '../lib/api';

/**
 * Production-ready hybrid Telemetry hook:
 * - Real-time WebSocket connection for instant sub-second push updates (rapid pump actuation, hardware events).
 * - Automatic background HTTP polling (15s interval) as a robust fallback.
 * - Parses and normalizes all sensor telemetry: climate (temp, hum, SHT30), soil (moisture, temp, pH, EC, salinity),
 *   nutrients (NPK), and pump state (with requested/acknowledged/observed distinction).
 */
export function useTelemetryWebSocket(farmId) {
  const liveData = useStore(state => state.telemetry);
  const updateTelemetry = useStore(state => state.updateTelemetry);

  const [isConnected, setIsConnected] = useState(false);
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  const wsRef = useRef(null);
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
    try {
      let rawData = null;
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
        try {
          const res = await api.get(`/telemetry/farm/${farmId}/latest`, {
            params: { limit: 1 },
          });
          const items = res?.data || [];
          if (Array.isArray(items) && items.length > 0) {
            rawData = items[0];
          }
        } catch {
          // ignore
        }
      }

      if (rawData) {
        handleRawTelemetry(rawData);
      }
    } catch {
      // fallback
    }
  }, [farmId, handleRawTelemetry]);

  // WebSocket connection for real-time events
  useEffect(() => {
    isMountedRef.current = true;
    const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
    const wsBase = apiUrl.replace(/^http/, 'ws');
    const wsUrl = `${wsBase}/ws/telemetry${farmId ? `?farm_id=${farmId}` : ''}`;

    let reconnectTimer = null;

    const connectWS = () => {
      try {
        if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
          return;
        }
        const ws = new WebSocket(wsUrl);
        wsRef.current = ws;

        ws.onopen = () => {
          if (isMountedRef.current) {
            setIsConnected(true);
            setIsReconnecting(false);
          }
        };

        ws.onmessage = (event) => {
          try {
            const payload = JSON.parse(event.data);
            const data = payload?.data || payload;
            handleRawTelemetry(data);
          } catch {
            // ignore non-json
          }
        };

        ws.onerror = () => {
          // Will trigger onclose
        };

        ws.onclose = () => {
          if (isMountedRef.current) {
            wsRef.current = null;
            setIsReconnecting(true);
            reconnectTimer = setTimeout(connectWS, 5000);
          }
        };
      } catch {
        if (isMountedRef.current) {
          setIsReconnecting(true);
        }
      }
    };

    connectWS();
    fetchLatestTelemetry();

    // Baseline polling every 15s
    const pollInterval = setInterval(fetchLatestTelemetry, 15000);

    return () => {
      isMountedRef.current = false;
      clearInterval(pollInterval);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [farmId, fetchLatestTelemetry, handleRawTelemetry]);

  return {
    liveData,
    isConnected,
    isReconnecting,
    lastUpdated,
    isPolling: true,
  };
}

export const useTelemetry = useTelemetryWebSocket;
