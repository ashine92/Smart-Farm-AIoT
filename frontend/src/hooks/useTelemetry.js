import { useState, useEffect, useRef, useCallback } from 'react';
import api from '../lib/api';

/**
 * Custom hook for WebSocket connection with automatic reconnect and polling fallback
 */
export function useTelemetryWebSocket(farmId) {
  const [liveData, setLiveData] = useState(null);
  const [isConnected, setIsConnected] = useState(false);
  const [isPolling, setIsPolling] = useState(false);
  
  const wsRef = useRef(null);
  const reconnectAttemptsRef = useRef(0);
  const maxReconnectAttempts = 5;
  const pollingIntervalRef = useRef(null);

  const startPolling = useCallback(() => {
    if (isPolling) return;
    console.log("WebSocket failed. Falling back to HTTP polling...");
    setIsPolling(true);
    setIsConnected(false);

    pollingIntervalRef.current = setInterval(async () => {
      try {
        const response = await api.get(`/telemetry/farm/${farmId}/latest?limit=1`);
        if (response.data && response.data.length > 0) {
          setLiveData(response.data[0]);
        }
      } catch (err) {
        console.error("Polling error", err);
      }
    }, 5000); // Poll every 5 seconds
  }, [farmId, isPolling]);

  const connectWebSocket = useCallback(() => {
    if (!farmId) return;

    // Determine WS URL from current window location, replacing http with ws
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const host = window.location.host; 
    // In dev, the Vite proxy might not pass WS properly if not configured, 
    // but assuming standard setup where /api is proxied.
    const wsUrl = `${protocol}//${host}/api/v1/telemetry/ws/farm/${farmId}`;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      console.log('WebSocket connected');
      setIsConnected(true);
      setIsPolling(false);
      reconnectAttemptsRef.current = 0;
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
        pollingIntervalRef.current = null;
      }
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setLiveData(data);
      } catch (err) {
        console.error("Error parsing WS data", err);
      }
    };

    ws.onclose = () => {
      setIsConnected(false);
      if (reconnectAttemptsRef.current < maxReconnectAttempts) {
        reconnectAttemptsRef.current += 1;
        console.log(`WebSocket reconnect attempt ${reconnectAttemptsRef.current}/${maxReconnectAttempts}`);
        setTimeout(connectWebSocket, Math.min(1000 * Math.pow(2, reconnectAttemptsRef.current), 10000));
      } else {
        startPolling();
      }
    };

    ws.onerror = (err) => {
      console.error('WebSocket error:', err);
      // Let onclose handle the reconnect/polling fallback
    };
  }, [farmId, startPolling]);

  useEffect(() => {
    if (farmId) {
      connectWebSocket();
    }

    return () => {
      if (wsRef.current) {
        // Prevent onclose logic from triggering when unmounting
        wsRef.current.onclose = null; 
        wsRef.current.close();
      }
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current);
      }
    };
  }, [farmId, connectWebSocket]);

  return { liveData, isConnected, isPolling };
}
