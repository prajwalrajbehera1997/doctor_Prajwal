import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { api } from '../services/api';
import { formatDate, formatTime } from '../utils/formatting';
import DoctorFeeEditor from '../components/DoctorFeeEditor';
import { ArrowRight, CalendarDays, CalendarPlus, CheckCircle2, Clock3, Stethoscope, Users, XCircle } from 'lucide-react';

export default function Dashboard() {
  const { user, preferences, updatePreferences } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const role = user?.role?.toLowerCase() || 'patient';
  const loadDashboard = () => api.get(`/dashboard/${role}`).then(({ data }) => setData(data));

  useEffect(() => {
    loadDashboard().catch((err) => setError(err.response?.data?.detail || 'Could not load dashboard'));
  }, [role]);

  useEffect(() => {
    if (
      user?.role === 'Doctor'
      && data?.consultation_fee_currency
      && preferences.currency !== data.consultation_fee_currency
    ) {
      updatePreferences({ currency: data.consultation_fee_currency });
    }
  }, [user?.role, data?.consultation_fee_currency, preferences.currency, updatePreferences]);

  if (error) return <div className="alert error">{error}</div>;
  if (!data) return <div className="loading">Loading dashboard...</div>;

  const cards = user?.role === 'Admin' ? [
    ['Total patients', data.total_patients, Users],
    ['Total doctors', data.total_doctors, Stethoscope],
    ["Today's appointments", data.today_appointments, CalendarDays],
    ['Pending', data.pending_appointments, Clock3],
    ['Confirmed', data.confirmed_appointments, CheckCircle2],
    ['Cancelled', data.cancelled_appointments, XCircle],
  ] : user?.role === 'Doctor' ? [
    ["Today's appointments", data.today?.length || 0, CalendarDays],
    ['Upcoming', data.upcoming?.length || 0, Clock3],
    ['Completed', data.completed || 0, CheckCircle2],
  ] : user?.role === 'Receptionist' ? [
    ["Today's appointments", data.today_appointments?.length || 0, CalendarDays],
  ] : [
    ['Upcoming appointments', data.upcoming?.length || 0, CalendarDays],
    ['Appointment history', data.history?.length || 0, CheckCircle2],
  ];

  const appointments = user?.role === 'Admin'
    ? data.recent_appointments || []
    : user?.role === 'Doctor'
      ? [...(data.today || []), ...(data.upcoming || [])]
      : user?.role === 'Receptionist'
        ? data.today_appointments || []
        : [...(data.upcoming || []), ...(data.history || [])]
            .filter((row, index, rows) => rows.findIndex((item) => item.id === row.id) === index);
  const dashboardDescription = user?.role === 'Admin'
    ? 'A quick overview of today’s clinic activity and care team.'
    : user?.role === 'Doctor'
      ? 'Review your patient schedule and keep your clinic hours up to date.'
      : user?.role === 'Receptionist'
        ? 'Coordinate today’s appointments and help patients move through their visits.'
      : 'Review your upcoming visits and manage your care in one place.';
  const primaryAction = user?.role === 'Admin'
    ? { to: '/appointments', label: 'Manage appointments' }
    : user?.role === 'Doctor'
      ? { to: '/availability', label: 'Update availability' }
      : { to: '/book', label: 'Book an appointment' };
  const appointmentColumnCount = 4
    + 1
    + (user?.role !== 'Patient' ? 1 : 0)
    + (user?.role !== 'Patient' ? 1 : 0)
    + (user?.role !== 'Doctor' ? 1 : 0)
    + (['Admin', 'Doctor', 'Receptionist'].includes(user?.role) ? 1 : 0);

  const updateStatus = async (id, status) => {
    setActionError('');
    try {
      await api.put(`/appointments/${id}`, { status });
      await loadDashboard();
    } catch (err) {
      setActionError(err.response?.data?.detail || 'Could not update appointment');
    }
  };

  return (
    <div className="dashboard-page">
      <section className="dashboard-hero">
        <div className="dashboard-hero-copy">
          <span className="eyebrow">{user?.role} overview</span>
          <h1>Welcome back, {user?.full_name || 'there'}</h1>
          <p>{dashboardDescription}</p>
        </div>
        <div className="dashboard-hero-actions">
          <Link className="dashboard-primary-action" to={primaryAction.to}>
            <CalendarPlus size={18} /> {primaryAction.label} <ArrowRight size={16} />
          </Link>
          {user?.role === 'Admin' && (
            <Link className="dashboard-secondary-action" to="/doctors">View care team</Link>
          )}
        </div>
      </section>
      <div className="stat-grid">
        {cards.map(([label, value, Icon]) => (
          <div className="stat-card" key={label}>
            <div className="stat-icon"><Icon size={22} /></div>
            <div><span>{label}</span><strong>{value}</strong></div>
          </div>
        ))}
      </div>
      {user?.role === 'Doctor' && (
        <DoctorFeeEditor
          consultationFee={data.consultation_fee}
          consultationFeeCurrency={data.consultation_fee_currency}
          onUpdated={(consultationFee, consultationFeeCurrency) => {
            setData((current) => ({
              ...current,
              consultation_fee: consultationFee,
              consultation_fee_currency: consultationFeeCurrency,
            }));
            updatePreferences({ currency: consultationFeeCurrency });
          }}
        />
      )}
      {actionError && <div className="alert error">{actionError}</div>}
      <section className="panel dashboard-appointments">
        <div className="panel-heading dashboard-section-heading">
          <div>
            <h2>{user?.role === 'Admin' ? 'Recent appointments' : user?.role === 'Doctor' ? 'Your schedule' : user?.role === 'Receptionist' ? "Today's appointments" : 'Your appointments'}</h2>
            <p>{user?.role === 'Admin' ? 'The latest activity across your clinic.' : user?.role === 'Doctor' ? 'Today and upcoming patient visits.' : user?.role === 'Receptionist' ? 'Patients scheduled to visit today.' : 'Your upcoming visits and recent history.'}</p>
          </div>
          <Link to="/appointments">View all <ArrowRight size={15} /></Link>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Booking ID</th>
                {user?.role !== 'Patient' && <><th>Patient ID</th><th>Patient</th></>}
                {user?.role !== 'Doctor' && <th>Doctor</th>}
                <th>Doctor ID</th>
                <th>Date</th><th>Time</th><th>Status</th>
                {['Admin', 'Doctor', 'Receptionist'].includes(user?.role) && <th>Update status</th>}
              </tr>
            </thead>
            <tbody>
              {appointments.slice(0, 20).map((row) => (
                <tr key={row.id}>
                  <td><strong>{row.booking_id}</strong></td>
                  {user?.role !== 'Patient' && <><td><strong>{row.patient_code || '—'}</strong></td><td>{row.patient_name || '—'}</td></>}
                  {user?.role !== 'Doctor' && <td>{row.doctor_name || '—'}</td>}
                  <td>{row.doctor_code || '—'}</td>
                  <td>{formatDate(row.appointment_date, preferences.locale)}</td>
                  <td>{formatTime(row.appointment_time, preferences.locale)}</td>
                  <td><span className={`status ${row.status?.toLowerCase().replaceAll(' ', '-')}`}>{row.status}</span></td>
                  {['Admin', 'Doctor', 'Receptionist'].includes(user?.role) && (
                    <td>
                      <select
                        className="status-select"
                        value={row.status}
                        onChange={(event) => updateStatus(row.id, event.target.value)}
                      >
                        {!(user.role === 'Doctor'
                          ? ['Confirmed', 'Checked In', 'In Consultation', 'Completed', 'No Show']
                          : ['Pending', 'Confirmed', 'Checked In', 'In Consultation', 'Completed', 'Cancelled', 'Rejected', 'No Show']
                        ).includes(row.status) && <option>{row.status}</option>}
                        {(user.role === 'Doctor'
                          ? ['Confirmed', 'Checked In', 'In Consultation', 'Completed', 'No Show']
                          : ['Pending', 'Confirmed', 'Checked In', 'In Consultation', 'Completed', 'Cancelled', 'Rejected', 'No Show']
                        ).map((status) => <option key={status}>{status}</option>)}
                      </select>
                      {user.role === 'Doctor' && row.status === 'Pending' && (
                        <button className="secondary-btn confirm-btn" onClick={() => updateStatus(row.id, 'Confirmed')}>
                          Confirm
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
              {!appointments.length && <tr><td colSpan={appointmentColumnCount} className="empty">No appointments to display</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
