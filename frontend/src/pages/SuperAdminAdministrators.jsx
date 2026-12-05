import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';

export default function SuperAdminAdministrators() {
  const [rows, setRows] = useState([]);
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [savingId, setSavingId] = useState(null);

  const loadAdmins = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/super-admin/clinic-administrators', {
        params: { q: query || undefined },
      });
      setRows(data);
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load clinic administrators.');
    } finally {
      setLoading(false);
    }
  }, [query]);

  useEffect(() => { loadAdmins(); }, [loadAdmins]);

  const toggleStatus = async (account) => {
    const isActive = !account.is_active;
    setError('');
    setNotice('');
    setSavingId(account.id);
    try {
      await api.patch(`/super-admin/clinic-administrators/${account.id}/status`, { is_active: isActive });
      setNotice(`${account.full_name}'s account is ${isActive ? 'active' : 'inactive'}.`);
      await loadAdmins();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update this administrator account.');
    } finally {
      setSavingId(null);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Access management</span><h1>Clinic administrators</h1></div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      <form className="super-admin-filters panel" onSubmit={(event) => { event.preventDefault(); loadAdmins(); }}>
        <label>Search<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Administrator or clinic" /></label>
        <button className="secondary-btn" type="submit">Search</button>
      </form>
      <section className="panel super-admin-table-panel">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Administrator</th><th>Contact</th><th>Clinic</th><th>Clinic status</th><th>Account status</th><th>Action</th></tr></thead>
            <tbody>
              {rows.map((account) => (
                <tr key={account.id}>
                  <td><strong>{account.full_name}</strong></td>
                  <td>{account.email}<small className="table-subtext">{account.phone || 'No phone'}</small></td>
                  <td>{account.clinic_name}</td>
                  <td><span className={`status ${account.clinic_status.toLowerCase()}`}>{account.clinic_status}</span></td>
                  <td>
                    <span className={`status ${account.activation_pending ? 'pending' : account.is_active ? 'confirmed' : 'cancelled'}`}>
                      {account.activation_pending ? 'Activation pending' : account.is_active ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                  <td>
                    <button
                      className="secondary-btn compact"
                      type="button"
                      disabled={savingId === account.id || account.activation_pending}
                      onClick={() => toggleStatus(account)}
                    >
                      {account.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                  </td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="6" className="empty">No clinic administrator accounts found.</td></tr>}
              {loading && <tr><td colSpan="6" className="empty">Loading administrators...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
