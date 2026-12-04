import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import PasswordInput from '../components/PasswordInput';
import WeeklyScheduleEditor from '../components/WeeklyScheduleEditor';
import { currencyCodes, formatCurrency } from '../utils/currencies';
import { CountrySelect, getCountryFromPhone, InternationalPhoneInput, setPhoneCountry } from '../components/InternationalFields';
import ExportActions from '../components/ExportActions';

export default function Doctors() {
  const { user, preferences } = useAuth();
  const canCreateDoctors = ['Admin', 'Receptionist'].includes(user?.role);
  const [rows, setRows] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(null);
  const [scheduleDoctor, setScheduleDoctor] = useState(null);
  const [formCountry, setFormCountry] = useState('');
  const [formPhone, setFormPhone] = useState('');

  useEffect(() => {
    let active = true;
    Promise.all([api.get('/doctors'), api.get('/departments')])
      .then(([doctorsResponse, departmentsResponse]) => {
        if (active) {
          setRows(doctorsResponse.data);
          setDepartments(departmentsResponse.data);
        }
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Could not load doctors and departments.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const saveDoctor = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const payload = {
      full_name: values.get('full_name').trim(),
      email: values.get('email').trim(),
      phone: values.get('phone').trim() || null,
      department_id: Number(values.get('department_id')),
      registration_number: values.get('registration_number').trim(),
      gender: values.get('gender') || null,
      specialization: values.get('specialization').trim() || null,
      qualification: values.get('qualification').trim() || null,
      bio: values.get('bio').trim() || null,
      address: values.get('address').trim() || null,
      city: values.get('city').trim(),
      state: values.get('state').trim(),
      country: values.get('country').trim(),
      consultation_fee: Number(values.get('consultation_fee') || 0),
      consultation_fee_currency: values.get('consultation_fee_currency'),
    };
    const password = values.get('password');
    if (password) payload.password = password;
    if (editing) payload.is_available = values.get('is_available') === 'true';
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const { data } = editing
        ? await api.put(`/doctors/${editing.id}`, payload)
        : await api.post('/doctors', { ...payload, password });
      setRows((current) => editing
        ? current.map((row) => row.id === data.id ? data : row)
        : [...current, data]);
      form.reset();
      setFormOpen(false);
      setSuccess(editing ? 'Doctor profile updated successfully.' : 'Doctor account and profile created successfully.');
      setEditing(null);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : `Could not ${editing ? 'update' : 'create'} doctor.`);
    } finally {
      setSaving(false);
    }
  };

  const openCreateForm = () => {
    setError('');
    setSuccess('');
    setScheduleDoctor(null);
    setEditing(null);
    setFormCountry('');
    setFormPhone('');
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditing(null);
  };

  const editDoctor = (doctor) => {
    setError('');
    setSuccess('');
    setScheduleDoctor(null);
    setEditing(doctor);
    setFormCountry(doctor.country || getCountryFromPhone(doctor.phone));
    setFormPhone(doctor.phone || '');
    setFormOpen(true);
  };

  const closeScheduleEditor = () => {
    setScheduleDoctor(null);
  };

  const exportRows = rows.map((row) => ({
    'Doctor ID': row.id,
    'Full name': row.full_name,
    'Registration number': row.registration_number,
    Gender: row.gender || '',
    Department: departments.find((department) => department.id === row.department_id)?.name || row.department_id,
    Specialization: row.specialization || '',
    Qualification: row.qualification || '',
    'Professional bio': row.bio || '',
    'Consultation fee': row.consultation_fee,
    Currency: row.consultation_fee_currency,
    Available: row.is_available,
    'Email address': row.email,
    'Phone number': row.phone || '',
    Address: row.address || '',
    City: row.city || '',
    'State or province': row.state || '',
    Country: row.country || '',
  }));

  const openScheduleEditor = (doctor) => {
    setError('');
    setSuccess('');
    setFormOpen(false);
    setEditing(null);
    setScheduleDoctor(doctor);
  };

  return (
    <div>
      <div className="page-heading">
        <div><span className="eyebrow">Clinical team</span><h1>Doctors</h1></div>
        <div className="page-actions">
          {['Admin', 'Receptionist'].includes(user?.role) && (
            <ExportActions title="Doctor records" filename="doctor-records" records={exportRows} />
          )}
          {canCreateDoctors && <button className="primary-btn compact" type="button" onClick={() => formOpen ? closeForm() : openCreateForm()}>{formOpen ? 'Cancel' : 'Add doctor'}</button>}
        </div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      {formOpen && canCreateDoctors && (
        <form className="panel form-panel admin-create-panel" key={editing?.id || 'new'} onSubmit={saveDoctor}>
          <h2>{editing ? 'Edit doctor account' : 'Create doctor account'}</h2>
          <div className="form-grid">
            <h3 className="form-section-title">Professional details</h3>
            <label>Full name<input name="full_name" required maxLength={150} defaultValue={editing?.full_name || ''} /></label>
            <label>Department<select name="department_id" required defaultValue={editing?.department_id ?? ''}><option value="" disabled>Select a department</option>{departments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></label>
            <label>Registration number<input name="registration_number" required maxLength={50} defaultValue={editing?.registration_number || ''} /></label>
            <label>Doctor gender<select name="gender" defaultValue={editing?.gender || ''}><option value="">Not specified</option><option>Male</option><option>Female</option><option>Other</option></select></label>
            <label>Specialization<input name="specialization" maxLength={100} defaultValue={editing?.specialization || ''} /></label>
            <label>Qualification<input name="qualification" maxLength={255} defaultValue={editing?.qualification || ''} /></label>
            <label className="span-2">Professional bio<textarea name="bio" maxLength={5000} defaultValue={editing?.bio || ''} /></label>
            <label>Consultation fee<input name="consultation_fee" type="number" min="0" step="0.01" defaultValue={editing?.consultation_fee ?? 0} required /></label>
            <label>Fee currency<select name="consultation_fee_currency" defaultValue={editing?.consultation_fee_currency || 'INR'}>{currencyCodes.map((code) => <option key={code} value={code}>{code}</option>)}</select></label>
            {editing && <label>Availability<select name="is_available" defaultValue={String(editing.is_available)}><option value="true">Available</option><option value="false">Unavailable</option></select></label>}
            <h3 className="form-section-title">Contact and account access</h3>
            <CountrySelect
              id="doctor-country"
              name="country"
              required
              value={formCountry}
              onChange={(country) => {
                setFormPhone((phone) => setPhoneCountry(phone, formCountry, country));
                setFormCountry(country);
              }}
            />
            <InternationalPhoneInput name="phone" country={formCountry} phone={formPhone} onChange={setFormPhone} />
            <label>Email address<input name="email" type="email" required defaultValue={editing?.email || ''} /></label>
            <PasswordInput label={editing ? 'New password (optional)' : 'Initial password'} name="password" required={!editing} minLength={8} autoComplete="new-password" />
            <h3 className="form-section-title">Practice address</h3>
            <label className="span-2">Address<textarea name="address" defaultValue={editing?.address || ''} /></label>
            <label>City<input name="city" required maxLength={100} autoComplete="address-level2" defaultValue={editing?.city || ''} /></label>
            <label>State or province<input name="state" required maxLength={100} autoComplete="address-level1" defaultValue={editing?.state || ''} /></label>
          </div>
          {departments.length === 0 && <p className="patient-form-hint">Create a department before adding a doctor.</p>}
          <div className="form-actions"><button className="secondary-btn" type="button" onClick={closeForm} disabled={saving}>Cancel</button><button className="primary-btn" type="submit" disabled={saving || departments.length === 0}>{saving ? 'Saving...' : editing ? 'Save changes' : 'Create doctor'}</button></div>
        </form>
      )}
      {scheduleDoctor && user?.role === 'Admin' && (
        <WeeklyScheduleEditor
          key={scheduleDoctor.id}
          endpoint={`/doctors/${scheduleDoctor.id}/schedules`}
          title={`Weekly schedule for ${scheduleDoctor.full_name} (${scheduleDoctor.registration_number})`}
          description="Set the days and hours this doctor accepts appointments."
          onClose={closeScheduleEditor}
        />
      )}
      {loading && <div className="loading">Loading doctors...</div>}
      <section className="panel table-wrap">
        <table><thead><tr><th>Name</th><th>Registration</th><th>Gender</th><th>Specialization</th><th>Bio</th><th>Location</th><th>Fee</th><th>Status</th>{user?.role === 'Admin' && <th>Actions</th>}</tr></thead>
          <tbody>
            {rows.map((r) => <tr key={r.id}><td><strong>{r.full_name}</strong></td><td>{r.registration_number}</td><td>{r.gender || 'Not specified'}</td><td>{r.specialization || '—'}</td><td>{r.bio || '—'}</td><td>{[r.address, r.city, r.state, r.country].filter(Boolean).join(', ') || '—'}</td><td>{formatCurrency(r.consultation_fee, r.consultation_fee_currency, preferences.locale)}</td><td><span className={`status ${r.is_available ? 'confirmed' : 'cancelled'}`}>{r.is_available ? 'Available' : 'Unavailable'}</span></td>{user?.role === 'Admin' && <td className="actions"><button className="secondary-btn compact" type="button" onClick={() => editDoctor(r)}>Edit</button><button className="secondary-btn compact" type="button" onClick={() => openScheduleEditor(r)}>Set hours</button></td>}</tr>)}
            {!loading && !rows.length && !error && <tr><td colSpan={user?.role === 'Admin' ? '9' : '8'} className="empty">No doctors are registered yet</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
