import { useEffect, useRef, useState } from 'react';
import { useForm } from 'react-hook-form';
import { useLocation, useSearchParams } from 'react-router-dom';
import { Camera, ImagePlus } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { currencyCodes } from '../utils/currencies';
import { formatDate } from '../utils/formatting';
import { CountrySelect, findCountry, getCountryFromPhone, InternationalPhoneInput, setPhoneCountry } from '../components/InternationalFields';
import ExportActions from '../components/ExportActions';

const localeOptions = [
  ['en-US', 'English (United States)'], ['en-GB', 'English (United Kingdom)'],
  ['en-IN', 'English (India)'], ['fr-FR', 'Français'], ['de-DE', 'Deutsch'],
  ['es-ES', 'Español'], ['pt-BR', 'Português (Brasil)'], ['ar-SA', 'العربية'],
  ['ja-JP', '日本語'], ['zh-CN', '中文（简体）'],
];
const timeZones = typeof Intl.supportedValuesOf === 'function'
  ? Intl.supportedValuesOf('timeZone')
  : ['UTC', 'America/Los_Angeles', 'America/New_York', 'Asia/Kolkata', 'Asia/Tokyo', 'Europe/London'];

export default function Profile() {
  const { user, updateUser, preferences, updatePreferences } = useAuth();
  const [profile, setProfile] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [savingRegional, setSavingRegional] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [clinicGoogleStatus, setClinicGoogleStatus] = useState(null);
  const [clinicGoogleError, setClinicGoogleError] = useState('');
  const [clinicGoogleBusy, setClinicGoogleBusy] = useState(false);
  const [whatsappStatus, setWhatsappStatus] = useState(null);
  const [whatsappStatusError, setWhatsappStatusError] = useState('');
  const [googleStatus, setGoogleStatus] = useState(null);
  const [googleError, setGoogleError] = useState('');
  const [googleBusy, setGoogleBusy] = useState(false);
  const [calendarId, setCalendarId] = useState('');
  const [spreadsheetId, setSpreadsheetId] = useState('');
  const [phoneCountry, setPhoneCountryValue] = useState('');
  const [regional, setRegional] = useState(preferences);
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const photoInput = useRef(null);
  const { register, handleSubmit, reset, setValue, watch } = useForm();
  const profileCountry = watch('country') || phoneCountry;
  const profilePhone = watch('phone') || '';

  useEffect(() => setRegional(preferences), [preferences]);

  useEffect(() => {
    if (location.state?.googleConnectionIssue) {
      setGoogleError('We could not start Google Calendar consent automatically. You can try connecting from this page.');
    }
  }, [location.state]);

  useEffect(() => {
    if (
      profile?.role === 'Doctor'
      && profile.consultation_fee_currency
      && preferences.currency !== profile.consultation_fee_currency
    ) {
      updatePreferences({ currency: profile.consultation_fee_currency });
    }
  }, [profile?.role, profile?.consultation_fee_currency, preferences.currency, updatePreferences]);

  useEffect(() => {
    let active = true;
    api.get('/auth/me')
      .then(({ data }) => {
        if (active) {
          const initialProfile = {
            ...data,
            country: data.country || getCountryFromPhone(data.patient_phone || data.phone),
          };
          setProfile(initialProfile);
          setPhoneCountryValue(
            initialProfile.country
            || getCountryFromPhone(data.phone)
            || findCountry(preferences.region)?.name
            || ''
          );
          reset(initialProfile);
        }
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Could not load your profile');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [reset]);

  useEffect(() => {
    if (!profile?.clinic_id) return;
    let active = true;
    api.get('/clinic-google/status')
      .then(({ data }) => {
        if (active) {
          setClinicGoogleStatus(data);
          setCalendarId(data.calendar_id || '');
          setSpreadsheetId(data.spreadsheet_id || '');
        }
      })
      .catch((err) => {
        if (active) setClinicGoogleError(err.response?.data?.detail || 'Could not load clinic Google settings');
      });
    return () => { active = false; };
  }, [profile?.clinic_id]);

  useEffect(() => {
    if (!['Patient', 'Doctor'].includes(profile?.role)) return;
    let active = true;
    api.get('/google/status')
      .then(({ data }) => {
        if (active) setGoogleStatus(data);
      })
      .catch((err) => {
        if (active) setGoogleError(err.response?.data?.detail || 'Could not load Google account status');
      });
    return () => { active = false; };
  }, [profile?.role]);

  useEffect(() => {
    const result = searchParams.get('google');
    if (!result) return;
    setSuccess(result === 'connected'
      ? 'Your Google account has been connected.'
      : 'Google account connection was not completed.');
    const nextParams = new URLSearchParams(searchParams);
    nextParams.delete('google');
    setSearchParams(nextParams, { replace: true });
  }, [searchParams, setSearchParams]);

  useEffect(() => {
    if (profile?.role !== 'Admin') return;
    let active = true;
    api.get('/automation/status')
      .then(({ data }) => {
        if (active) setWhatsappStatus(data);
      })
      .catch((err) => {
        if (active) setWhatsappStatusError(err.response?.data?.detail || 'Could not load WhatsApp setup status');
      });
    return () => { active = false; };
  }, [profile?.role]);

  const save = async (values) => {
    setSaving(true);
    setError('');
    setSuccess('');
    const updates = {
      full_name: values.full_name,
      phone: values.phone || null,
    };
    if (['Patient', 'Doctor'].includes(profile.role)) {
      updates.whatsapp_opt_in = Boolean(values.whatsapp_opt_in);
    }
    if (profile.role === 'Patient') {
      updates.date_of_birth = values.date_of_birth || null;
      updates.gender = values.gender || null;
      updates.address = values.address || null;
      updates.city = values.city || null;
      updates.state = values.state || null;
      updates.country = values.country || null;
    } else if (profile.role === 'Doctor') {
      updates.city = values.city;
      updates.state = values.state;
      updates.country = values.country;
      updates.address = values.address || null;
      updates.bio = values.bio?.trim() || null;
    }

    try {
      const { data } = await api.patch('/auth/me', updates);
      setProfile(data);
      reset(data);
      updateUser(data);
      setSuccess('Your profile has been updated.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your profile');
    } finally {
      setSaving(false);
    }
  };

  const changePhoto = (event) => {
    const input = event.currentTarget;
    const [file] = input.files || [];
    input.value = '';
    if (!file) return;
    if (!file.type.startsWith('image/')) {
      setError('Choose an image file for your profile picture.');
      return;
    }
    if (file.size > 2 * 1024 * 1024) {
      setError('Profile pictures must be 2 MB or smaller.');
      return;
    }
    setError('');
    setSuccess('');
    const reader = new FileReader();
    reader.onload = () => {
      try {
        updateUser({ avatar_data_url: reader.result });
        setSuccess('Your profile picture has been updated.');
      } catch {
        setError('Could not save your profile picture in this browser.');
      }
    };
    reader.onerror = () => setError('Could not read the selected image.');
    reader.readAsDataURL(file);
  };

  const saveRegional = async (event) => {
    event.preventDefault();
    setSavingRegional(true);
    setError('');
    setSuccess('');
    try {
      if (
        profile.role === 'Doctor'
        && profile.consultation_fee != null
        && profile.consultation_fee_currency !== regional.currency
      ) {
        const { data } = await api.put('/doctors/me/consultation-fee', {
          consultation_fee: profile.consultation_fee,
          consultation_fee_currency: regional.currency,
        });
        setProfile((current) => ({ ...current, ...data }));
      }
      updatePreferences(regional);
      setSuccess('Your regional preferences have been saved.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your regional preferences.');
    } finally {
      setSavingRegional(false);
    }
  };

  const saveClinicGoogleConfiguration = async (event) => {
    event.preventDefault();
    setClinicGoogleBusy(true);
    setClinicGoogleError('');
    try {
      const { data } = await api.put('/clinic-google/config', {
        calendar_id: calendarId.trim(),
        spreadsheet_id: spreadsheetId.trim(),
      });
      setClinicGoogleStatus(data);
      setSuccess('Shared clinic Google integration settings saved.');
    } catch (err) {
      setClinicGoogleError(err.response?.data?.detail || 'Could not save clinic Google settings');
    } finally {
      setClinicGoogleBusy(false);
    }
  };

  const connectGoogleAccount = async () => {
    setGoogleBusy(true);
    setGoogleError('');
    try {
      const { data } = await api.post('/google/connect');
      window.location.assign(data.authorization_url);
    } catch (err) {
      setGoogleError(err.response?.data?.detail || 'Could not start Google account connection');
      setGoogleBusy(false);
    }
  };

  const disconnectGoogleAccount = async () => {
    setGoogleBusy(true);
    setGoogleError('');
    try {
      await api.delete('/google/disconnect');
      setGoogleStatus((current) => ({
        ...current,
        linked: false,
        google_email: null,
        spreadsheet_url: null,
      }));
      setSuccess('Your Google account has been disconnected.');
    } catch (err) {
      setGoogleError(err.response?.data?.detail || 'Could not disconnect your Google account');
    } finally {
      setGoogleBusy(false);
    }
  };

  const removePhoto = () => {
    try {
      updateUser({ avatar_data_url: null });
      setSuccess('Your profile picture has been removed.');
      setError('');
    } catch {
      setError('Could not update your profile picture in this browser.');
    }
  };

  const changeProfileCountry = (country) => {
    setPhoneCountryValue(country);
    setValue('country', country, { shouldDirty: true });
    setValue('phone', setPhoneCountry(profilePhone, profileCountry, country), { shouldDirty: true });
  };

  const changePhoneCountry = (country) => {
    setPhoneCountryValue(country);
    setValue('phone', setPhoneCountry(profilePhone, phoneCountry, country), { shouldDirty: true });
  };

  const profileExportRecords = profile?.role === 'Patient'
    ? [{
      'Patient ID': profile.patient_id ?? '',
      'Patient code': profile.patient_code || '',
      'Full name': profile.full_name,
      'Date of birth': profile.date_of_birth ? formatDate(profile.date_of_birth, preferences.locale) : '',
      Gender: profile.gender || '',
      Country: profile.country || '',
      'Phone number': profile.patient_phone || profile.phone || '',
      'Email address': profile.patient_email || profile.email,
      Address: profile.address || '',
      City: profile.city || '',
      'State or province': profile.state || '',
    }]
    : profile?.role === 'Doctor'
      ? [{
        'Registration number': profile.registration_number || '',
        'Full name': profile.full_name,
        Department: profile.department_name || '',
        Specialization: profile.specialization || '',
        Qualification: profile.qualification || '',
        'Professional bio': profile.bio || '',
        'Consultation fee': profile.consultation_fee ?? '',
        Currency: profile.consultation_fee_currency || '',
        'Email address': profile.email,
        'Phone number': profile.phone || '',
        Address: profile.address || '',
        City: profile.city || '',
        'State or province': profile.state || '',
        Country: profile.country || '',
      }]
      : [];
  const profileExportTitle = profile?.role === 'Patient' ? 'My patient record' : 'My doctor record';
  const profileExportFilename = profile?.role === 'Patient' ? 'my-patient-record' : 'my-doctor-record';

  return (
    <div>
      <div className="page-heading">
        <div><span className="eyebrow">Account settings</span><h1>My profile</h1></div>
        {profileExportRecords.length > 0 && (
          <div className="page-actions">
            <ExportActions
              title={profileExportTitle}
              filename={profileExportFilename}
              records={profileExportRecords}
            />
          </div>
        )}
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      {loading && <div className="loading">Loading your profile...</div>}
      {!loading && profile && (
        <div className="profile-layout">
          <section className="panel profile-summary">
            <div className="profile-avatar">
              {user?.avatar_data_url
                ? <img src={user.avatar_data_url} alt={`${profile.full_name}'s profile`} />
                : profile.full_name?.[0] || 'U'}
            </div>
            <input ref={photoInput} className="visually-hidden" type="file" accept="image/*" onChange={changePhoto} />
            <button className="secondary-btn photo-button" type="button" onClick={() => photoInput.current?.click()}>
              <Camera size={16} /> Change picture
            </button>
            {user?.avatar_data_url && (
              <button className="danger-link remove-photo" type="button" onClick={removePhoto}>
                Remove picture
              </button>
            )}
            <h2>{profile.full_name}</h2>
            <p>{profile.email}</p>
            <span className="status confirmed">{profile.role}</span>
            {profile.role === 'Patient' && profile.patient_code && (
              <div className="profile-extra"><strong>Patient ID</strong><span>{profile.patient_code}</span></div>
            )}
            {profile.role === 'Doctor' && profile.registration_number && (
              <div className="profile-extra"><strong>Registration number</strong><span>{profile.registration_number}</span></div>
            )}
            {profile.specialization && <div className="profile-extra"><strong>Specialization</strong><span>{profile.specialization}</span></div>}
            {profile.qualification && <div className="profile-extra"><strong>Qualification</strong><span>{profile.qualification}</span></div>}
            {profile.bio && <div className="profile-extra"><strong>Bio</strong><span>{profile.bio}</span></div>}
            {profile.department_name && <div className="profile-extra"><strong>Department</strong><span>{profile.department_name}</span></div>}
          </section>

          <div className="profile-sections">
            <form className="panel profile-form" onSubmit={handleSubmit(save)}>
              <div className="panel-heading"><h2>Personal information</h2></div>
              <div className="profile-form-content">
                <div className="form-grid">
                  <label>Full name<input required minLength={2} {...register('full_name')} /></label>
                  <label>Email address<input value={profile.email} readOnly /></label>
                  {['Patient', 'Doctor'].includes(profile.role) && (
                    <label className="span-2 whatsapp-opt-in">
                      <input type="checkbox" {...register('whatsapp_opt_in')} />
                      <span>Receive appointment updates and one-hour reminders on WhatsApp</span>
                    </label>
                  )}
                  {profile.role === 'Patient' && (
                    <label>Gender
                      <select {...register('gender')}>
                        <option value="">Select gender</option>
                        <option>Male</option>
                        <option>Female</option>
                        <option>Other</option>
                      </select>
                    </label>
                  )}
                  {!['Patient', 'Doctor'].includes(profile.role) && (
                    <CountrySelect
                      id="profile-phone-country"
                      value={phoneCountry}
                      onChange={changePhoneCountry}
                    />
                  )}
                  {['Patient', 'Doctor'].includes(profile.role) && (
                    <input type="hidden" {...register('country')} />
                  )}
                  <input type="hidden" {...register('phone')} />
                  <InternationalPhoneInput
                    country={profileCountry}
                    phone={profilePhone}
                    onChange={(phone) => setValue('phone', phone, { shouldDirty: true })}
                  />
                  {profile.role === 'Patient' && (
                    <>
                      <label>Date of birth<input type="date" {...register('date_of_birth')} /></label>
                      <label className="span-2">Address<textarea {...register('address')} /></label>
                      <label>City<input maxLength={100} autoComplete="address-level2" {...register('city')} /></label>
                      <label>State or province<input maxLength={100} autoComplete="address-level1" {...register('state')} /></label>
                      <CountrySelect
                        id="profile-country"
                        value={profileCountry}
                        required={Boolean(profilePhone)}
                        onChange={changeProfileCountry}
                      />
                    </>
                  )}
                  {profile.role === 'Doctor' && (
                    <>
                      <label className="span-2">Practice address<textarea {...register('address')} /></label>
                      <label>City<input required maxLength={100} autoComplete="address-level2" {...register('city')} /></label>
                      <label>State or province<input required maxLength={100} autoComplete="address-level1" {...register('state')} /></label>
                      <CountrySelect
                        id="profile-country"
                        value={profileCountry}
                        required
                        onChange={changeProfileCountry}
                      />
                      <label className="span-2">Professional bio<textarea maxLength={5000} {...register('bio')} /></label>
                    </>
                  )}
                </div>
                <div className="form-actions">
                  <button className="primary-btn" disabled={saving}>{saving ? 'Saving...' : 'Save changes'}</button>
                </div>
              </div>
            </form>

            <form className="panel regional-form" onSubmit={saveRegional}>
              <div className="panel-heading">
                <h2><ImagePlus size={17} /> Regional preferences</h2>
                <p>Set your currency, date and time format, and preferred time zone.</p>
              </div>
              <div className="profile-form-content">
                <div className="form-grid">
                  <label>
                    Country or region
                    <input
                      autoComplete="country-name"
                      maxLength={80}
                      required
                      value={regional.region}
                      onChange={(event) => setRegional({ ...regional, region: event.target.value })}
                      placeholder="Country or region"
                    />
                  </label>
                  <label>
                    Regional format
                    <select value={regional.locale} onChange={(event) => setRegional({ ...regional, locale: event.target.value })}>
                      {localeOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                      {!localeOptions.some(([value]) => value === regional.locale) && <option value={regional.locale}>{regional.locale}</option>}
                    </select>
                  </label>
                  <label>
                    Currency
                    <select value={regional.currency} onChange={(event) => setRegional({ ...regional, currency: event.target.value })}>
                      {!currencyCodes.includes(regional.currency) && <option value={regional.currency}>{regional.currency}</option>}
                      {currencyCodes.map((currency) => <option key={currency} value={currency}>{currency}</option>)}
                    </select>
                  </label>
                  <label className="span-2">
                    Time zone
                    <select value={regional.timeZone} onChange={(event) => setRegional({ ...regional, timeZone: event.target.value })}>
                      {!timeZones.includes(regional.timeZone) && <option value={regional.timeZone}>{regional.timeZone}</option>}
                      {timeZones.map((timeZone) => <option key={timeZone} value={timeZone}>{timeZone.replaceAll('_', ' ')}</option>)}
                    </select>
                  </label>
                </div>
                <div className="regional-preview">
                  <span>Preview</span>
                  <strong>{new Intl.DateTimeFormat(regional.locale, { dateStyle: 'medium', timeStyle: 'short', timeZone: regional.timeZone }).format(new Date())}</strong>
                </div>
                <p className="regional-hint">For doctors, profile currency and consultation fee currency stay in sync; changing currency does not convert the fee amount. Appointment times follow the clinic schedule.</p>
                <div className="form-actions">
                  <button className="primary-btn" disabled={savingRegional}>{savingRegional ? 'Saving...' : 'Save preferences'}</button>
                </div>
              </div>
            </form>
            {profile.clinic_id && (
              <>
              {profile.role === 'Admin' && (
                <section className="panel">
                  <div className="panel-heading">
                    <h2>WhatsApp appointment messages</h2>
                    <p>These server settings control booking notices, confirmations, cancellations, appointment updates, and one-hour reminders.</p>
                  </div>
                  <div className="profile-form-content">
                    {whatsappStatusError && <div className="alert error">{whatsappStatusError}</div>}
                    {whatsappStatus?.reminders_ready && whatsappStatus?.booking_messages_ready && whatsappStatus?.cancellations_ready && whatsappStatus?.updates_ready ? (
                      <p className="alert success">WhatsApp credentials and all message templates are configured. Patients and doctors must still opt in on their profiles.</p>
                    ) : (
                      <div className="alert error">
                        WhatsApp is not fully configured on this backend server. Add the missing settings to its environment, then restart the backend.
                        {whatsappStatus?.missing_configuration?.length > 0 && (
                          <ul>{whatsappStatus.missing_configuration.map((setting) => <li key={setting}><code>{setting}</code></li>)}</ul>
                        )}
                      </div>
                    )}
                  </div>
                </section>
              )}
              <section className="panel">
                <div className="panel-heading">
                  <h2>Shared clinic Google calendar and records</h2>
                  <p>Appointments sync to the clinic's shared Google Calendar and Sheet. Patients and doctors can also connect their own calendars below.</p>
                </div>
                <div className="profile-form-content">
                  {clinicGoogleError && <div className="alert error">{clinicGoogleError}</div>}
                  {clinicGoogleStatus?.configured ? (
                    <>
                      <p>Shared service account: <strong>{clinicGoogleStatus.service_account_email}</strong></p>
                      <p className="regional-hint">Pending appointments are tentative; confirmed appointments are confirmed. Cancelled appointments are removed from the shared Calendar.</p>
                      <a className="secondary-btn" href={clinicGoogleStatus.spreadsheet_url} target="_blank" rel="noreferrer">Open clinic Google Sheet</a>
                    </>
                  ) : (
                    <p className="regional-hint">
                      Shared Google sync is not configured yet. A clinic Admin can add the Calendar and Sheet IDs after the service account is set up on the backend.
                    </p>
                  )}
                  {profile.role === 'Admin' && (
                    <form className="form-grid" onSubmit={saveClinicGoogleConfiguration}>
                      <label className="span-2">Google Calendar ID
                        <input required value={calendarId} onChange={(event) => setCalendarId(event.target.value)} />
                      </label>
                      <label className="span-2">Google Spreadsheet ID
                        <input required value={spreadsheetId} onChange={(event) => setSpreadsheetId(event.target.value)} />
                      </label>
                      <p className="regional-hint span-2">
                        Share both Google resources with the service-account email above and grant edit access. The service-account key stays on the backend.
                      </p>
                      <div className="form-actions span-2">
                        <button className="primary-btn" disabled={clinicGoogleBusy || !clinicGoogleStatus?.service_account_configured}>
                          {clinicGoogleBusy ? 'Saving...' : 'Save shared Google settings'}
                        </button>
                      </div>
                    </form>
                  )}
                </div>
              </section>
              {['Patient', 'Doctor'].includes(profile.role) && (
                <section className="panel">
                  <div className="panel-heading">
                    <h2>My Google Calendar</h2>
                    <p>Connect your Google account to add your appointments to your personal Calendar. Your clinic's shared Sheet remains managed by the clinic.</p>
                  </div>
                  <div className="profile-form-content">
                    {googleError && <div className="alert error">{googleError}</div>}
                    {googleStatus?.linked ? (
                      <>
                        <p>Connected account: <strong>{googleStatus.google_email}</strong></p>
                        <div className="form-actions">
                          <button
                            className="secondary-btn"
                            type="button"
                            disabled={googleBusy}
                            onClick={disconnectGoogleAccount}
                          >
                            {googleBusy ? 'Disconnecting...' : 'Disconnect Google'}
                          </button>
                        </div>
                      </>
                    ) : (
                      <>
                        {googleStatus?.configured ? (
                          <p className="regional-hint">Connect your Google account to sync your appointments to your calendar.</p>
                        ) : (
                          <div className="alert error">
                            Google account linking is not configured on the backend.
                            {googleStatus?.missing_configuration?.length > 0 && (
                              <ul>{googleStatus.missing_configuration.map((setting) => <li key={setting}><code>{setting}</code></li>)}</ul>
                            )}
                          </div>
                        )}
                        <div className="form-actions">
                          <button
                            className="primary-btn"
                            type="button"
                            disabled={googleBusy || !googleStatus?.configured}
                            onClick={connectGoogleAccount}
                          >
                            {googleBusy ? 'Connecting...' : 'Connect Google Calendar'}
                          </button>
                        </div>
                      </>
                    )}
                  </div>
                </section>
              )}
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
