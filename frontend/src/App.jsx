import { Navigate, Route, Routes } from 'react-router-dom';
import AppLayout from './layouts/AppLayout';
import Login from './pages/Login';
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
import { useAuth } from './context/AuthContext';

function Protected({ children }) {
  const { user } = useAuth();
  return user ? children : <Navigate to="/login" replace />;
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

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route element={<Protected><AppLayout /></Protected>}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/appointments" element={<Appointments />} />
        <Route path="/book" element={<BookAppointment />} />
        <Route path="/patients" element={<Patients />} />
        <Route path="/doctors" element={<ClinicStaffOnly><Doctors /></ClinicStaffOnly>} />
        <Route path="/departments" element={<Departments />} />
        <Route path="/profile" element={<Profile />} />
        <Route path="/availability" element={<DoctorOnly><WeeklyAvailability /></DoctorOnly>} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
