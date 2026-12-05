import { Link } from 'react-router-dom';
import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { api } from '../services/api';
import PasswordInput from '../components/PasswordInput';

export default function ClinicRegistration() {
  const { register, handleSubmit, reset, watch } = useForm({
    defaultValues: { clinic_type: 'Clinic' },
  });
  const clinicType = watch('clinic_type');
  const [error, setError] = useState('');
  const [submitted, setSubmitted] = useState(false);
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(false);
  const [registrationNumber, setRegistrationNumber] = useState('');
  const [numberLoading, setNumberLoading] = useState(false);

  useEffect(() => {
    let ignore = false;
    setNumberLoading(true);
    setRegistrationNumber('');
    api.get('/public/clinics/next-registration-number', { params: { clinic_type: clinicType } })
      .then(({ data }) => {
        if (!ignore) setRegistrationNumber(data.registration_number);
      })
      .catch((err) => {
        if (!ignore) {
          setRegistrationNumber('');
          setError(err.response?.data?.detail || 'Could not assign a registration number.');
        }
      })
      .finally(() => {
        if (!ignore) setNumberLoading(false);
      });
    return () => { ignore = true; };
  }, [clinicType]);

  const submit = async (values) => {
    setError('');
    setSubmitted(false);
    setLoading(true);
    const payload = {
      ...values,
      logo_url: values.logo_url.trim() || null,
      postal_code: values.postal_code.trim() || null,
    };
    delete payload.registration_number;
    try {
      const { data } = await api.post('/public/clinic-registration', payload);
      reset({ clinic_type: 'Clinic' });
      setRegistrationNumber(data.registration_number || '');
      setSubmitted(true);
      setNotice(data.message);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not register this clinic.');
    } finally {
      setLoading(false);
    }
  };

  const organization = clinicType === 'Hospital' ? 'hospital' : 'clinic';

  return (
    <div className="auth-page clinic-registration-page">
      <form className="auth-card clinic-registration-card" onSubmit={handleSubmit(submit)}>
        <div className="brand auth-brand"><span className="brand-mark">+</span><span>SmartClinic</span></div>
        <h1>Register a clinic or hospital</h1>
        <p>The registration number is assigned from the organization type. An administrator account is created now and can sign in after approval.</p>
        {error && <div className="alert error">{error}</div>}
        {submitted && (
          <div className="alert success">
            {notice}
          </div>
        )}
        <div className="form-grid">
          <label>Clinic or hospital name<input required maxLength={150} {...register('name')} /></label>
          <label>Organization type
            <select required {...register('clinic_type')}>
              <option value="Clinic">Clinic</option>
              <option value="Hospital">Hospital</option>
            </select>
          </label>
          <label>Organization email<input type="email" required {...register('email')} /></label>
          <label>Phone number<input required maxLength={30} {...register('phone')} /></label>
          <label>Registration number
            <input
              readOnly
              required
              value={numberLoading ? 'Assigning...' : registrationNumber}
              aria-readonly="true"
            />
          </label>
          <label>Logo URL (optional)<input type="url" {...register('logo_url')} /></label>
          <label className="form-grid-wide">Address<input required {...register('address')} /></label>
          <label>City<input required maxLength={100} {...register('city')} /></label>
          <label>State / province<input required maxLength={100} {...register('state')} /></label>
          <label>Country<input required maxLength={100} {...register('country')} /></label>
          <label>Postal code<input maxLength={20} {...register('postal_code')} /></label>
        </div>
        <h2 className="form-section-title">Clinic administrator</h2>
        <div className="form-grid">
          <label>Administrator name<input required minLength={2} maxLength={150} {...register('administrator_name')} /></label>
          <label>Administrator email<input type="email" required autoComplete="username" {...register('administrator_email')} /></label>
          <label>Administrator phone<input required maxLength={30} {...register('administrator_phone')} /></label>
          <PasswordInput
            label="Password"
            required
            minLength={8}
            maxLength={72}
            autoComplete="new-password"
            registration={register('password')}
          />
        </div>
        <button className="primary-btn" disabled={loading || numberLoading || !registrationNumber}>
          {loading ? 'Submitting...' : `Register ${organization}`}
        </button>
        <div className="auth-footer"><Link to="/login">Back to sign in</Link></div>
      </form>
    </div>
  );
}
