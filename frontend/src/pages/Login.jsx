import { useForm } from 'react-hook-form';
import { useNavigate, Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import PasswordInput from '../components/PasswordInput';
import { startPatientGoogleCalendarConsent } from '../utils/googleCalendar';

export default function Login() {
  const { register, handleSubmit } = useForm();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { login, user } = useAuth();

  useEffect(() => {
    if (user && !loading) {
      navigate(user.role === 'SuperAdmin' ? '/super-admin' : '/dashboard', { replace: true });
    }
  }, [loading, navigate, user]);

  const submit = async (values) => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.post('/auth/login', values);
      login(data.access_token, { role: data.role, full_name: data.full_name, email: values.email.toLowerCase() });
      if (data.role === 'Patient' || data.role === 'Doctor') {
        try {
          const result = await startPatientGoogleCalendarConsent(values.email);
          if (result === 'redirecting') return;
          if (result === 'not_configured') {
            navigate('/profile');
            return;
          }
        } catch {
          navigate('/profile', { state: { googleConnectionIssue: true } });
          return;
        }
      }
      navigate(data.role === 'SuperAdmin' ? '/super-admin' : '/dashboard');
    } catch (err) {
      setError(err.response?.data?.detail || 'Unable to sign in');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={handleSubmit(submit)}>
        <div className="brand auth-brand"><span className="brand-mark">+</span><span>Smart Clinic</span></div>
        <h1>Welcome back</h1>
        <p>Sign in to manage your clinic</p>
        {error && <div className="alert error">{error}</div>}
        <label>Email address<input type="email" required {...register('email')} /></label>
        <PasswordInput label="Password" required minLength={6} registration={register('password')} />
        <div className="forgot-link"><Link to="/forgot-password">Forgot password?</Link></div>
        <button className="primary-btn" disabled={loading}>{loading ? 'Signing in...' : 'Sign in'}</button>
        <div className="auth-footer"><Link to="/register">Register as a patient</Link></div>
        <div className="auth-footer"><Link to="/register-clinic">Register a clinic or hospital</Link> · Sign in after approval</div>
      </form>
    </div>
  );
}
