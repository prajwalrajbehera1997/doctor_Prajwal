import { useForm } from 'react-hook-form';
import { Link, useNavigate } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import PasswordInput from '../components/PasswordInput';
import { CountrySelect, InternationalPhoneInput, setPhoneCountry } from '../components/InternationalFields';
import { startPatientGoogleCalendarConsent } from '../utils/googleCalendar';

export default function Register() {
  const { register, handleSubmit } = useForm();
  const [error, setError] = useState('');
  const [success, setSuccess] = useState(false);
  const [loading, setLoading] = useState(false);
  const [accountType, setAccountType] = useState('Patient');
  const [country, setCountry] = useState('');
  const [phone, setPhone] = useState('');
  const [clinics, setClinics] = useState([]);
  const [clinicId, setClinicId] = useState('');
  const navigate = useNavigate();
  const { login } = useAuth();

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
      setError('Choose a clinic to continue.');
      return;
    }
    setLoading(true);
    try {
      if (accountType === 'Doctor') {
        await api.post('/auth/register-doctor', {
          ...values,
          clinic_id: Number(clinicId),
          country,
          phone,
        });
        setSuccess(true);
      } else {
        await api.post('/auth/register', {
          ...values,
          clinic_id: Number(clinicId),
          country,
          phone,
        });
        setSuccess(true);
        let session;
        try {
          ({ data: session } = await api.post('/auth/login', {
            email: values.email,
            password: values.password,
          }));
        } catch {
          setTimeout(() => navigate('/login'), 900);
          return;
        }

        login(session.access_token, {
          role: session.role,
          full_name: session.full_name,
          email: values.email.toLowerCase(),
        });
        try {
          const result = await startPatientGoogleCalendarConsent(values.email);
          navigate(
            result === 'not_configured' ? '/profile' : '/dashboard',
            { replace: true },
          );
        } catch {
          navigate('/profile', {
            replace: true,
            state: { googleConnectionIssue: true },
          });
        }
      }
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
        <h1>{accountType === 'Doctor' ? 'Request a doctor account' : 'Create your patient account'}</h1>
        {error && <div className="alert error">{error}</div>}
        {success && (
          <div className="alert success">
            {accountType === 'Doctor'
              ? 'Your doctor registration request was sent to the clinic for approval. You can sign in after it is approved.'
              : 'Account created. Starting Google Calendar connection...'}
          </div>
        )}
        <label>Account type
          <select value={accountType} onChange={(event) => setAccountType(event.target.value)} disabled={loading || success}>
            <option value="Patient">Patient</option>
            <option value="Doctor">Doctor</option>
          </select>
        </label>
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
        {accountType === 'Doctor' && (
          <>
            <label>Registration number<input required maxLength={50} {...register('registration_number')} /></label>
            <label>Specialization<input maxLength={100} {...register('specialization')} /></label>
            <label>Qualification<input maxLength={255} {...register('qualification')} /></label>
            <label>City<input required maxLength={100} {...register('city')} /></label>
            <label>State or province<input required maxLength={100} {...register('state')} /></label>
            <label>Practice address<textarea {...register('address')} /></label>
          </>
        )}
        <PasswordInput label="Password" required minLength={8} maxLength={72} autoComplete="new-password" registration={register('password')} />
        <button className="primary-btn" disabled={loading || success}>{loading ? 'Submitting...' : accountType === 'Doctor' ? 'Submit for approval' : 'Create account'}</button>
        <div className="auth-footer">Already registered? <Link to="/login">Sign in</Link></div>
        <div className="auth-footer">New clinic? <Link to="/register-clinic">Request registration</Link></div>
      </form>
    </div>
  );
}