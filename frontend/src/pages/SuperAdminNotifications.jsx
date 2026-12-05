import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';

export default function SuperAdminNotifications() {
  const [rows, setRows] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const loadNotifications = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/super-admin/notifications');
      setRows(data);
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load notifications.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadNotifications(); }, [loadNotifications]);

  const markRead = async (id) => {
    try {
      await api.patch(`/super-admin/notifications/${id}/read`);
      setRows((current) => current.map((row) => row.id === id ? { ...row, is_read: true } : row));
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update this notification.');
    }
  };

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Platform activity</span><h1>Notifications</h1></div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {loading && <div className="loading">Loading notifications...</div>}
      {!loading && rows.length === 0 && <section className="panel super-admin-empty-state">No platform notifications yet.</section>}
      <div className="super-admin-notification-list">
        {rows.map((row) => (
          <section className={`panel super-admin-notification ${row.is_read ? '' : 'unread'}`} key={row.id}>
            <div>
              <h2>{row.subject || 'Platform notification'}</h2>
              <p>{row.message}</p>
              <small>{row.created_at ? new Date(row.created_at).toLocaleString() : ''}</small>
            </div>
            {!row.is_read && <button className="secondary-btn compact" type="button" onClick={() => markRead(row.id)}>Mark read</button>}
          </section>
        ))}
      </div>
    </>
  );
}
