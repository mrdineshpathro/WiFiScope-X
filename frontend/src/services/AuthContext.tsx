import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { PropsWithChildren } from 'react';
import type { User } from '../types';
import { api } from './api';

type AuthState = {
  user: User | null;
  loading: boolean;
  setupRequired: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<void>;
  setup: (username: string, displayName: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  clearError: () => void;
};

type AuthStatus = { setup_required: boolean; authenticated: boolean; user: User | null };
const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [setupRequired, setSetupRequired] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const status = await api.get<AuthStatus>('/auth/status');
      setUser(status.authenticated ? status.user : null);
      setSetupRequired(status.setup_required);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Unable to reach the WiFiScope X service.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const expired = () => {
      setUser(null);
      setError('Your session ended. Sign in again to continue.');
    };
    window.addEventListener('wifiscope:auth-expired', expired);
    return () => window.removeEventListener('wifiscope:auth-expired', expired);
  }, [refresh]);

  const login = useCallback(async (username: string, password: string) => {
    setError(null);
    const result = await api.post<{ user: User }>('/auth/login', { username, password });
    setUser(result.user);
    setSetupRequired(false);
  }, []);

  const setup = useCallback(async (username: string, displayName: string, password: string) => {
    setError(null);
    const result = await api.post<{ user: User }>('/auth/setup', { username, display_name: displayName, password });
    setUser(result.user);
    setSetupRequired(false);
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout', {});
    } finally {
      setUser(null);
      setError(null);
    }
  }, []);

  const value = useMemo<AuthState>(() => ({
    user, loading, setupRequired, error, login, setup, logout,
    clearError: () => setError(null),
  }), [user, loading, setupRequired, error, login, setup, logout]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const value = useContext(AuthContext);
  if (!value) throw new Error('useAuth must be used inside AuthProvider');
  return value;
}
