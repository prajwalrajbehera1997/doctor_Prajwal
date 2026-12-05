import { useEffect, useState } from 'react';
import { api } from '../services/api';

export default function SuperAdminSettings() {
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/super-admin/settings')
      .then(({ data }) => setSettings(data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load platform settings.'));
  }, []);

  if (error) return <div className="alert error">{error}</div>;
  if (!settings) return <div className="loading">Loading platform settings...</div>;
  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Platform configuration</span><h1>Settings</h1></div>
      </div>
      <section className="panel super-admin-settings-panel">
        <h2>Service status</h2>
        <dl className="super-admin-details">
          <div><dt>Clinic registration</dt><dd>{settings.clinic_registration_policy}</dd></div>
          <div><dt>Administrator activation email</dt><dd>{settings.activation_email_configured ? 'Configured' : 'Not configured'}</dd></div>
          <div><dt>Payment gateway</dt><dd>{settings.payment_gateway}</dd></div>
        </dl>
        <p className="super-admin-privacy-note">Email and database credentials are managed in the backend deployment environment and are never displayed here.</p>
      </section>
    </>
  );
}
