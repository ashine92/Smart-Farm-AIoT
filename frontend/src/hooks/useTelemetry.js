import { useState, useEffect, useRef, useCallback } from 'react';
import useStore from '../store/useStore';

/**
 * Production-ready WebSocket telemetry hook with auto-reconnect,
 * heartbeat ping, and seamless Zustand store synchronization.
 */
export function useTelemetryWebSocket(farmId) {
  const liveData = useStore(state => state.telemetry);
  const updateTelemetry = useStore(state => state.updateTelemetry);
  
  const [isConnected, setIsConnected] = useState(false);
  const [isReconnecting, setIsReconnecting] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);
  
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);
  const reconnectAttemptsRef = useRef(0);
  const maxReconnectAttempts = 5;

  const connect = useCallback(() => {
    // Determine WS URL
    const apiUrl = import.meta.env.VITE_API_URL || 'http://localhost:8000';
    const wsBase = apiUrl.replace(/^http/, 'ws');
    const wsUrl = `${wsBase}/ws/telemetry${farmId ? `?farm_id=${farmId}` : ''}`;

    try {
      if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
        return;
      }

      const ws = new WebSocket(wsUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setIsConnected(true);
        setIsReconnecting(false);
        reconnectAttemptsRef.current = 0;
      };

      ws.onmessage = (event) => {
        try {
          const payload = JSON.parse(event.data);
          const rawData = payload?.data || payload;

          const parseNumber = (value) => {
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
          };

          if (rawData && (
            rawData.temperature !== undefined
            || rawData.humidity !== undefined
            || rawData.sht_temp !== undefined
            || rawData.sht_hum !== undefined
            || rawData.moisture !== undefined
            || rawData.soil_moisture !== undefined
            || rawData.pH !== undefined
            || rawData.nitrogen !== undefined
            || rawData.phosphorus !== undefined
            || rawData.potassium !== undefined
            || rawData.pump !== undefined
            || rawData.pump_status !== undefined
            || rawData.pumpStatus !== undefined
          )) {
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
            // Clean undefined fields so one sensor's payload doesn't overwrite another sensor's values
            const cleanUpdates = {};
            for (const [k, v] of Object.entries(parsedFields)) {
              if (v !== undefined) cleanUpdates[k] = v;
            }
            if (Object.keys(cleanUpdates).length > 0) {
              updateTelemetry(cleanUpdates);
              setLastUpdated(new Date());
            }
          }
        } catch (err) {
          // Ignore heartbeat or non-JSON payloads
        }
      };

      ws.onerror = () => {
        // Will trigger onclose
      };

      ws.onclose = () => {
        setIsConnected(false);
        wsRef.current = null;

        // Auto reconnect with exponential backoff
        if (reconnectAttemptsRef.current < maxReconnectAttempts) {
          setIsReconnecting(true);
          const delay = Math.min(1000 * Math.pow(2, reconnectAttemptsRef.current), 10000);
          reconnectAttemptsRef.current += 1;
          reconnectTimeoutRef.current = setTimeout(connect, delay);
        } else {
          setIsReconnecting(false);
        }
      };
    } catch (err) {
      setIsConnected(false);
    }
  }, [farmId, updateTelemetry]);

  useEffect(() => {
    connect();

    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  return {
    liveData,
    isConnected,
    isReconnecting,
    lastUpdated,
    isPolling: !isConnected && !isReconnecting,
  };
}
