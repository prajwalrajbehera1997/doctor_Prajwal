import { useCallback, useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { api } from '../services/api';
import {
  CountrySelect,
  getCountryFromPhone,
  InternationalPhoneInput,
  setPhoneCountry,
} from '../components/InternationalFields';

const initialForm = {
  name: '', clinic_type: 'Clinic', logo_url: '', email: '', phone: '',
  address: '', city: '', state: '', country: '', postal_code: '',
  registration_number: '', administrator_name: '', administrator_email: '',
  administrator_phone: '',
};

const fields = [
  ['name', 'Clinic or hospital name', true],
  ['email', 'Organization email', true, 'email'],
  ['phone', 'Phone number', true],
  ['registration_number', 'Registration number', true],
  ['logo_url', 'Logo URL', false, 'url'],
  ['address', 'Address', true],
  ['city', 'City', true],
  ['state', 'State / province', true],
  ['country', 'Country', true],
  ['postal_code', 'Postal code', false],
];

export default function SuperAdminClinics() {
  const { pathname } = useLocation();
  const isHospital = pathname.endsWith('/hospitals');
  const clinicType = isHospital ? 'Hospital' : 'Clinic';
  const [rows, setRows] = useState([]);
  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [details, setDetails] = useState(null);
  const [accountFormType, setAccountFormType] = useState('');
  const [accountDepartments, setAccountDepartments] = useState([]);
  const [accountCountry, setAccountCountry] = useState('');
  const [accountPhone, setAccountPhone] = useState('');
  const [savingAccount, setSavingAccount] = useState(false);
  const [logoPreview, setLogoPreview] = useState('');
  const [registrationNumber, setRegistrationNumber] = useState('');
  const [formCountry, setFormCountry] = useState('');
  const [organizationPhone, setOrganizationPhone] = useState('');
  const [administratorPhone, setAdministratorPhone] = useState('');

  const loadClinics = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/super-admin/clinics', {
        params: { q: query || undefined, status: statusFilter || undefined, clinic_type: clinicType },
      });
      setRows(data);
      setError('');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load clinics.');
    } finally {
      setLoading(false);
    }
  }, [clinicType, query, statusFilter]);

  useEffect(() => { loadClinics(); }, [loadClinics]);

  const openForm = async (clinic = null) => {
    const country = clinic?.country || getCountryFromPhone(clinic?.phone);
    setEditing(clinic);
    setLogoPreview(clinic?.logo_url || '');
    setRegistrationNumber(clinic?.registration_number || '');
    setFormCountry(country);
    setOrganizationPhone(setPhoneCountry(clinic?.phone || '', country, country));
    setAdministratorPhone(setPhoneCountry(clinic?.administrator_phone || '', country, country));
    setFormOpen(true);
    setError('');
    setNotice('');
    if (!clinic) {
      try {
        const { data } = await api.get('/super-admin/clinics/next-registration-number', {
          params: { clinic_type: clinicType },
        });
        setRegistrationNumber(data.registration_number);
      } catch (err) {
        setError(err.response?.data?.detail || 'Could not load the next registration number.');
      }
    }
  };

  const saveClinic = async (event) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const values = Object.fromEntries(formData.entries());
    const logoFile = values.logo_file;
    delete values.logo_file;
    ['logo_url', 'postal_code'].forEach((key) => {
      if (!values[key]) values[key] = null;
    });
    setSaving(true);
    setError('');
    setNotice('');
    try {
      if (logoFile && typeof logoFile !== 'string' && logoFile.size > 0) {
        const upload = new FormData();
        upload.append('file', logoFile);
        const { data } = await api.post('/super-admin/clinics/logo', upload);
        values.logo_url = new URL(data.logo_url, api.defaults.baseURL).toString();
      }
      if (editing) {
        delete values.registration_number;
        await api.patch(`/super-admin/clinics/${editing.id}`, values);
        setNotice('Clinic information updated.');
      } else {
        await api.post('/super-admin/clinics', values);
        setNotice(`${isHospital ? 'Hospital' : 'Clinic'} created.`);
      }
      setFormOpen(false);
      setEditing(null);
      setLogoPreview('');
      await loadClinics();
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : 'Could not save this clinic.');
    } finally {
      setSaving(false);
    }
  };

  const changeStatus = async (clinic, status) => {
    setError('');
    setNotice('');
    try {
      await api.patch(`/super-admin/clinics/${clinic.id}/status`, { status });
      setNotice(`${clinic.name} is now ${status.toLowerCase()}.`);
      await loadClinics();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update clinic status.');
    }
  };

  const viewDetails = async (clinic) => {
    setError('');
    try {
      const { data } = await api.get(`/super-admin/clinics/${clinic.id}`);
      setDetails(data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not load clinic details.');
    }
  };

  const openAccountForm = async (type) => {
    setError('');
    setAccountFormType(type);
    setAccountCountry(details?.country || '');
    setAccountPhone('');
    if (type === 'Doctor' && details?.id) {
      try {
        const { data } = await api.get(`/super-admin/clinics/${details.id}/departments`);
        setAccountDepartments(data);
      } catch (err) {
        setError(err.response?.data?.detail || 'Could not load clinic departments.');
        setAccountFormType('');
      }
    }
  };

  const createClinicAccount = async (event) => {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const values = Object.fromEntries(formData.entries());
    const endpoint = accountFormType === 'Doctor' ? 'doctors' : 'patients';
    const payload = {
      ...values,
      country: accountCountry,
      phone: accountPhone || null,
    };
    if (accountFormType === 'Doctor') {
      payload.department_id = Number(values.department_id);
      payload.consultation_fee = Number(values.consultation_fee || 0);
      payload.consultation_fee_currency = values.consultation_fee_currency;
      payload.gender = values.gender || null;
      payload.specialization = values.specialization || null;
      payload.qualification = values.qualification || null;
      payload.address = values.address || null;
    } else {
      payload.date_of_birth = values.date_of_birth || null;
      payload.gender = values.gender || null;
      payload.address = values.address || null;
    }
    setSavingAccount(true);
    setError('');
    setNotice('');
    try {
      await api.post(`/super-admin/clinics/${details.id}/${endpoint}`, payload);
      setNotice(`${accountFormType} account and profile created for ${details.name}.`);
      setAccountFormType('');
    } catch (err) {
      setError(err.response?.data?.detail || `Could not create ${accountFormType.toLowerCase()} account.`);
    } finally {
      setSavingAccount(false);
    }
  };

  const deleteClinic = async (clinic) => {
    if (!window.confirm(
      `Permanently delete ${clinic.name} and all linked accounts, appointments, and clinical records? This cannot be undone.`
    )) return;
    setError('');
    try {
      await api.delete(`/super-admin/clinics/${clinic.id}`);
      setNotice(`${clinic.name} was deleted.`);
      await loadClinics();
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not delete this clinic.');
    }
  };

  useEffect(() => () => {
    if (logoPreview.startsWith('blob:')) URL.revokeObjectURL(logoPreview);
  }, [logoPreview]);

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Organizations</span><h1>Manage {isHospital ? 'Hospitals' : 'Clinics'}</h1></div>
        <button className="primary-btn" type="button" onClick={() => openForm()}>Add {isHospital ? 'hospital' : 'clinic'}</button>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      <form className="super-admin-filters panel" onSubmit={(event) => { event.preventDefault(); loadClinics(); }}>
        <label>Search<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Name, city, email, registration" /></label>
        <label>Status
          <select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
            <option value="">All statuses</option>
            <option>Active</option><option>Inactive</option><option>Suspended</option>
          </select>
        </label>
        <button className="secondary-btn" type="submit">Search</button>
      </form>
      <section className="panel super-admin-table-panel">
        <div className="table-wrap">
          <table>
            <thead>
              <tr><th>Name</th><th>Registration</th><th>City / Country</th><th>Administrator</th><th>Status</th><th>Registered</th><th>Actions</th></tr>
            </thead>
            <tbody>
              {rows.map((clinic) => (
                <tr key={clinic.id}>
                  <td><strong>{clinic.name}</strong><small className="table-subtext">{clinic.clinic_type}</small></td>
                  <td>{clinic.registration_number || '—'}</td>
                  <td>{[clinic.city, clinic.country].filter(Boolean).join(', ') || '—'}</td>
                  <td>{clinic.administrator_name || clinic.administrator_email || '—'}</td>
                  <td>
                    <select
                      aria-label={`Set ${clinic.name} status`}
                      value={clinic.status}
                      onChange={(event) => changeStatus(clinic, event.target.value)}
                    >
                      <option>Active</option><option>Inactive</option><option>Suspended</option>
                    </select>
                  </td>
                  <td>{clinic.created_at ? new Date(clinic.created_at).toLocaleDateString() : '—'}</td>
                  <td className="super-admin-actions">
                    <button className="secondary-btn compact" type="button" onClick={() => viewDetails(clinic)}>View</button>
                    <button className="secondary-btn compact" type="button" onClick={() => openForm(clinic)}>Edit</button>
                    <button className="secondary-btn compact danger-btn" type="button" onClick={() => deleteClinic(clinic)}>Delete</button>
                  </td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="7" className="empty">No {isHospital ? 'hospitals' : 'clinics'} found.</td></tr>}
              {loading && <tr><td colSpan="7" className="empty">Loading organizations...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>

      {formOpen && (
        <div className="super-admin-modal-backdrop" role="presentation">
          <form className="super-admin-modal panel" onSubmit={saveClinic}>
            <div className="panel-heading super-admin-modal-heading">
              <h2>{editing ? 'Edit organization' : `Add ${isHospital ? 'hospital' : 'clinic'}`}</h2>
              <button type="button" className="secondary-btn compact" onClick={() => { setFormOpen(false); setLogoPreview(''); }}>Close</button>
            </div>
            <div className="super-admin-form-grid">
              <input type="hidden" name="logo_url" value={editing?.logo_url || ''} readOnly />
              {!editing && <input type="hidden" name="clinic_type" value={clinicType} readOnly />}
              {fields.map(([name, label, required, type]) => {
                if (name === 'logo_url') return null;
                if (name === 'phone') {
                  return (
                    <InternationalPhoneInput
                      key={name}
                      name={name}
                      country={formCountry}
                      phone={organizationPhone}
                      required={required}
                      onChange={setOrganizationPhone}
                    />
                  );
                }
                if (name === 'country') {
                  return (
                    <CountrySelect
                      key={name}
                      id="organization-country"
                      name={name}
                      required={required}
                      value={formCountry}
                      onChange={(country) => {
                        setOrganizationPhone((phone) => setPhoneCountry(phone, formCountry, country));
                        setAdministratorPhone((phone) => setPhoneCountry(phone, formCountry, country));
                        setFormCountry(country);
                      }}
                    />
                  );
                }
                return (
                  <label key={name} className={name === 'address' ? 'form-grid-wide' : ''}>
                    {label}
                    <input
                      name={name}
                      type={type || 'text'}
                      required={name === 'registration_number' ? false : required}
                      readOnly={name === 'registration_number'}
                      placeholder={name === 'registration_number'
                        ? `Assigned automatically (e.g. REGD-${isHospital ? 'H' : 'C'}-1001)`
                        : undefined}
                      maxLength={name === 'address' ? undefined : 500}
                      value={name === 'registration_number' ? registrationNumber : undefined}
                      defaultValue={name === 'registration_number' ? undefined : editing?.[name] || ''}
                    />
                  </label>
                );
              })}
              <label className="form-grid-wide">
                Organization logo
                <input
                  name="logo_file"
                  type="file"
                  accept="image/png,image/jpeg,image/gif,image/webp"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file && file.size > 5 * 1024 * 1024) {
                      setError('Logo image must be 5 MB or smaller.');
                      event.target.value = '';
                      return;
                    }
                    setError('');
                    setLogoPreview(file ? URL.createObjectURL(file) : editing?.logo_url || '');
                  }}
                />
                {logoPreview && <img className="super-admin-clinic-logo" src={logoPreview} alt="Organization logo preview" />}
              </label>
              {!editing && (
                <>
                  <div className="form-grid-wide super-admin-form-divider">Clinic administrator</div>
                  <label>Administrator name<input name="administrator_name" required minLength="2" maxLength="150" /></label>
                  <label>Administrator email<input name="administrator_email" type="email" required /></label>
                  <InternationalPhoneInput
                    name="administrator_phone"
                    label="Administrator phone"
                    country={formCountry}
                    phone={administratorPhone}
                    required
                    onChange={setAdministratorPhone}
                  />
                </>
              )}
            </div>
            <button className="primary-btn" type="submit" disabled={saving}>
              {saving ? 'Saving...' : editing ? 'Save changes' : `Create ${isHospital ? 'hospital' : 'clinic'}`}
            </button>
          </form>
        </div>
      )}

      {details && !accountFormType && (
        <div className="super-admin-modal-backdrop" role="presentation">
          <section className="super-admin-modal panel">
            <div className="panel-heading super-admin-modal-heading">
              <h2>{details.name}</h2>
              <button type="button" className="secondary-btn compact" onClick={() => setDetails(null)}>Close</button>
            </div>
            {details.logo_url && <img className="super-admin-clinic-logo" src={details.logo_url} alt={`${details.name} logo`} />}
            <dl className="super-admin-details">
              {[
                ['Type', details.clinic_type], ['Status', details.status],
                ['Email', details.email], ['Phone', details.phone],
                ['Address', [details.address, details.city, details.state, details.country, details.postal_code].filter(Boolean).join(', ')],
                ['Registration number', details.registration_number],
                ['Administrator', details.administrator_name],
                ['Administrator email', details.administrator_email],
                ['Registered', details.created_at ? new Date(details.created_at).toLocaleString() : '—'],
                ['Doctors', details.statistics?.doctors], ['Patients', details.statistics?.patients],
                ['Appointments', details.statistics?.appointments],
              ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value || '—'}</dd></div>)}
            </dl>
            <div className="form-actions">
              <button className="secondary-btn" type="button" disabled={details.status !== 'Active'} onClick={() => openAccountForm('Patient')}>Create patient account</button>
              <button className="secondary-btn" type="button" disabled={details.status !== 'Active'} onClick={() => openAccountForm('Doctor')}>Create doctor account</button>
            </div>
          </section>
        </div>
      )}
      {details && accountFormType && (
        <div className="super-admin-modal-backdrop" role="presentation">
          <form className="super-admin-modal panel" onSubmit={createClinicAccount}>
            <div className="panel-heading super-admin-modal-heading">
              <h2>Create {accountFormType.toLowerCase()} account for {details.name}</h2>
              <button type="button" className="secondary-btn compact" disabled={savingAccount} onClick={() => setAccountFormType('')}>Close</button>
            </div>
            <div className="super-admin-form-grid">
              <label>Full name<input name="full_name" required minLength="2" maxLength="150" /></label>
              <label>Email address<input name="email" type="email" required /></label>
              <label>Initial password<input name="password" type="password" required minLength="8" maxLength="72" autoComplete="new-password" /></label>
              <InternationalPhoneInput
                name="phone"
                country={accountCountry}
                phone={accountPhone}
                required={accountFormType === 'Patient'}
                onChange={setAccountPhone}
              />
              {accountFormType === 'Doctor' && (
                <>
                  <label>Department<select name="department_id" required defaultValue=""><option value="" disabled>Select a department</option>{accountDepartments.map((department) => <option key={department.id} value={department.id}>{department.name}</option>)}</select></label>
                  <label>Registration number<input name="registration_number" required maxLength="50" /></label>
                  <label>Specialization<input name="specialization" maxLength="100" /></label>
                  <label>Qualification<input name="qualification" maxLength="255" /></label>
                  <label>Consultation fee<input name="consultation_fee" type="number" min="0" step="0.01" defaultValue="0" required /></label>
                  <label>Fee currency<select name="consultation_fee_currency" defaultValue="INR">{['INR', 'USD', 'EUR', 'GBP', 'CAD', 'AUD'].map((currency) => <option key={currency}>{currency}</option>)}</select></label>
                  <label>City<input name="city" required maxLength="100" /></label>
                  <label>State or province<input name="state" required maxLength="100" /></label>
                  <label>Country<input value={accountCountry} onChange={(event) => setAccountCountry(event.target.value)} required maxLength="100" /></label>
                  <label className="form-grid-wide">Practice address<textarea name="address" /></label>
                </>
              )}
              {accountFormType === 'Patient' && (
                <>
                  <label>Date of birth<input name="date_of_birth" type="date" /></label>
                  <label>Gender<select name="gender" defaultValue=""><option value="">Not specified</option><option>Female</option><option>Male</option><option>Other</option></select></label>
                  <label>Country<input value={accountCountry} onChange={(event) => setAccountCountry(event.target.value)} required maxLength="100" /></label>
                  <label className="form-grid-wide">Address<textarea name="address" /></label>
                </>
              )}
            </div>
            <div className="form-actions">
              <button className="secondary-btn" type="button" disabled={savingAccount} onClick={() => setAccountFormType('')}>Cancel</button>
              <button className="primary-btn" type="submit" disabled={savingAccount || (accountFormType === 'Doctor' && accountDepartments.length === 0)}>
                {savingAccount ? 'Creating...' : `Create ${accountFormType.toLowerCase()} account`}
              </button>
            </div>
          </form>
        </div>
      )}
    </>
  );
}
