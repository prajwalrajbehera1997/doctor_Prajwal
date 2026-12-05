import { createContext, useContext, useState } from 'react';
import { currencyForRegion } from '../utils/currencies';

const AuthContext = createContext(null);

const avatarStorageKey = (profile) => {
  const identity = profile?.email?.trim().toLowerCase() || profile?.id;
  return identity ? `clinic_avatar_${identity}` : null;
};

const readStoredUser = () => {
  const stored = localStorage.getItem('clinic_user');
  if (!stored) return null;

  const profile = JSON.parse(stored);
  const key = avatarStorageKey(profile);
  const avatar = key ? localStorage.getItem(key) : null;
  return avatar ? { ...profile, avatar_data_url: avatar } : profile;
};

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
    return readStoredUser();
  });
  const [preferences, setPreferences] = useState(() => readPreferences(user?.email?.toLowerCase() || user?.id));

  const login = (token, profile) => {
    const key = avatarStorageKey(profile);
    const avatar = key ? localStorage.getItem(key) : null;
    const authenticatedUser = avatar ? { ...profile, avatar_data_url: avatar } : profile;
    localStorage.setItem('clinic_token', token);
    localStorage.setItem('clinic_user', JSON.stringify(profile));
    setUser(authenticatedUser);
    setPreferences(readPreferences(authenticatedUser.email?.toLowerCase() || authenticatedUser.id));
  };

  const logout = () => {
    localStorage.removeItem('clinic_token');
    localStorage.removeItem('clinic_user');
    setUser(null);
  };

  const updateUser = (profile) => {
    const updatedUser = { ...user, ...profile };
    const key = avatarStorageKey(updatedUser);
    if (Object.prototype.hasOwnProperty.call(profile, 'avatar_data_url') && key) {
      if (profile.avatar_data_url) {
        localStorage.setItem(key, profile.avatar_data_url);
      } else {
        localStorage.removeItem(key);
      }
    }
    const storedUser = { ...updatedUser };
    delete storedUser.avatar_data_url;
    localStorage.setItem('clinic_user', JSON.stringify(storedUser));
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
