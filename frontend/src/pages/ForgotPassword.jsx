import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { api } from '../services/api';

export default function ForgotPassword() {
  const navigate = useNavigate();
  const { register, handleSubmit } = useForm();
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const submit = async ({ email }) => {
    setError('');
    setMessage('');
    setLoading(true);
    try {
      const { data } = await api.post('/auth/forgot-password', { email });
      if (data.development_reset_token) {
        navigate('/reset-password', { state: { token: data.development_reset_token } });
      } else {
        setMessage(data.message);
      }
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not request a password reset');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={handleSubmit(submit)}>
        <div className="brand auth-brand"><span className="brand-mark">+</span><span>Smart Clinic</span></div>
        <h1>Forgot password?</h1>
        <p>Enter your account email to securely set a new password.</p>
        {error && <div className="alert error">{error}</div>}
        {message && <div className="alert success">{message}</div>}
        <label>Email address<input type="email" required {...register('email')} /></label>
        <button className="primary-btn" disabled={loading}>{loading ? 'Checking...' : 'Continue'}</button>
        <div className="auth-footer"><Link to="/login">Back to sign in</Link></div>
      </form>
    </div>
  );
}
