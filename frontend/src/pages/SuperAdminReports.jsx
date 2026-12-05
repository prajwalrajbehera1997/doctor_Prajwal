import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { SuperAdminCharts } from './SuperAdminDashboard';

export default function SuperAdminReports() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/super-admin/dashboard')
      .then(({ data: result }) => setData(result))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load platform analytics.'));
  }, []);

  if (error) return <div className="alert error">{error}</div>;
  if (!data) return <div className="loading">Loading reports...</div>;
  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Platform reporting</span><h1>Reports & analytics</h1></div>
      </div>
      <p className="super-admin-privacy-note">Charts are generated from saved clinic and appointment records.</p>
      <SuperAdminCharts data={data} />
    </>
  );
}
