import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity, Bell, Building2, CalendarDays, ClipboardCheck, CreditCard, FileBarChart2,
  LayoutDashboard, LogOut, Settings, Shield, Stethoscope, UserRound, Users,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

const links = [
  { to: '/super-admin/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/super-admin/clinics', label: 'Manage Clinics', icon: Building2 },
  { to: '/super-admin/hospitals', label: 'Manage Hospitals', icon: Building2 },
  { to: '/super-admin/clinic-requests', label: 'Clinic Requests', icon: ClipboardCheck },
  { to: '/super-admin/clinic-administrators', label: 'Clinic Administrators', icon: Users },
  { to: '/super-admin/doctors', label: 'Doctors Overview', icon: Stethoscope },
  { to: '/super-admin/patients', label: 'Patients Overview', icon: UserRound },
  { to: '/super-admin/appointments', label: 'Appointments Overview', icon: CalendarDays },
  { to: '/super-admin/subscriptions', label: 'Subscriptions', icon: Shield },
  { to: '/super-admin/payments', label: 'Payments', icon: CreditCard },
  { to: '/super-admin/reports', label: 'Reports & Analytics', icon: FileBarChart2 },
  { to: '/super-admin/notifications', label: 'Notifications', icon: Bell },
  { to: '/super-admin/audit-logs', label: 'Audit Logs', icon: Activity },
  { to: '/super-admin/settings', label: 'Settings', icon: Settings },
  { to: '/super-admin/profile', label: 'My Profile', icon: UserRound },
];

export default function SuperAdminLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const signOut = () => {
    logout();
    navigate('/login');
  };

  return (
    <div className="super-admin-shell">
      <aside className="super-admin-sidebar">
        <div className="brand"><span className="brand-mark">+</span><span>SmartClinic</span></div>
        <small className="super-admin-label">Platform administration</small>
        <nav>
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/super-admin/dashboard'}
              className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
            >
              <Icon size={18} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <button className="nav-link logout" type="button" onClick={signOut}>
          <LogOut size={18} /><span>Logout</span>
        </button>
      </aside>
      <main className="super-admin-main">
        <header className="super-admin-topbar">
          <div>
            <strong>Super Admin</strong>
            <small>{user?.full_name}</small>
          </div>
          <span className="super-admin-badge">Platform access</span>
        </header>
        <div className="super-admin-content"><Outlet /></div>
      </main>
    </div>
  );
}
