import { createContext, useContext, useState } from 'react';
import { currencyForRegion } from '../utils/currencies';

const AuthContext = createContext(null);

const defaultPreferences = () => {
  const locale = navigator.language || 'en-US';
  const region = locale.split('-').find((part) => part.length === 2 && part === part.toUpperCase()) || 'US';
  return {
    region,
    locale,
    currency: currencyForRegion(region) || 'USD',
    timeZone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
  };
};

const readPreferences = (userKey) => {
  const defaults = defaultPreferences();
  if (!userKey) return defaults;
  try {
    const stored = localStorage.getItem(`clinic_preferences_${userKey}`);
    return stored ? { ...defaults, ...JSON.parse(stored) } : defaults;
  } catch {
    return defaults;
  }
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    const stored = localStorage.getItem('clinic_user');
    return stored ? JSON.parse(stored) : null;
  });
  const [preferences, setPreferences] = useState(() => readPreferences(user?.email?.toLowerCase() || user?.id));

  const login = (token, profile) => {
    localStorage.setItem('clinic_token', token);
    localStorage.setItem('clinic_user', JSON.stringify(profile));
    setUser(profile);
    setPreferences(readPreferences(profile.email?.toLowerCase() || profile.id));
  };

  const logout = () => {
    localStorage.removeItem('clinic_token');
    localStorage.removeItem('clinic_user');
    setUser(null);
  };

  const updateUser = (profile) => {
    const updatedUser = { ...user, ...profile };
    localStorage.setItem('clinic_user', JSON.stringify(updatedUser));
    setUser(updatedUser);
  };

  const updatePreferences = (updates) => {
    const updatedPreferences = { ...preferences, ...updates };
    const userKey = user?.email?.toLowerCase() || user?.id || 'guest';
    localStorage.setItem(`clinic_preferences_${userKey}`, JSON.stringify(updatedPreferences));
    setPreferences(updatedPreferences);
  };

  return (
    <AuthContext.Provider value={{ user, login, logout, updateUser, preferences, updatePreferences }}>
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
