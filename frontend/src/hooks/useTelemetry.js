import { useState, useEffect, useRef, useCallback } from 'react';
import api from '../lib/api';

import useStore from '../store/useStore';

/**
 * Custom hook for WebSocket connection.
 * Currently mocked to use the SimulatorService via Zustand store.
 */
export function useTelemetryWebSocket(farmId) {
  const liveData = useStore(state => state.telemetry);
  return { liveData, isConnected: true, isPolling: false };
}

/* 
// ORIGINAL WEBSOCKET IMPLEMENTATION (Keep for future use)
import { useState, useEffect, useRef, useCallback } from 'react';
import api from '../lib/api';

export function useTelemetryWebSocket_Original(farmId) {
  // ... (original code)
}
*/
