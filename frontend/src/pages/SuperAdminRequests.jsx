import { useCallback, useEffect, useState } from 'react';
import { api } from '../services/api';

export default function SuperAdminRequests() {
  const [rows, setRows] = useState([]);
  const [status, setStatus] = useState('Pending');
  const [reasons, setReasons] = useState({});
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadRequests = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/super-admin/clinic-requests', {
        params: { status: status || undefined },
      });
      setRows(data);
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load clinic registration requests.');
    } finally {
      setLoading(false);
    }
  }, [status]);

  useEffect(() => { loadRequests(); }, [loadRequests]);

  const approve = async (request) => {
    setSavingId(request.id);
    setError('');
    setNotice('');
    try {
      const { data } = await api.post(`/super-admin/clinic-requests/${request.id}/approve`);
      setNotice(data.login_ready
        ? `${request.clinic_name} approved. The administrator can sign in with the password from registration.`
        : data.activation_email_sent
          ? `${request.clinic_name} approved; administrator activation email sent.`
          : data.development_activation_token
            ? `${request.clinic_name} approved. Development activation token: ${data.development_activation_token}`
            : `${request.clinic_name} approved, but administrator activation email could not be delivered.`);
      await loadRequests();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not approve this request.');
    } finally {
      setSavingId(null);
    }
  };

  const reject = async (request) => {
    const reason = reasons[request.id]?.trim();
    if (!reason) {
      setError('Enter a reason before rejecting a request.');
      return;
    }
    setSavingId(request.id);
    setError('');
    setNotice('');
    try {
      const { data } = await api.post(`/super-admin/clinic-requests/${request.id}/reject`, { reason });
      setNotice(data.applicant_notified
        ? `${request.clinic_name} rejected; applicant notified by email.`
        : `${request.clinic_name} rejected. Email notification could not be delivered.`);
      await loadRequests();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not reject this request.');
    } finally {
      setSavingId(null);
    }
  };

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Onboarding</span><h1>Clinic registration requests</h1></div>
        <label className="super-admin-inline-filter">Status
          <select value={status} onChange={(event) => setStatus(event.target.value)}>
            <option value="Pending">Pending</option><option value="Approved">Approved</option>
            <option value="Rejected">Rejected</option><option value="">All requests</option>
          </select>
        </label>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      <section className="panel super-admin-table-panel">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Organization</th><th>Location</th><th>Administrator</th><th>Contact</th><th>Submitted</th><th>Status / action</th></tr>
            </thead>
            <tbody>
              {rows.map((request) => (
                <tr key={request.id}>
                  <td><strong>{request.clinic_name}</strong><small className="table-subtext">{request.clinic_type} · {request.registration_number}</small></td>
                  <td>{[request.city, request.state, request.country].filter(Boolean).join(', ')}</td>
                  <td>{request.administrator_name}<small className="table-subtext">{request.administrator_email}</small></td>
                  <td>{request.email}<small className="table-subtext">{request.phone}</small></td>
                  <td>{request.created_at ? new Date(request.created_at).toLocaleDateString() : '—'}</td>
                  <td>
                    <span className={`status ${request.status.toLowerCase()}`}>{request.status}</span>
                    {request.status === 'Pending' && (
                      <div className="super-admin-request-actions">
                        <button className="primary-btn compact" type="button" disabled={savingId === request.id} onClick={() => approve(request)}>
                          Approve
                        </button>
                        <textarea
                          aria-label={`Rejection reason for ${request.clinic_name}`}
                          placeholder="Reason required to reject"
                          value={reasons[request.id] || ''}
                          onChange={(event) => setReasons((current) => ({ ...current, [request.id]: event.target.value }))}
                        />
                        <button className="secondary-btn compact danger-btn" type="button" disabled={savingId === request.id} onClick={() => reject(request)}>
                          Reject
                        </button>
                      </div>
                    )}
                    {request.rejection_reason && <small className="table-subtext">{request.rejection_reason}</small>}
                  </td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="6" className="empty">No requests found.</td></tr>}
              {loading && <tr><td colSpan="6" className="empty">Loading requests...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
