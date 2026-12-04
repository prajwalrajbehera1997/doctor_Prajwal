import { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { api } from '../services/api';
import PasswordInput from '../components/PasswordInput';

export default function ResetPassword() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const token = searchParams.get('token') || location.state?.token || '';
  const { register, handleSubmit, watch, formState: { errors } } = useForm();
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const password = watch('new_password');

  useEffect(() => {
    if (!message) return undefined;
    const redirectTimer = window.setTimeout(
      () => navigate('/login', { replace: true }),
      1500,
    );
    return () => window.clearTimeout(redirectTimer);
  }, [message, navigate]);

  const submit = async ({ new_password }) => {
    setError('');
    setMessage('');
    setLoading(true);
    try {
      const { data } = await api.post('/auth/reset-password', { token, new_password });
      setMessage(data.message);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not reset password');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={handleSubmit(submit)}>
        <div className="brand auth-brand"><span className="brand-mark">+</span><span>Smart Clinic</span></div>
        <h1>Set a new password</h1>
        {!token && <div className="alert error">This reset link is missing its token. Request another link.</div>}
        {error && <div className="alert error">{error}</div>}
        {message && <div className="alert success">{message}</div>}
        <PasswordInput label="New password" minLength={8} required registration={register('new_password')} />
        <PasswordInput
          label="Confirm new password"
          required
          registration={register('confirm_password', {
            validate: (value) => value === password || 'Passwords do not match',
          })}
        />
        {errors.confirm_password && <span className="field-error">{errors.confirm_password.message}</span>}
        <button className="primary-btn" disabled={loading || !token || Boolean(message)}>
          {loading ? 'Updating...' : 'Reset password'}
        </button>
        <div className="auth-footer"><Link to="/login">Back to sign in</Link></div>
      </form>
    </div>
  );
}
