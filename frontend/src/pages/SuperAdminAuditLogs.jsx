import { useEffect, useState } from 'react';
import { api } from '../services/api';

export default function SuperAdminAuditLogs() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/super-admin/audit-logs', { params: { limit: 200 } })
      .then(({ data }) => setRows(data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load audit logs.'))
      .finally(() => setLoading(false));
  }, []);

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Administrative history</span><h1>Audit logs</h1></div>
      </div>
      {error && <div className="alert error">{error}</div>}
      <section className="panel super-admin-table-panel">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Time</th><th>Administrator</th><th>Action</th><th>Entity</th><th>Details</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td>{row.created_at ? new Date(row.created_at).toLocaleString() : '—'}</td>
                  <td>{row.user_id || '—'}</td>
                  <td>{row.action}</td>
                  <td>{row.entity_type ? `${row.entity_type} ${row.entity_id || ''}` : '—'}</td>
                  <td>{row.details || '—'}</td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="5" className="empty">No administrative audit events found.</td></tr>}
              {loading && <tr><td colSpan="5" className="empty">Loading audit history...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
