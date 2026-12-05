import { useEffect, useState } from 'react';
import { api } from '../services/api';

const config = {
  doctors: { title: 'Doctors overview', column: 'doctors', label: 'Doctors per clinic' },
  patients: { title: 'Patients overview', column: 'patients', label: 'Patients per clinic' },
  appointments: { title: 'Appointments overview', column: 'appointments', label: 'Appointments per clinic' },
};

export default function SuperAdminOverview({ view }) {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const active = config[view];

  useEffect(() => {
    api.get('/super-admin/overview')
      .then(({ data }) => setRows(data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load clinic overview.'))
      .finally(() => setLoading(false));
  }, []);

  if (error) return <div className="alert error">{error}</div>;
  if (loading) return <div className="loading">Loading platform-wide counts...</div>;

  const total = rows.reduce((sum, row) => sum + row[active.column], 0);
  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Aggregate monitoring</span><h1>{active.title}</h1></div>
      </div>
      <div className="stat-grid super-admin-single-stat">
        <div className="stat-card"><div className="stat-icon">#</div><div><span>Total across all clinics</span><strong>{total.toLocaleString()}</strong></div></div>
      </div>
      <p className="super-admin-privacy-note">This view contains clinic-level totals only. Individual patient medical records are not shown.</p>
      <section className="panel super-admin-table-panel">
        <div className="panel-heading"><h2>{active.label}</h2></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Clinic / hospital</th><th>Status</th><th>Registered</th><th>{active.title.replace(' overview', '')}</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.clinic_name} <small className="table-subtext">{row.clinic_type}</small></td>
                  <td><span className={`status ${row.status.toLowerCase()}`}>{row.status}</span></td>
                  <td>{row.registration_date ? new Date(row.registration_date).toLocaleDateString() : '—'}</td>
                  <td><strong>{row[active.column].toLocaleString()}</strong></td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan="4" className="empty">No clinic records found.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
