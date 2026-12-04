import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { CountrySelect, getCountryFromPhone, InternationalPhoneInput, setPhoneCountry } from '../components/InternationalFields';
import PasswordInput from '../components/PasswordInput';
import ExportActions from '../components/ExportActions';
import { formatDate } from '../utils/formatting';

export default function Patients() {
  const { user, preferences } = useAuth();
  const canCreatePatients = ['Admin', 'Receptionist', 'Doctor'].includes(user?.role);
  const [rows, setRows] = useState([]);
  const [query, setQuery] = useState('');
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(null);
  const [formCountry, setFormCountry] = useState('');
  const [formPhone, setFormPhone] = useState('');

  useEffect(() => {
    api.get('/patients')
      .then(({ data }) => setRows(data))
      .catch((err) => setError(err.response?.data?.detail || 'Could not load patients.'));
  }, []);

  const savePatient = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const payload = {
      full_name: values.get('full_name').trim(),
      phone: values.get('phone').trim(),
      email: values.get('email').trim() || null,
      date_of_birth: values.get('date_of_birth') || null,
      gender: values.get('gender') || null,
      address: values.get('address').trim() || null,
      city: values.get('city').trim() || null,
      state: values.get('state').trim() || null,
      country: values.get('country').trim() || null,
    };
    if (!editing) payload.password = values.get('password');
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const { data } = editing
        ? await api.put(`/patients/${editing.id}`, payload)
        : await api.post('/patients', payload);
      setRows((current) => editing
        ? current.map((row) => row.id === data.id ? data : row)
        : [...current, data]);
      form.reset();
      setFormOpen(false);
      setSuccess(editing
        ? `Patient ${data.patient_code} updated successfully.`
        : `Patient ${data.patient_code} created successfully. Share the login details securely with the patient.`);
      setEditing(null);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : `Could not ${editing ? 'update' : 'create'} patient.`);
    } finally {
      setSaving(false);
    }
  };

  const openCreateForm = () => {
    setError('');
    setSuccess('');
    setEditing(null);
    setFormCountry('');
    setFormPhone('');
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditing(null);
  };

  const editPatient = (patient) => {
    setError('');
    setSuccess('');
    setEditing(patient);
    setFormCountry(patient.country || getCountryFromPhone(patient.phone));
    setFormPhone(patient.phone || '');
    setFormOpen(true);
  };

  const filtered = rows.filter((r) => `${r.full_name} ${r.patient_code} ${r.phone}`.toLowerCase().includes(query.toLowerCase()));
  const exportRows = filtered.map((row) => ({
    'Patient ID': row.id,
    'Patient code': row.patient_code,
    'Full name': row.full_name,
    'Date of birth': row.date_of_birth ? formatDate(row.date_of_birth, preferences.locale) : '',
    Gender: row.gender || '',
    Country: row.country || '',
    'Phone number': row.phone,
    'Email address': row.email || '',
    Address: row.address || '',
    City: row.city || '',
    'State or province': row.state || '',
  }));
  return (
    <div>
      <div className="page-heading">
        <div><span className="eyebrow">Records</span><h1>Patients</h1></div>
        <div className="page-actions">
          <ExportActions title="Patient records" filename="patient-records" records={exportRows} />
          {canCreatePatients && <button className="primary-btn compact" type="button" onClick={() => formOpen ? closeForm() : openCreateForm()}>{formOpen ? 'Cancel' : 'Add patient'}</button>}
        </div>
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      {formOpen && canCreatePatients && (
        <form className="panel form-panel admin-create-panel" key={editing?.id || 'new'} onSubmit={savePatient}>
          <h2>{editing ? 'Edit patient record' : 'Create patient record'}</h2>
          <div className="form-grid">
            <label>Full name<input name="full_name" required maxLength={150} defaultValue={editing?.full_name || ''} /></label>
            <label>Date of birth<input name="date_of_birth" type="date" defaultValue={editing?.date_of_birth || ''} /></label>
            <label>Gender<select name="gender" defaultValue={editing?.gender || ''}><option value="">Not specified</option><option>Male</option><option>Female</option><option>Other</option></select></label>
            <CountrySelect
              id="patient-country"
              name="country"
              required
              value={formCountry}
              onChange={(country) => {
                setFormPhone((phone) => setPhoneCountry(phone, formCountry, country));
                setFormCountry(country);
              }}
            />
            <InternationalPhoneInput
              name="phone"
              country={formCountry}
              phone={formPhone}
              required
              onChange={setFormPhone}
            />
            <label>Email address<input name="email" type="email" required={!editing} defaultValue={editing?.email || ''} /></label>
            {!editing && <PasswordInput label="Initial password" name="password" required minLength={8} maxLength={72} autoComplete="new-password" />}
            <label className="span-2">Address<textarea name="address" defaultValue={editing?.address || ''} /></label>
            <label>City<input name="city" maxLength={100} autoComplete="address-level2" defaultValue={editing?.city || ''} /></label>
            <label>State or province<input name="state" maxLength={100} autoComplete="address-level1" defaultValue={editing?.state || ''} /></label>
          </div>
          <div className="form-actions"><button className="secondary-btn" type="button" onClick={closeForm} disabled={saving}>Cancel</button><button className="primary-btn" type="submit" disabled={saving}>{saving ? 'Saving...' : editing ? 'Save changes' : 'Create patient'}</button></div>
        </form>
      )}
      <div className="filters"><input aria-label="Search patients" placeholder="Search name, patient ID or phone..." value={query} onChange={(e) => setQuery(e.target.value)} /></div>
      <section className="panel table-wrap">
        <div className="panel-heading patient-list-heading">
          <div>
            <h2>Patient directory</h2>
            <p>Search and manage patient contact records.</p>
          </div>
          <span className="patient-count">{rows.length} {rows.length === 1 ? 'patient' : 'patients'}</span>
        </div>
        <table><thead><tr><th>Patient ID</th><th>Name</th><th>Phone</th><th>Email</th>{user?.role === 'Admin' && <th>Actions</th>}</tr></thead>
          <tbody>
            {filtered.map((r) => <tr key={r.id}><td><strong>{r.patient_code}</strong></td><td>{r.full_name}</td><td>{r.phone}</td><td>{r.email || '—'}</td>{user?.role === 'Admin' && <td><button className="secondary-btn compact" type="button" onClick={() => editPatient(r)}>Edit</button></td>}</tr>)}
            {!filtered.length && <tr><td colSpan={user?.role === 'Admin' ? '5' : '4'} className="empty">{rows.length ? 'No patients match your search' : 'No patients have been added yet'}</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  );
}
