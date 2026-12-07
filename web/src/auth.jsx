import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, refresh, setAccessToken, setAuthLostHandler } from './api.js';

const AuthContext = createContext(null);
export const useAuth = () => useContext(AuthContext);
export const STAFF_ROLES = ['ID_REVIEWER', 'CASE_REVIEWER', 'ADMIN', 'AUDITOR'];

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  const clear = useCallback(() => { setAccessToken(null); setUser(null); }, []);

  useEffect(() => {
    setAuthLostHandler(clear);
    (async () => {
      if (await refresh()) {
        try { setUser(await api.get('/me')); } catch { clear(); }
      }
      setLoading(false);
    })();
  }, [clear]);

  const adopt = useCallback((res) => { setAccessToken(res.access_token); setUser(res.user); return res.user; }, []);

  const value = useMemo(() => ({
    user, loading,
    isStaff: !!user && user.roles.some((r) => STAFF_ROLES.includes(r)),
    hasRole: (...roles) => !!user && roles.some((r) => user.roles.includes(r)),
    requestOtp: (phone) => api.post('/auth/otp/request', { phone }, { auth: false }),
    verifyOtp: async (phone, code) => adopt(await api.post('/auth/otp/verify', { phone, code }, { auth: false })),
    staffLogin: (email, password) => api.post('/auth/staff/login', { email, password }, { auth: false }),
    staffMfa: async (mfa_token, code) => adopt(await api.post('/auth/staff/mfa', { mfa_token, code }, { auth: false })),
    logout: async () => { try { await api.post('/auth/logout'); } catch { /* نشست از قبل باطل شده */ } clear(); },
  }), [user, loading, adopt, clear]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
