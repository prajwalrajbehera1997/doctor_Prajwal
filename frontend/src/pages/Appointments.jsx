import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { formatDate, formatTime } from '../utils/formatting';
import ExportActions from '../components/ExportActions';

export default function Appointments() {
  const { user, preferences } = useAuth();
  const [rows, setRows] = useState([]);
  const [filters, setFilters] = useState({ status: '', appointment_date: '', doctor_id: '' });
  const [error, setError] = useState('');

  const load = async () => {
    setError('');
    try {
      const params = Object.fromEntries(Object.entries(filters).filter(([, v]) => v));
      const { data } = await api.get('/appointments', { params });
      setRows(data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load appointments');
    }
  };
  useEffect(() => { load(); }, []);

  const cancel = async (id) => {
    await api.patch(`/appointments/${id}/cancel`);
    load();
  };

  const updateStatus = async (id, status) => {
    try {
      await api.put(`/appointments/${id}`, { status });
      await load();
    } catch (err) {
      const message = err.response?.data?.detail || 'Could not update appointment status';
      await load();
      setError(message);
    }
  };

  const exportRows = rows.map((row) => ({
    'Appointment ID': row.id,
    'Booking ID': row.booking_id,
    'Patient ID': row.patient_code,
    'Patient database ID': row.patient_id,
    'Doctor registration': row.doctor_code || '',
    'Doctor database ID': row.doctor_id ?? '',
    'Alternative doctor ID': row.alternative_doctor_id ?? '',
    'Department ID': row.department_id,
    Date: formatDate(row.appointment_date, preferences.locale),
    Time: formatTime(row.appointment_time, preferences.locale),
    Type: row.appointment_type,
    'Consultation mode': row.consultation_mode,
    Status: row.status,
    Complaint: row.complaint || '',
  }));

  return (
    <div>
      <div className="page-heading">
        <div><span className="eyebrow">Care coordination</span><h1>Appointments</h1></div>
        <div className="page-actions">
          <ExportActions title="Appointment history" filename="appointments-history" records={exportRows} />
          <Link className="primary-btn compact" to="/book">+ New appointment</Link>
        </div>
      </div>
      {error && <div className="alert error">{error}</div>}
      <div className="filters">
        <select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
          <option value="">All statuses</option>
          {['Pending','Confirmed','Checked In','In Consultation','Completed','Cancelled','Rejected','No Show'].map((x) => <option key={x}>{x}</option>)}
        </select>
        <input type="date" value={filters.appointment_date} onChange={(e) => setFilters({ ...filters, appointment_date: e.target.value })} />
        <button className="secondary-btn" onClick={load}>Apply filters</button>
      </div>
      <section className="panel">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Booking ID</th><th>Patient ID</th><th>Doctor ID</th><th>Date</th><th>Time</th><th>Status</th><th>Actions</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td><strong>{row.booking_id}</strong></td>
                  <td><strong>{row.patient_code}</strong></td>
                  <td>{row.doctor_code || '—'}</td>
                  <td>{formatDate(row.appointment_date, preferences.locale)}</td>
                  <td>{formatTime(row.appointment_time, preferences.locale)}</td>
                  <td><span className={`status ${row.status.toLowerCase().replaceAll(' ', '-')}`}>{row.status}</span></td>
                  <td className="actions">
                    {['Admin','Receptionist','Doctor'].includes(user?.role) && row.status !== 'Cancelled' && (
                      <select className="status-select" value={row.status} onChange={(e) => updateStatus(row.id, e.target.value)}>
                        {['Pending','Confirmed','Checked In','In Consultation','Completed','Cancelled','Rejected','No Show'].map((x) => <option key={x}>{x}</option>)}
                      </select>
                    )}
                    {row.status !== 'Cancelled' && <button className="danger-link" onClick={() => cancel(row.id)}>Cancel</button>}
                  </td>
                </tr>
              ))}
              {!rows.length && <tr><td colSpan="7" className="empty">No appointments found</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
