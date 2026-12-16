import { api } from '../services/api';

export async function startPatientGoogleCalendarConsent(email) {
  const normalizedEmail = email?.trim().toLowerCase();
  if (!normalizedEmail) return 'unavailable';

  const attemptedKey = `clinic_google_auto_connect_attempted_${normalizedEmail}`;
  if (localStorage.getItem(attemptedKey) === 'true') return 'already_attempted';

  const { data: status } = await api.get('/google/status');
  if (status.linked) return 'connected';
  if (!status.configured) return 'not_configured';

  const { data } = await api.post('/google/connect');
  if (!data.authorization_url) {
    throw new Error('Google did not provide an authorization URL');
  }

  localStorage.setItem(attemptedKey, 'true');
  window.location.assign(data.authorization_url);
  return 'redirecting';
}
