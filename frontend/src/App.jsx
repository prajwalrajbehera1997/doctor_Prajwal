import { lazy, Suspense } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import AppLayout from './layouts/AppLayout';
import Login from './pages/Login';
import ClinicRegistration from './pages/ClinicRegistration';
import Register from './pages/Register';
import ForgotPassword from './pages/ForgotPassword';
import ResetPassword from './pages/ResetPassword';
import Dashboard from './pages/Dashboard';
import Appointments from './pages/Appointments';
import BookAppointment from './pages/BookAppointment';
import Patients from './pages/Patients';
import Doctors from './pages/Doctors';
import Departments from './pages/Departments';
import Profile from './pages/Profile';
import WeeklyAvailability from './pages/WeeklyAvailability';
import ClinicSubscription from './pages/ClinicSubscription';
import { useAuth } from './context/AuthContext';

const SuperAdminLayout = lazy(() => import('./layouts/SuperAdminLayout'));
const SuperAdminDashboard = lazy(() => import('./pages/SuperAdminDashboard'));
const SuperAdminClinics = lazy(() => import('./pages/SuperAdminClinics'));
const SuperAdminRequests = lazy(() => import('./pages/SuperAdminRequests'));
const SuperAdminAdministrators = lazy(() => import('./pages/SuperAdminAdministrators'));
const SuperAdminOverview = lazy(() => import('./pages/SuperAdminOverview'));
const SuperAdminSubscriptions = lazy(() => import('./pages/SuperAdminSubscriptions'));
const SuperAdminPayments = lazy(() => import('./pages/SuperAdminPayments'));
const SuperAdminReports = lazy(() => import('./pages/SuperAdminReports'));
const SuperAdminNotifications = lazy(() => import('./pages/SuperAdminNotifications'));
const SuperAdminAuditLogs = lazy(() => import('./pages/SuperAdminAuditLogs'));
const SuperAdminSettings = lazy(() => import('./pages/SuperAdminSettings'));
const SuperAdminProfile = lazy(() => import('./pages/SuperAdminProfile'));

function Protected({ children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return user.role === 'SuperAdmin' ? <Navigate to="/super-admin" replace /> : children;
}

function SuperAdminOnly({ children }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  return user.role === 'SuperAdmin' ? children : <Navigate to="/dashboard" replace />;
}

function DoctorOnly({ children }) {
  const { user } = useAuth();
  return user?.role === 'Doctor' ? children : <Navigate to="/dashboard" replace />;
}

function ClinicStaffOnly({ children }) {
  const { user } = useAuth();
  return ['Admin', 'Receptionist'].includes(user?.role)
    ? children
    : <Navigate to="/dashboard" replace />;
}

function ClinicAdminOnly({ children }) {
  const { user } = useAuth();
  return user?.role === 'Admin' ? children : <Navigate to="/dashboard" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/super-admin/login" element={<Navigate to="/login" replace />} />
      <Route path="/register" element={<Register />} />
      <Route path="/register-clinic" element={<ClinicRegistration />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/super-admin" element={<SuperAdminOnly><Suspense fallback={<div className="loading">Loading platform...</div>}><SuperAdminLayout /></Suspense></SuperAdminOnly>}>
        <Route index element={<Navigate to="dashboard" replace />} />
        <Route path="dashboard" element={<SuperAdminDashboard />} />
        <Route path="clinics" element={<SuperAdminClinics />} />
        <Route path="hospitals" element={<SuperAdminClinics />} />
        <Route path="clinic-requests" element={<SuperAdminRequests />} />
        <Route path="clinic-administrators" element={<SuperAdminAdministrators />} />
        <Route path="doctors" element={<SuperAdminOverview view="doctors" />} />
        <Route path="patients" element={<SuperAdminOverview view="patients" />} />
        <Route path="appointments" element={<SuperAdminOverview view="appointments" />} />
        <Route path="subscriptions" element={<SuperAdminSubscriptions />} />
        <Route path="payments" element={<SuperAdminPayments />} />
        <Route path="reports" element={<SuperAdminReports />} />
        <Route path="notifications" element={<SuperAdminNotifications />} />
        <Route path="audit-logs" element={<SuperAdminAuditLogs />} />
        <Route path="settings" element={<SuperAdminSettings />} />
        <Route path="profile" element={<SuperAdminProfile />} />
      </Route>
      <Route element={<Protected><AppLayout /></Protected>}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/appointments" element={<Appointments />} />
        <Route path="/book" element={<BookAppointment />} />
        <Route path="/patients" element={<Patients />} />
        <Route path="/doctors" element={<ClinicStaffOnly><Doctors /></ClinicStaffOnly>} />
        <Route path="/departments" element={<Departments />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/subscription" element={<ClinicAdminOnly><ClinicSubscription /></ClinicAdminOnly>} />
        <Route path="/availability" element={<DoctorOnly><WeeklyAvailability /></DoctorOnly>} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
