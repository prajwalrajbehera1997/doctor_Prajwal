import { useForm } from 'react-hook-form';
import { useNavigate, Link } from 'react-router-dom';
import { useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import PasswordInput from '../components/PasswordInput';

export default function Login() {
  const { register, handleSubmit } = useForm();
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const navigate = useNavigate();
  const { login } = useAuth();

  const submit = async (values) => {
    setLoading(true);
    setError('');
    try {
      const { data } = await api.post('/auth/login', values);
      login(data.access_token, { role: data.role, full_name: data.full_name, email: values.email.toLowerCase() });
      navigate('/dashboard');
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
        <div className="auth-footer">New patient? <Link to="/register">Create an account</Link></div>
      </form>
    </div>
  );
}
