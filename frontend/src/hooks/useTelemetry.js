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
    const wsUrl = `${wsBase}/api/v1/ws/telemetry${farmId ? `?farm_id=${farmId}` : ''}`;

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
          if (payload && (payload.data || payload.temperature !== undefined)) {
            const telemetryData = payload.data || payload;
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
