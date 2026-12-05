import { useEffect, useState } from 'react';
import {
  Bar, BarChart, CartesianGrid, Cell, Legend, Line, LineChart, Pie, PieChart,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import {
  Building2, CalendarDays, Clock3, Stethoscope, UserRound, Users,
} from 'lucide-react';
import { api } from '../services/api';

const cards = [
  ['Total clinics and hospitals', 'clinics', Building2],
  ['Active clinics', 'active_clinics', Building2],
  ['Inactive clinics', 'inactive_clinics', Building2],
  ['Pending registrations', 'pending_registrations', Clock3],
  ['Doctors across clinics', 'doctors', Stethoscope],
  ['Patients across clinics', 'patients', Users],
  ['Total appointments', 'appointments', CalendarDays],
  ['Clinic administrators', 'clinic_administrators', UserRound],
];

export function SuperAdminCharts({ data }) {
  return (
    <div className="super-admin-chart-grid">
      <section className="panel super-admin-chart">
        <div className="panel-heading"><h2>Clinic registration growth</h2></div>
        <ResponsiveContainer width="100%" height={280}>
          <LineChart data={data.clinic_registration_growth}>
            <CartesianGrid strokeDasharray="3 3" stroke="#edf1f3" />
            <XAxis dataKey="month" tick={{ fontSize: 11 }} />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Line type="monotone" dataKey="registrations" stroke="#087f8c" strokeWidth={3} />
          </LineChart>
        </ResponsiveContainer>
      </section>
      <section className="panel super-admin-chart">
        <div className="panel-heading"><h2>Monthly appointments</h2></div>
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={data.monthly_appointments}>
            <CartesianGrid strokeDasharray="3 3" stroke="#edf1f3" />
            <XAxis dataKey="month" tick={{ fontSize: 11 }} />
            <YAxis allowDecimals={false} />
            <Tooltip />
            <Bar dataKey="appointments" fill="#087f8c" radius={[5, 5, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </section>
      <section className="panel super-admin-chart">
        <div className="panel-heading"><h2>Clinic-wise appointments</h2></div>
        <ResponsiveContainer width="100%" height={280}>
          <BarChart data={data.clinic_appointments} layout="vertical">
            <CartesianGrid strokeDasharray="3 3" stroke="#edf1f3" />
            <XAxis type="number" allowDecimals={false} />
            <YAxis type="category" dataKey="clinic" width={110} tick={{ fontSize: 11 }} />
            <Tooltip />
            <Bar dataKey="appointments" fill="#44a6a6" radius={[0, 5, 5, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </section>
      <section className="panel super-admin-chart">
        <div className="panel-heading"><h2>Active versus inactive clinics</h2></div>
        {data.clinic_status.every((row) => row.clinics === 0)
          ? <p className="super-admin-empty-chart">No clinic records yet.</p>
          : (
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={data.clinic_status}
                  dataKey="clinics"
                  nameKey="status"
                  cx="50%"
                  cy="50%"
                  outerRadius={90}
                  label
                >
                  {data.clinic_status.map((entry) => (
                    <Cell key={entry.status} fill={entry.status === 'Active' ? '#23835d' : '#f0a83b'} />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          )}
      </section>
    </div>
  );
}

export default function SuperAdminDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get('/super-admin/dashboard')
      .then(({ data: result }) => setData(result))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load platform statistics.'));
  }, []);

  if (error) return <div className="alert error">{error}</div>;
  if (!data) return <div className="loading">Loading platform dashboard...</div>;

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Platform overview</span><h1>Super Admin Dashboard</h1></div>
      </div>
      <div className="stat-grid super-admin-stat-grid">
        {cards.map(([label, key, Icon]) => (
          <div className="stat-card" key={key}>
            <div className="stat-icon"><Icon size={20} /></div>
            <div><span>{label}</span><strong>{data.totals[key].toLocaleString()}</strong></div>
          </div>
        ))}
      </div>
      <SuperAdminCharts data={data} />
      <section className="panel super-admin-table-panel">
        <div className="panel-heading"><h2>Clinic activity summary</h2></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Clinic</th><th>Status</th><th>Doctors</th><th>Patients</th><th>Appointments</th></tr></thead>
            <tbody>
              {data.clinic_stats.map((clinic) => (
                <tr key={clinic.id}>
                  <td>{clinic.name}</td>
                  <td><span className={`status ${clinic.status.toLowerCase()}`}>{clinic.status}</span></td>
                  <td>{clinic.doctors}</td><td>{clinic.patients}</td><td>{clinic.appointments}</td>
                </tr>
              ))}
              {!data.clinic_stats.length && <tr><td colSpan="5" className="empty">No clinics registered yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
