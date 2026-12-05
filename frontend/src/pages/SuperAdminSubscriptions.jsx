import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';

const plans = ['Free', 'Basic', 'Professional', 'Enterprise'];
const statuses = ['Active', 'Inactive', 'Expired', 'Suspended'];

export default function SuperAdminSubscriptions() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadSubscriptions = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/super-admin/subscriptions');
      setRows(data);
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load subscriptions.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { loadSubscriptions(); }, [loadSubscriptions]);

  const save = async (event, row) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = {
      plan: form.get('plan'),
      status: form.get('status'),
      start_date: form.get('start_date'),
      expiry_date: form.get('expiry_date') || null,
    };
    setSavingId(row.clinic_id);
    setError('');
    setNotice('');
    try {
      await api.put(`/super-admin/subscriptions/${row.clinic_id}`, payload);
      setNotice(`Subscription updated for ${row.clinic_name}.`);
      await loadSubscriptions();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update this subscription.');
    } finally {
      setSavingId(null);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Plan structure</span><h1>Subscriptions</h1></div>
      </div>
      <p className="super-admin-privacy-note">Subscription records are informational only. Payment processing is not enabled.</p>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      <section className="panel super-admin-table-panel">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Clinic / hospital</th><th>Plan</th><th>Status</th><th>Start date</th><th>Expiry date</th><th>Save</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.clinic_id}>
                  <td>{row.clinic_name}</td>
                  <td colSpan="5">
                    <form className="subscription-row-form" onSubmit={(event) => save(event, row)}>
                      <select name="plan" defaultValue={row.plan}>
                        {plans.map((plan) => <option key={plan}>{plan}</option>)}
                      </select>
                      <select name="status" defaultValue={row.status}>
                        {statuses.map((status) => <option key={status}>{status}</option>)}
                      </select>
                      <input name="start_date" type="date" required defaultValue={String(row.start_date).slice(0, 10)} />
                      <input name="expiry_date" type="date" defaultValue={row.expiry_date ? String(row.expiry_date).slice(0, 10) : ''} />
                      <button className="primary-btn compact" type="submit" disabled={savingId === row.clinic_id}>
                        {savingId === row.clinic_id ? 'Saving...' : 'Save'}
                      </button>
                    </form>
                  </td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="6" className="empty">No subscriptions available.</td></tr>}
              {loading && <tr><td colSpan="6" className="empty">Loading subscriptions...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
