import { useEffect, useRef, useState } from 'react';
import { getStoredToken } from '../services/api';

export function useWebSocket(channel, onMessage) {
  const [connected, setConnected] = useState(false);
  const callbackRef = useRef(onMessage);
  callbackRef.current = onMessage;

  useEffect(() => {
    const token = getStoredToken();
    if (!token || !channel) return;

    let active = true;
    let ws = null;
    let pingTimer = null;
    let reconnectTimer = null;

    const connect = () => {
      if (!active) return;
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const customBase = import.meta.env.VITE_WS_BASE;
      const wsBase = customBase || `${protocol}//${window.location.host}`;
      const url = `${wsBase}/ws/${channel}?token=${encodeURIComponent(token)}`;

      try {
        ws = new WebSocket(url);
      } catch {
        reconnectTimer = setTimeout(connect, 3000);
        return;
      }

      ws.onopen = () => {
        if (!active) return;
        setConnected(true);
        pingTimer = setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping');
          }
        }, 20000);
      };

      ws.onmessage = (evt) => {
        try {
          const parsed = JSON.parse(evt.data);
          if (parsed.event !== 'pong' && callbackRef.current) {
            callbackRef.current(parsed);
          }
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        if (!active) return;
        setConnected(false);
        clearInterval(pingTimer);
        reconnectTimer = setTimeout(connect, 3000);
      };

      ws.onerror = () => {
        if (ws) ws.close();
      };
    };

    connect();

    return () => {
      active = false;
      clearInterval(pingTimer);
      clearTimeout(reconnectTimer);
      if (ws) {
        ws.close();
      }
    };
  }, [channel]);

  return { connected };
}
