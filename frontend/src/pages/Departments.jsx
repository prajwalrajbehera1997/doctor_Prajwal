import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

export default function Departments() {
  const { user } = useAuth();
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [formOpen, setFormOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [editing, setEditing] = useState(null);

  useEffect(() => {
    let active = true;
    api.get('/departments')
      .then(({ data }) => {
        if (active) setRows(data);
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Could not load departments');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const saveDepartment = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    const payload = {
      name: values.get('name').trim(),
      description: values.get('description').trim() || null,
    };
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const { data } = editing
        ? await api.put(`/departments/${editing.id}`, payload)
        : await api.post('/departments', payload);
      setRows((current) => editing
        ? current.map((row) => row.id === data.id ? data : row)
        : [...current, data]);
      form.reset();
      setFormOpen(false);
      setSuccess(editing ? 'Department updated successfully.' : 'Department created successfully.');
      setEditing(null);
    } catch (err) {
      const detail = err.response?.data?.detail;
      setError(typeof detail === 'string' ? detail : `Could not ${editing ? 'update' : 'create'} department.`);
    } finally {
      setSaving(false);
    }
  };

  const openCreateForm = () => {
    setError('');
    setSuccess('');
    setEditing(null);
    setFormOpen(true);
  };

  const closeForm = () => {
    setFormOpen(false);
    setEditing(null);
  };

  const editDepartment = (department) => {
    setError('');
    setSuccess('');
    setEditing(department);
    setFormOpen(true);
  };

  return (
    <div>
      <div className="page-heading">
        <div><span className="eyebrow">Clinical services</span><h1>Departments</h1></div>
        {user?.role === 'Admin' && <button className="primary-btn compact" type="button" onClick={() => formOpen ? closeForm() : openCreateForm()}>{formOpen ? 'Cancel' : 'Add department'}</button>}
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      {formOpen && user?.role === 'Admin' && (
        <form className="panel form-panel admin-create-panel" key={editing?.id || 'new'} onSubmit={saveDepartment}>
          <h2>{editing ? 'Edit department' : 'Create department'}</h2>
          <div className="form-grid">
            <label>Department name<input name="name" required maxLength={100} defaultValue={editing?.name || ''} /></label>
            <label className="span-2">Description<textarea name="description" defaultValue={editing?.description || ''} /></label>
          </div>
          <div className="form-actions"><button className="primary-btn" type="submit" disabled={saving}>{saving ? 'Saving...' : editing ? 'Save changes' : 'Create department'}</button></div>
        </form>
      )}
      {loading && <div className="loading">Loading departments...</div>}
      <div className="department-grid">{rows.map((d) => <section className="panel department-card" key={d.id}><div className="department-icon">+</div><h2>{d.name}</h2><p>{d.description || 'Clinic department'}</p><span className="status confirmed">Active</span>{user?.role === 'Admin' && <button className="secondary-btn edit-record-btn" type="button" onClick={() => editDepartment(d)}>Edit</button>}</section>)}</div>
      {!loading && !rows.length && !error && <section className="panel empty">No departments are configured yet</section>}
    </div>
  );
}
