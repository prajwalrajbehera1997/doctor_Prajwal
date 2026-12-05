import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { api } from '../services/api';
import PasswordInput from '../components/PasswordInput';
import { CountrySelect, InternationalPhoneInput, setPhoneCountry } from '../components/InternationalFields';

export default function Register() {
  const { register, handleSubmit } = useForm();
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);
  const [country, setCountry] = useState('');
  const [phone, setPhone] = useState('');
  const [clinics, setClinics] = useState([]);
  const [clinicId, setClinicId] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    api.get('/public/clinics')
      .then(({ data }) => {
        setClinics(data);
        if (data.length === 1) setClinicId(String(data[0].id));
      })
      .catch((err) => setError(err.response?.data?.detail || 'Could not load active clinics.'));
  }, []);

  const submit = async (values) => {
    setError('');
    setSuccess(false);
    if (!clinicId) {
      setError('Choose a clinic to create your patient account.');
      return;
    }
    setLoading(true);
    try {
      await api.post('/auth/register', {
        ...values,
        clinic_id: Number(clinicId),
        country,
        phone,
      });
      setSuccess(true);
      setTimeout(() => navigate('/login'), 900);
    } catch (err) {
      setError(err.response?.data?.detail || 'Registration failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="auth-card" onSubmit={handleSubmit(submit)}>
        <div className="brand auth-brand"><span className="brand-mark">+</span><span>Smart Clinic</span></div>
        <h1>Create your patient account</h1>
        {error && <div className="alert error">{error}</div>}
        {success && <div className="alert success">Account created. Redirecting to sign in...</div>}
        <label>Full name<input required minLength={2} maxLength={150} autoComplete="name" {...register('full_name')} /></label>
        <label>Email address<input type="email" required autoComplete="email" {...register('email')} /></label>
        <label>Clinic
          <select
            required
            value={clinicId}
            onChange={(event) => setClinicId(event.target.value)}
            disabled={!clinics.length}
          >
            <option value="">Select a clinic</option>
            {clinics.map((clinic) => (
              <option key={clinic.id} value={clinic.id}>
                {clinic.name}{clinic.city ? ` · ${clinic.city}` : ''}
              </option>
            ))}
          </select>
        </label>
        <CountrySelect
          id="registration-country"
          value={country}
          required
          onChange={(nextCountry) => {
            setPhone((current) => setPhoneCountry(current, country, nextCountry));
            setCountry(nextCountry);
          }}
        />
        <InternationalPhoneInput
          country={country}
          phone={phone}
          required
          autoComplete="tel"
          onChange={setPhone}
        />
        <PasswordInput label="Password" required minLength={8} maxLength={72} autoComplete="new-password" registration={register('password')} />
        <button className="primary-btn" disabled={loading || success}>{loading ? 'Creating account...' : 'Create account'}</button>
        <div className="auth-footer">Already registered? <Link to="/login">Sign in</Link></div>
        <div className="auth-footer">New clinic? <Link to="/register-clinic">Request registration</Link></div>
      </form>
    </div>
  );
}