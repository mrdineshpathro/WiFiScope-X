import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { PropsWithChildren } from 'react';
import type { Snapshot } from '../types';
import { api } from './api';
import { useAuth } from './AuthContext';

type LiveState = {
  snapshot: Snapshot | null;
  connection: 'connecting' | 'live' | 'reconnecting' | 'unavailable';
  refresh: () => Promise<void>;
};
const LiveContext = createContext<LiveState | null>(null);

function rememberDisplayTimezone(timezone?: string | null) {
  if (!timezone || typeof window === 'undefined') return;
  try { window.localStorage.setItem('wifiscope.display-timezone', timezone); }
  catch { /* Private browsing or storage policy may disable local storage. */ }
}

export function LiveProvider({ children }: PropsWithChildren) {
  const { user } = useAuth();
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [connection, setConnection] = useState<LiveState['connection']>('connecting');

  const refresh = useCallback(async () => {
    try {
      const data = await api.get<Snapshot>('/overview');
      rememberDisplayTimezone(data.display_timezone);
      setSnapshot(data);
    } catch {
      // Keep the last known actual snapshot visible; connection status reports the failure.
    }
  }, []);

  useEffect(() => {
    if (!user) {
      setSnapshot(null);
      setConnection('unavailable');
      return;
    }
    let alive = true;
    let socket: WebSocket | null = null;
    let retryTimer = 0;
    let fallbackTimer = 0;
    let retryDelay = 1000;
    setConnection('connecting');
    void refresh();

    const connect = () => {
      if (!alive) return;
      const scheme = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      socket = new WebSocket(`${scheme}//${window.location.host}/api/v3/ws`);
      socket.onopen = () => {
        if (!alive) return;
        retryDelay = 1000;
        setConnection('live');
      };
      socket.onmessage = (event) => {
        if (!alive) return;
        try {
          const message = JSON.parse(event.data) as { type?: string; data?: Snapshot };
          if (message.type === 'snapshot' && message.data) {
            rememberDisplayTimezone(message.data.display_timezone);
            setSnapshot(message.data);
          }
        } catch {
          // Ignore malformed frames; a later full snapshot will recover state.
        }
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (!alive) return;
        setConnection('reconnecting');
        retryTimer = window.setTimeout(connect, retryDelay);
        retryDelay = Math.min(15000, Math.round(retryDelay * 1.7));
      };
    };
    connect();
    fallbackTimer = window.setInterval(() => {
      if (!socket || socket.readyState !== WebSocket.OPEN) void refresh();
    }, 12000);
    return () => {
      alive = false;
      window.clearTimeout(retryTimer);
      window.clearInterval(fallbackTimer);
      socket?.close();
    };
  }, [user, refresh]);

  useEffect(() => {
    if (user) return;
    try { window.localStorage.removeItem('wifiscope.display-timezone'); }
    catch { /* Local storage may be disabled by browser policy. */ }
  }, [user]);

  const value = useMemo(() => ({ snapshot, connection, refresh }), [snapshot, connection, refresh]);
  return <LiveContext.Provider value={value}>{children}</LiveContext.Provider>;
}

export function useLive() {
  const value = useContext(LiveContext);
  if (!value) throw new Error('useLive must be used inside LiveProvider');
  return value;
}
