import React, { useState, useRef, useEffect } from 'react';
import { Copy, Check } from 'lucide-react';
import { shortenDeviceIdentifier } from './sensorUiMeta';

export default function DeviceIdCopyChip({ deviceId }) {
  const [copyState, setCopyState] = useState('idle'); // 'idle' | 'success' | 'error'
  const timerRef = useRef(null);
  const cleanId = String(deviceId || '').trim();

  useEffect(() => {
    return () => {
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, []);

  if (!cleanId || cleanId === 'N/A' || cleanId === 'unknown_device') {
    return null;
  }

  const scheduleReset = () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
    timerRef.current = window.setTimeout(() => setCopyState('idle'), 1800);
  };

  const handleCopy = async () => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(cleanId);
      } else {
        const textarea = document.createElement('textarea');
        textarea.value = cleanId;
        textarea.setAttribute('readonly', '');
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
      setCopyState('success');
      scheduleReset();
    } catch {
      setCopyState('error');
      scheduleReset();
    }
  };

  return (
    <span className="ag-id-chip-wrap">
      <button
        type="button"
        onClick={handleCopy}
        className={`ag-id-chip ${
          copyState === 'success'
            ? 'is-success'
            : copyState === 'error'
              ? 'is-error'
              : ''
        }`}
        title={`Sao chép mã thiết bị: ${cleanId}`}
        aria-label={`Sao chép mã thiết bị ${cleanId}`}
      >
        {copyState === 'success' ? (
          <>
            <Check size={12} aria-hidden="true" />
            <span>Đã sao chép</span>
          </>
        ) : copyState === 'error' ? (
          <span>Không thể chép</span>
        ) : (
          <>
            <span>ID: {shortenDeviceIdentifier(cleanId)}</span>
            <Copy size={11} aria-hidden="true" />
          </>
        )}
      </button>
      <span className="sr-only" aria-live="polite">
        {copyState === 'success'
          ? `Đã sao chép mã thiết bị ${cleanId}`
          : copyState === 'error'
            ? 'Không thể sao chép mã thiết bị'
            : ''}
      </span>
    </span>
  );
}
