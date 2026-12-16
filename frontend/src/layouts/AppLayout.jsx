import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import { useEffect, useRef, useState } from 'react';
import { CalendarDays, LayoutDashboard, LogOut, Stethoscope, Users, Building2, UserRound, ChevronDown, Clock3, CreditCard } from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const accountMenuRef = useRef(null);
  const signOut = () => {
    logout();
    navigate('/login');
  };

  useEffect(() => {
    if (!profileMenuOpen) return undefined;
    const closeOnOutsideClick = (event) => {
      if (!accountMenuRef.current?.contains(event.target)) setProfileMenuOpen(false);
    };
    const closeOnEscape = (event) => {
      if (event.key === 'Escape') setProfileMenuOpen(false);
    };
    document.addEventListener('mousedown', closeOnOutsideClick);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('mousedown', closeOnOutsideClick);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [profileMenuOpen]);
  const links = [
    { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { to: '/appointments', label: 'Appointments', icon: CalendarDays },
  ];
  if (user?.role === 'Doctor') {
    links.push({ to: '/availability', label: 'Weekly availability', icon: Clock3 });
  }
  links.push({ to: '/profile', label: 'My profile', icon: UserRound });
  if (['Admin', 'Receptionist'].includes(user?.role)) {
    links.push({ to: '/doctors', label: 'Doctors', icon: Stethoscope });
  }
  if (['Admin', 'Receptionist', 'Doctor'].includes(user?.role)) {
    links.push({ to: '/patients', label: 'Patients', icon: Users });
  }
  if (user?.role === 'Admin') {
    links.push({ to: '/departments', label: 'Departments', icon: Building2 });
    links.push({ to: '/subscription', label: 'Subscription', icon: CreditCard });
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><span className="brand-mark">+</span><span>Smart Clinic</span></div>
        <nav>
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} aria-label={label} title={label} className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
              <Icon size={19} /><span>{label}</span>
            </NavLink>
          ))}
        </nav>
        <button className="nav-link logout" onClick={signOut}><LogOut size={19} /><span>Sign out</span></button>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div><strong>Good day</strong><small>{user?.full_name}</small></div>
          <div className="account-menu" ref={accountMenuRef}>
            <button
              className="account-menu-trigger"
              type="button"
              aria-label={`Open ${user?.full_name || 'profile'} menu`}
              aria-haspopup="menu"
              aria-expanded={profileMenuOpen}
              onClick={() => setProfileMenuOpen((open) => !open)}
            >
              <span className="avatar">
                {user?.avatar_data_url
                  ? <img src={user.avatar_data_url} alt="" />
                  : user?.full_name?.[0] || 'U'}
              </span>
              <ChevronDown size={16} />
            </button>
            {profileMenuOpen && (
              <div className="profile-menu" role="menu">
                <NavLink to="/profile" role="menuitem" onClick={() => setProfileMenuOpen(false)}>
                  <UserRound size={16} /> My profile
                </NavLink>
                <button type="button" role="menuitem" onClick={signOut}>
                  <LogOut size={16} /> Sign out
                </button>
              </div>
            )}
          </div>
        </header>
        <div className="content"><Outlet /></div>
      </main>
    </div>
  );
}
