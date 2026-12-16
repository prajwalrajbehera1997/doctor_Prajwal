import { useCallback, useEffect, useState } from 'react';
import { BadgeCheck, Building2, Check, ChevronLeft, ChevronRight, CreditCard, RefreshCw, ShieldCheck, X } from 'lucide-react';
import { useSearchParams } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import InvoiceDownloadButton from '../components/InvoiceDownloadButton';
import { invoiceStatusDetails, subscriptionStatusLabel } from '../utils/subscriptionInvoices';

const invoicePageSize = 50;

const formatPrice = (price, currency, interval) => {
  const amount = new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency,
  }).format(Number(price));
  return Number(price) === 0 ? 'Free' : `${amount} / ${interval === 'year' ? 'year' : 'month'}`;
};

const formatCurrency = (amount, currency) => new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency,
}).format(Number(amount));

const formatInvoiceCurrency = (amount, currency, fallback = '—') => (
  amount == null ? fallback : formatCurrency(amount, currency)
);

const displayDate = (value) => value
  ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(`${value}T00:00:00`))
  : 'No expiry';

const displayInvoiceDate = (value) => value
  ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(value))
  : '—';

const graceDeadline = (expiryDate) => {
  if (!expiryDate) return null;
  const date = new Date(`${expiryDate}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 2);
  return displayDate(date.toISOString().slice(0, 10));
};

const wait = (milliseconds) => new Promise((resolve) => window.setTimeout(resolve, milliseconds));

export default function ClinicSubscription() {
  const [searchParams] = useSearchParams();
  const { preferences } = useAuth();
  const [billing, setBilling] = useState(null);
  const [loading, setLoading] = useState(true);
  const [submittingPlan, setSubmittingPlan] = useState(null);
  const [demoPlan, setDemoPlan] = useState(null);
  const [portalLoading, setPortalLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [invoiceHistory, setInvoiceHistory] = useState(null);
  const [invoicePage, setInvoicePage] = useState(1);
  const [invoiceLoading, setInvoiceLoading] = useState(true);
  const [invoiceError, setInvoiceError] = useState('');
  const billingResult = searchParams.get('billing');
  const checkoutPlanId = Number(searchParams.get('plan_id'));
  const preferredCurrency = preferences?.currency || '';

  const loadInvoices = useCallback(async () => {
    setInvoiceLoading(true);
    try {
      const { data } = await api.get(`/subscription/payments?page=${invoicePage}&page_size=${invoicePageSize}`);
      setInvoiceHistory(data);
      setInvoiceError('');
    } catch (err) {
      setInvoiceError(err.response?.data?.detail || 'Could not load subscription invoices.');
    } finally {
      setInvoiceLoading(false);
    }
  }, [invoicePage]);

  useEffect(() => { loadInvoices(); }, [loadInvoices, billingResult]);

  useEffect(() => {
    let cancelled = false;
    const refresh = async () => {
      try {
        setLoading(true);
        const subscriptionUrl = `/subscription?currency=${encodeURIComponent(preferredCurrency)}`;
        const firstResponse = await api.get(subscriptionUrl);
        if (cancelled) return;
        setBilling(firstResponse.data);
        setError('');
        if (billingResult === 'success') {
          if (firstResponse.data.subscription.plan.id === checkoutPlanId) {
            setNotice('Your subscription is active. Thank you!');
            return;
          }
          setNotice('Payment completed. Confirming your subscription with Stripe...');
          let activated = false;
          for (let attempt = 0; attempt < 6; attempt += 1) {
            await wait(2000);
            if (cancelled) return;
            const { data } = await api.get(subscriptionUrl);
            if (cancelled) return;
            setBilling(data);
            if (data.subscription.plan.id === checkoutPlanId) {
              activated = true;
              break;
            }
          }
          setNotice(activated
            ? 'Your subscription is active. Thank you!'
            : 'Stripe is still confirming your payment. Refresh this page shortly to see the updated plan.');
        } else if (billingResult === 'cancelled') {
          setNotice('Checkout was cancelled. No payment was taken.');
        }
      } catch (err) {
        if (!cancelled) setError(err.response?.data?.detail || 'Could not load subscription details.');
      } finally {
        if (!cancelled) setLoading(false);
      }
    };
    refresh();
    return () => { cancelled = true; };
  }, [billingResult, checkoutPlanId, preferredCurrency]);

  const startCheckout = async (plan) => {
    setSubmittingPlan(plan.id);
    setError('');
    setNotice('');
    try {
      const { data } = await api.post('/subscription/checkout', {
        plan_id: plan.id,
        preferred_currency: preferredCurrency || null,
      });
      window.location.assign(data.checkout_url);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not start secure checkout.');
      setSubmittingPlan(null);
    }
  };

  const completeDemoCheckout = async () => {
    if (!demoPlan) return;
    setSubmittingPlan(demoPlan.id);
    setError('');
    setNotice('');
    try {
      await api.post('/subscription/select', {
        plan_id: demoPlan.id,
        preferred_currency: preferredCurrency || null,
      });
      const { data } = await api.get(
        `/subscription?currency=${encodeURIComponent(preferredCurrency)}`,
      );
      setBilling(data);
      setNotice(`${demoPlan.name} demo checkout completed. No payment was taken. Access ends ${displayDate(data.subscription.expiry_date)}.`);
      setDemoPlan(null);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not complete demo checkout.');
    } finally {
      setSubmittingPlan(null);
    }
  };

  const switchToFree = async () => {
    setSubmittingPlan('free');
    setError('');
    setNotice('');
    try {
      const { data } = await api.post('/subscription/free');
      setBilling((current) => ({ ...current, subscription: data.subscription }));
      setNotice('Your clinic is now on the Free plan.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not switch to the Free plan.');
    } finally {
      setSubmittingPlan(null);
    }
  };

  const choosePlan = (plan) => {
    if (plan.price <= 0) {
      switchToFree();
    } else if (billing?.stripe_configured) {
      startCheckout(plan);
    } else {
      setDemoPlan(plan);
    }
  };

  const manageBilling = async () => {
    setPortalLoading(true);
    setError('');
    try {
      const { data } = await api.post('/subscription/portal');
      window.location.assign(data.portal_url);
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not open billing management.');
      setPortalLoading(false);
    }
  };

  if (loading && !billing) return <div className="loading">Loading subscription...</div>;

  const subscription = billing?.subscription;
  const currentPlanId = subscription?.plan?.id;

  return (
    <div className="clinic-subscription-page">
      <div className="page-heading">
        <div><span className="eyebrow">Organization billing</span><h1>Subscription</h1></div>
        {subscription?.can_manage_billing && (
          <button className="secondary-btn subscription-manage-button" type="button" onClick={manageBilling} disabled={portalLoading}>
            <CreditCard size={17} /> {portalLoading ? 'Opening...' : 'Manage billing'}
          </button>
        )}
      </div>
      <div className="subscription-security-note">
        <ShieldCheck size={22} />
        <p>{billing?.stripe_configured
          ? 'Payments are processed securely by Stripe. SmartClinic never stores your card details.'
          : 'Live Stripe checkout is unavailable until the platform administrator configures STRIPE_SECRET_KEY and STRIPE_WEBHOOK_SECRET. Demo checkout does not charge money.'}</p>
      </div>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      {subscription?.status === 'Past due' && (
        <div className="subscription-grace-notice" role="status">
          Your plan has expired. Renew by {graceDeadline(subscription.expiry_date)} to keep your current plan; after that, your clinic will automatically move to Free.
        </div>
      )}

      {subscription && (
        <section className="panel current-subscription-card">
          <div className="current-subscription-icon"><Building2 size={22} /></div>
          <div className="current-subscription-main">
            <span className="eyebrow">{subscription.clinic_name}</span>
            <h2>{subscription.plan.name} plan</h2>
            <p>{subscription.plan.description || 'Your clinic subscription.'}</p>
          </div>
          <div className="current-subscription-meta">
            <span className={`status ${subscription.status === 'Active' ? 'confirmed' : 'pending'}`} title={subscription.status === 'Past due' ? 'Your plan expired; the two-day renewal grace period is active.' : undefined}>
              {subscriptionStatusLabel(subscription.status)}
            </span>
            <small>Started {displayDate(subscription.start_date)}</small>
            <small>{subscription.expiry_date ? `Expires ${displayDate(subscription.expiry_date)}` : 'No expiry'}</small>
          </div>
        </section>
      )}

      <section className="panel payments-history-panel clinic-invoice-panel">
        <div className="panel-heading">
          <div><h2>Subscription invoices</h2><p>Download an invoice for any recorded payment.</p></div>
          <button className="secondary-btn payments-refresh" type="button" onClick={loadInvoices} disabled={invoiceLoading}>
            <RefreshCw size={16} /> Refresh
          </button>
        </div>
        {invoiceError && <div className="alert error">{invoiceError}</div>}
        <div className="table-wrap">
          <table>
            <thead><tr><th>Invoice ID</th><th>Plan</th><th>Subtotal</th><th>Tax</th><th>Total</th><th>Collected</th><th>Currency</th><th>Refunds</th><th>Status</th><th>Date</th><th>Download</th></tr></thead>
            <tbody>
              {(invoiceHistory?.items || []).map((invoice) => {
                const status = invoiceStatusDetails(invoice.status);
                const noCharge = String(invoice.status).toLowerCase().includes('no charge');
                return (
                  <tr key={invoice.id}>
                    <td><code title={invoice.invoice_id}>{invoice.invoice_id}</code></td>
                    <td>{invoice.plan_name}</td>
                    <td>{formatInvoiceCurrency(invoice.subtotal_amount, invoice.currency)}</td>
                    <td>{formatInvoiceCurrency(invoice.tax_amount, invoice.currency, noCharge ? 'Not calculated' : '—')}</td>
                    <td>{formatInvoiceCurrency(invoice.total_amount, invoice.currency, noCharge ? 'Not calculated' : '—')}</td>
                    <td>{formatInvoiceCurrency(invoice.collected_amount, invoice.currency)}</td>
                    <td>{invoice.currency}</td>
                    <td>{Number(invoice.refunded_amount) > 0 ? formatCurrency(invoice.refunded_amount, invoice.currency) : 'No refunds'}</td>
                    <td><span className={`status ${status.tone}`}>{status.label}</span></td>
                    <td>{displayInvoiceDate(invoice.paid_at || invoice.created_at)}</td>
                    <td><InvoiceDownloadButton invoice={invoice} organization={invoiceHistory.clinic} /></td>
                  </tr>
                );
              })}
              {!invoiceLoading && !invoiceHistory?.items?.length && <tr><td colSpan="11" className="empty">No subscription invoices have been recorded.</td></tr>}
              {invoiceLoading && <tr><td colSpan="11" className="empty">Loading invoices...</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="payments-pagination">
          <span>Page {invoicePage} of {Math.max(1, Math.ceil((invoiceHistory?.total || 0) / invoicePageSize))}</span>
          <div>
            <button className="secondary-btn" type="button" disabled={invoicePage <= 1 || invoiceLoading} onClick={() => setInvoicePage((value) => value - 1)} aria-label="Previous invoice page"><ChevronLeft size={17} /></button>
            <button className="secondary-btn" type="button" disabled={invoicePage >= Math.max(1, Math.ceil((invoiceHistory?.total || 0) / invoicePageSize)) || invoiceLoading} onClick={() => setInvoicePage((value) => value + 1)} aria-label="Next invoice page"><ChevronRight size={17} /></button>
          </div>
        </div>
      </section>

      <div className="subscription-options-heading">
        <div><h2>Plans for your organization</h2><p>Choose the level that works for your clinic or hospital.</p></div>
      </div>
      <div className="clinic-plan-grid">
        {(billing?.plans || []).map((plan) => {
          const current = plan.id === currentPlanId;
          const hasPaidSubscription = subscription?.has_active_stripe_subscription;
          const renewalDue = current && subscription.status === 'Past due' && Number(plan.price) > 0;
          const useBillingPortal = renewalDue && hasPaidSubscription;
          return (
            <article key={plan.id} className={`clinic-plan-card panel ${current ? 'current' : ''}`}>
              {current && <span className="clinic-plan-current-label"><BadgeCheck size={15} /> Current plan</span>}
              <span className="clinic-plan-cycle">{plan.billing_interval === 'year' ? 'Annual billing' : 'Monthly billing'}</span>
              <h3>{plan.name}</h3>
              <p className="clinic-plan-description">{plan.description || 'A flexible plan for your organization.'}</p>
              <strong className="clinic-plan-price">{formatPrice(plan.local_price, plan.local_currency, plan.billing_interval)}</strong>
              <ul>
                {(plan.features || []).map((feature, index) => <li key={`${plan.id}-${index}`}><Check size={16} />{feature}</li>)}
              </ul>
              <button
                className={(current && !renewalDue) || plan.price <= 0 ? 'secondary-btn' : 'primary-btn'}
                type="button"
                disabled={(current && !renewalDue) || submittingPlan !== null || (hasPaidSubscription && !renewalDue)}
                onClick={() => (useBillingPortal ? manageBilling() : choosePlan(plan))}
              >
                {current && !renewalDue ? 'Your current plan' : useBillingPortal ? (portalLoading ? 'Opening billing...' : 'Manage billing to renew') : submittingPlan === 'free' && plan.price <= 0 ? 'Switching...' : plan.price <= 0 ? hasPaidSubscription ? 'Cancel via billing portal' : 'Switch to Free' : submittingPlan === plan.id ? (billing?.stripe_configured ? 'Redirecting to Stripe...' : 'Opening demo checkout...') : renewalDue ? 'Renew this plan' : hasPaidSubscription ? 'Manage current plan' : billing?.stripe_configured ? 'Pay with Stripe' : 'Try demo checkout'}
              </button>
            </article>
          );
        })}
      </div>
      {subscription?.can_manage_billing && (
        <p className="subscription-manage-hint">To cancel a paid Stripe plan and return to Free, open Manage billing. The plan changes after Stripe confirms cancellation.</p>
      )}
      {!billing?.plans?.length && <div className="panel empty">No plans are available right now.</div>}
      {demoPlan && (
        <div className="demo-checkout-backdrop">
          <section className="demo-checkout-dialog" role="dialog" aria-modal="true" aria-labelledby="demo-checkout-title">
            <button className="demo-checkout-close" type="button" aria-label="Close demo checkout" onClick={() => setDemoPlan(null)}>
              <X size={18} />
            </button>
            <span className="eyebrow">Demo payment gateway</span>
            <h2 id="demo-checkout-title">{demoPlan.name} plan checkout</h2>
            <p className="demo-checkout-disclaimer">Simulation only. This does not connect to Stripe, collect card details, or charge money.</p>
            <div className="demo-checkout-summary">
              <span>{demoPlan.name} · {demoPlan.billing_interval === 'year' ? 'Annual' : 'Monthly'}</span>
              <strong>{formatPrice(demoPlan.local_price, demoPlan.local_currency, demoPlan.billing_interval)}</strong>
            </div>
            <p className="demo-checkout-footnote">Completing this demo activates the plan for the listed billing period, then returns the clinic to Free.</p>
            <div className="demo-checkout-actions">
              <button className="secondary-btn" type="button" onClick={() => setDemoPlan(null)}>Cancel</button>
              <button className="primary-btn" type="button" disabled={submittingPlan !== null} onClick={completeDemoCheckout}>
                {submittingPlan === demoPlan.id ? 'Completing...' : 'Complete demo checkout'}
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
