import { useCallback, useEffect, useState } from 'react';
import { BadgeCheck, Building2, Plus, Shield, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { currencyCodes } from '../utils/currencies';

const emptyPlan = {
  name: '',
  description: '',
  price: '0',
  currency: 'INR',
  billing_interval: 'month',
  features: '',
};
const statuses = [
  { value: 'Active', label: 'Active — plan access enabled' },
  { value: 'Past due', label: 'Past due — 2-day renewal grace' },
  { value: 'Inactive', label: 'Inactive — access disabled' },
  { value: 'Expired', label: 'Expired — renewal required' },
  { value: 'Suspended', label: 'Suspended — access paused' },
];

const errorMessage = (error, fallback) => {
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (typeof item === 'string' ? item : item?.msg))
      .filter((message) => typeof message === 'string' && message.length > 0);
    if (messages.length) return messages.join(' ');
  }
  return fallback;
};

const formatPrice = (price, currency, interval) => {
  const amount = new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
    maximumFractionDigits: 2,
  }).format(Number(price));
  return Number(price) === 0 ? 'Free' : `${amount} / ${interval === 'year' ? 'year' : 'month'}`;
};

export default function SuperAdminSubscriptions() {
  const { preferences } = useAuth();
  const preferredCurrency = preferences?.currency || 'USD';
  const [plans, setPlans] = useState([]);
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [savingId, setSavingId] = useState(null);
  const [savingPlan, setSavingPlan] = useState(false);
  const [deletingPlanId, setDeletingPlanId] = useState(null);
  const [editingPlan, setEditingPlan] = useState(null);
  const [planForm, setPlanForm] = useState(emptyPlan);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [planResponse, subscriptionResponse] = await Promise.all([
        api.get(`/super-admin/subscription-plans?currency=${encodeURIComponent(preferredCurrency)}`),
        api.get('/super-admin/subscriptions'),
      ]);
      setPlans(planResponse.data);
      setRows(subscriptionResponse.data);
      setError('');
    } catch (err) {
      setError(errorMessage(err, 'Could not load subscription data.'));
    } finally {
      setLoading(false);
    }
  }, [preferredCurrency]);

  useEffect(() => { loadData(); }, [loadData]);

  const savePlan = async (event) => {
    event.preventDefault();
    const payload = {
      ...planForm,
      name: planForm.name.trim(),
      price: Number(planForm.price),
      features: planForm.features.split('\n').map((feature) => feature.trim()).filter(Boolean),
    };
    setSavingPlan(true);
    setError('');
    setNotice('');
    try {
      if (editingPlan) {
        await api.patch(`/super-admin/subscription-plans/${editingPlan}`, payload);
        setNotice('Plan updated.');
      } else {
        await api.post('/super-admin/subscription-plans', payload);
        setNotice('Plan created.');
      }
      setEditingPlan(null);
      setPlanForm(emptyPlan);
      await loadData();
    } catch (err) {
      setError(errorMessage(err, 'Could not save this plan.'));
    } finally {
      setSavingPlan(false);
    }
  };

  const editPlan = (plan) => {
    setEditingPlan(plan.id);
    setPlanForm({
      name: plan.name,
      description: plan.description || '',
      price: String(plan.price),
      currency: plan.currency,
      billing_interval: plan.billing_interval,
      features: (plan.features || []).join('\n'),
    });
  };

  const togglePlan = async (plan) => {
    setError('');
    setNotice('');
    try {
      await api.patch(`/super-admin/subscription-plans/${plan.id}`, { is_active: !plan.is_active });
      setNotice(`${plan.name} ${plan.is_active ? 'archived' : 'activated'}.`);
      await loadData();
    } catch (err) {
      setError(errorMessage(err, 'Could not update this plan.'));
    }
  };

  const deletePlan = async (plan) => {
    if (!window.confirm(`Permanently delete the ${plan.name} plan? Plans assigned to organizations must be archived instead.`)) return;
    setDeletingPlanId(plan.id);
    setError('');
    setNotice('');
    try {
      await api.delete(`/super-admin/subscription-plans/${plan.id}`);
      if (editingPlan === plan.id) {
        setEditingPlan(null);
        setPlanForm(emptyPlan);
      }
      setNotice(`${plan.name} plan deleted.`);
      await loadData();
    } catch (err) {
      setError(errorMessage(err, 'Could not delete this plan.'));
    } finally {
      setDeletingPlanId(null);
    }
  };

  const saveSubscription = async (event, row) => {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const payload = {
      plan: form.get('plan'),
      status: form.get('status'),
      start_date: form.get('start_date'),
      expiry_date: form.get('expiry_date') || null,
    };
    setSavingId(row.clinic_id);
    setError('');
    setNotice('');
    try {
      await api.put(`/super-admin/subscriptions/${row.clinic_id}`, payload);
      setNotice(`Subscription updated for ${row.clinic_name}.`);
      await loadData();
    } catch (err) {
      setError(errorMessage(err, 'Could not update this subscription.'));
    } finally {
      setSavingId(null);
    }
  };

  const activePlans = plans.filter((plan) => plan.is_active);
  const paidSubscriptions = rows.filter((row) => row.plan !== 'Free' && row.status === 'Active').length;
  const organizationCount = rows.length;

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Plan structure</span><h1>Subscriptions</h1></div>
      </div>
      <p className="super-admin-privacy-note">
        Create the offers clinics and hospitals can choose. Stripe Checkout handles secure recurring payments;
        subscriptions are updated from verified Stripe webhooks. Plan cards use your selected currency; the create and edit fields retain each plan's configured price and currency.
      </p>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}

      <div className="subscription-summary">
        <article className="panel subscription-summary-card">
          <span className="subscription-summary-icon"><Shield size={20} /></span>
          <div><small>Available plans</small><strong>{activePlans.length}</strong></div>
        </article>
        <article className="panel subscription-summary-card">
          <span className="subscription-summary-icon"><BadgeCheck size={20} /></span>
          <div><small>Active paid accounts</small><strong>{paidSubscriptions}</strong></div>
        </article>
        <article className="panel subscription-summary-card">
          <span className="subscription-summary-icon"><Building2 size={20} /></span>
          <div><small>Organizations</small><strong>{organizationCount}</strong></div>
        </article>
      </div>

      <section className="panel subscription-plan-manager">
        <div className="panel-heading">
          <div><h2>{editingPlan ? 'Edit plan' : 'Create a plan'}</h2><p>Set the price, billing cycle, and included features.</p></div>
        </div>
        <form className="subscription-plan-form" onSubmit={savePlan}>
          <label>Plan name<input required minLength="2" maxLength="30" pattern="^\S(?:.*\S)?$" title="Remove spaces from the beginning or end of the plan name." value={planForm.name} onChange={(event) => setPlanForm({ ...planForm, name: event.target.value })} /></label>
          <label>Description<input maxLength="500" value={planForm.description} onChange={(event) => setPlanForm({ ...planForm, description: event.target.value })} /></label>
          <label>Price<input required type="number" min="0" max="99999999.99" step="0.01" value={planForm.price} onChange={(event) => setPlanForm({ ...planForm, price: event.target.value })} /></label>
          <label>Currency<select required value={planForm.currency} onChange={(event) => setPlanForm({ ...planForm, currency: event.target.value })}>{currencyCodes.map((currency) => <option key={currency} value={currency}>{currency}</option>)}</select></label>
          <label>Billing cycle<select value={planForm.billing_interval} onChange={(event) => setPlanForm({ ...planForm, billing_interval: event.target.value })}><option value="month">Monthly</option><option value="year">Yearly</option></select></label>
          <label className="subscription-features-field">Included features<textarea rows="3" maxLength="1000" placeholder={'One feature per line'} value={planForm.features} onChange={(event) => setPlanForm({ ...planForm, features: event.target.value })} /></label>
          <div className="subscription-plan-form-actions">
            {editingPlan && <button className="secondary-btn" type="button" onClick={() => { setEditingPlan(null); setPlanForm(emptyPlan); }}>Cancel edit</button>}
            <button className="primary-btn" type="submit" disabled={savingPlan}>
              <Plus size={16} /> {savingPlan ? 'Saving...' : editingPlan ? 'Save changes' : 'Create plan'}
            </button>
          </div>
        </form>
        <div className="subscription-plan-grid">
          {plans.map((plan) => (
            <article key={plan.id} className={`subscription-plan-card ${!plan.is_active ? 'archived' : ''}`}>
              <div className="subscription-plan-card-heading">
                <div><span className={`status ${plan.is_active ? 'confirmed' : ''}`}>{plan.is_active ? 'Available' : 'Archived'}</span><h3>{plan.name}</h3></div>
                <strong>{formatPrice(plan.local_price ?? plan.price, plan.local_currency ?? plan.currency, plan.billing_interval)}</strong>
              </div>
              <p>{plan.description || 'No description provided.'}</p>
              <ul>{(plan.features || []).map((feature, index) => <li key={`${plan.id}-${index}`}>{feature}</li>)}</ul>
              <div className="subscription-plan-actions">
                <button className="secondary-btn" type="button" onClick={() => editPlan(plan)}>Edit</button>
                {plan.name !== 'Free' && <button className="secondary-btn" type="button" onClick={() => togglePlan(plan)}>{plan.is_active ? 'Archive' : 'Activate'}</button>}
                {plan.name !== 'Free' && (
                  <button
                    className="secondary-btn subscription-plan-delete"
                    type="button"
                    disabled={deletingPlanId === plan.id}
                    onClick={() => deletePlan(plan)}
                  >
                    <Trash2 size={14} /> {deletingPlanId === plan.id ? 'Deleting...' : 'Delete'}
                  </button>
                )}
              </div>
            </article>
          ))}
          {!loading && plans.length === 0 && <p className="empty">Create a plan to offer it to clinics and hospitals.</p>}
        </div>
      </section>

      <section className="panel super-admin-table-panel subscription-account-panel">
        <div className="panel-heading"><div><h2>Clinic and hospital subscriptions</h2><p>Review and update an organization's plan or subscription dates.</p></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Organization</th><th>Plan</th><th>Status</th><th>Start date</th><th>Expiry date</th><th>Save</th></tr></thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.clinic_id}>
                  <td><strong>{row.clinic_name}</strong><small className="subscription-org-type">{row.clinic_type || 'Clinic'}</small></td>
                  <td colSpan="5">
                    <form className="subscription-row-form" onSubmit={(event) => saveSubscription(event, row)}>
                      <select name="plan" defaultValue={row.plan}>
                        {plans.filter((plan) => plan.is_active || plan.name === row.plan).map((plan) => <option key={plan.id}>{plan.name}</option>)}
                      </select>
                      <select name="status" defaultValue={row.status}>
                        {statuses.map((status) => <option key={status.value} value={status.value}>{status.label}</option>)}
                      </select>
                      <input name="start_date" aria-label="Start date" type="date" required defaultValue={String(row.start_date).slice(0, 10)} />
                      <input name="expiry_date" aria-label="Expiry date" type="date" defaultValue={row.expiry_date ? String(row.expiry_date).slice(0, 10) : ''} />
                      <button className="primary-btn compact" type="submit" disabled={savingId === row.clinic_id}>
                        {savingId === row.clinic_id ? 'Saving...' : 'Save'}
                      </button>
                    </form>
                  </td>
                </tr>
              ))}
              {!loading && !rows.length && <tr><td colSpan="6" className="empty">No subscriptions available.</td></tr>}
              {loading && <tr><td colSpan="6" className="empty">Loading subscriptions...</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
