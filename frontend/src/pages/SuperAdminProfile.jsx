import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

export default function SuperAdminProfile() {
  const { user, updateUser } = useAuth();
  const { register, handleSubmit, reset } = useForm();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    api.get('/auth/me')
      .then(({ data }) => reset(data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load your profile.'))
      .finally(() => setLoading(false));
  }, [reset]);

  const save = async (values) => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const { data } = await api.patch('/auth/me', {
        full_name: values.full_name,
        phone: values.phone || null,
      });
      updateUser(data);
      setNotice('Profile updated.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update your profile.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <div className="loading">Loading your profile...</div>;
  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Account</span><h1>My profile</h1></div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      <form className="panel super-admin-profile-form" onSubmit={handleSubmit(save)}>
        <label>Full name<input required minLength={2} maxLength={150} {...register('full_name')} /></label>
        <label>Email address<input disabled value={user?.email || ''} readOnly /></label>
        <label>Phone<input maxLength={30} {...register('phone')} /></label>
        <button className="primary-btn" type="submit" disabled={saving}>{saving ? 'Saving...' : 'Save profile'}</button>
      </form>
    </>
  );
}
