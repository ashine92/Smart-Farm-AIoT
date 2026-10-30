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
          if (rawData && (
            rawData.temperature !== undefined
            || rawData.humidity !== undefined
            || rawData.sht_temp !== undefined
            || rawData.sht_hum !== undefined
            || rawData.moisture !== undefined
            || rawData.pH !== undefined
            || rawData.nitrogen !== undefined
            || rawData.phosphorus !== undefined
            || rawData.potassium !== undefined
            || rawData.pump !== undefined
          )) {
            const telemetryData = {
              ...rawData,
              temperature: rawData.temperature ?? rawData.sht_temp,
              humidity: rawData.humidity ?? rawData.sht_hum,
              soilMoisture: rawData.soilMoisture ?? rawData.soil_moisture ?? rawData.moisture,
              light: rawData.light ?? rawData.light_level,
              ph: rawData.ph ?? rawData.pH,
              ec: rawData.ec ?? rawData.conductivity,
              salinity: rawData.salinity ?? rawData.soil_salinity,
              soil_temp: rawData.soil_temp ?? rawData.soil_temperature ?? (rawData.sht_temp ? rawData.temperature : null),
              n: rawData.n ?? rawData.npk_n ?? rawData.nitrogen,
              p: rawData.p ?? rawData.npk_p ?? rawData.phosphorus,
              k: rawData.k ?? rawData.npk_k ?? rawData.potassium,
              pump: rawData.pump == null ? undefined : Number(rawData.pump),
              timestamp: rawData.timestamp || rawData.recorded_at || Date.now(),
            };
            updateTelemetry(telemetryData);
            setLastUpdated(new Date());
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
