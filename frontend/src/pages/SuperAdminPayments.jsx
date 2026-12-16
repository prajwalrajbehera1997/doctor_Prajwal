import { useCallback, useEffect, useState } from 'react';
import { ArrowDownToLine, ChevronLeft, ChevronRight, RefreshCw, Wallet } from 'lucide-react';
import { api } from '../services/api';
import InvoiceDownloadButton from '../components/InvoiceDownloadButton';
import { invoiceStatusDetails } from '../utils/subscriptionInvoices';

const pageSize = 50;

const formatMoney = (amount, currency) => new Intl.NumberFormat(undefined, {
  style: 'currency',
  currency,
}).format(Number(amount));

const formatInvoiceMoney = (amount, currency, fallback = '—') => (
  amount == null ? fallback : formatMoney(amount, currency)
);

const formatDate = (value) => value
  ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value))
  : '—';

const errorMessage = (error, fallback) => {
  const detail = error.response?.data?.detail;
  if (typeof detail === 'string') return detail;
  if (detail?.message) return detail.message;
  return fallback;
};

export default function SuperAdminPayments() {
  const [data, setData] = useState(null);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [payoutLoading, setPayoutLoading] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadPayments = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.get(`/super-admin/payments?page=${page}&page_size=${pageSize}`);
      setData(response.data);
      setError('');
    } catch (err) {
      setError(errorMessage(err, 'Could not load payment records.'));
    } finally {
      setLoading(false);
    }
  }, [page]);

  useEffect(() => { loadPayments(); }, [loadPayments]);

  const requestPayout = async () => {
    const balances = (data?.balances || []).filter((item) => Number(item.amount) > 0);
    if (!balances.length) return;
    const summary = balances.map((item) => formatMoney(item.amount, item.currency)).join(', ');
    if (!window.confirm(`Start a real payout of all available funds (${summary}) to the platform Stripe account's configured payout destination?`)) return;

    setPayoutLoading(true);
    setError('');
    setNotice('');
    try {
      const { data: result } = await api.post('/super-admin/payments/payout', {
        request_id: window.crypto.randomUUID(),
      });
      const payoutSummary = result.payouts
        .map((item) => `${formatMoney(item.amount, item.currency)} (${item.status})`)
        .join(', ');
      const payoutErrors = result.errors?.length
        ? ` Some currencies could not be paid out: ${result.errors.map((item) => `${item.currency}: ${item.detail}`).join(' ')}`
        : '';
      setNotice(`Payout requested: ${payoutSummary}. Stripe will send funds to the configured payout destination.${payoutErrors}`);
      await loadPayments();
    } catch (err) {
      setError(errorMessage(err, 'Could not start the Stripe payout.'));
    } finally {
      setPayoutLoading(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil((data?.total || 0) / pageSize));

  return (
    <>
      <div className="page-heading">
        <div><span className="eyebrow">Platform revenue</span><h1>Payments</h1></div>
        <button className="secondary-btn payments-refresh" type="button" onClick={loadPayments} disabled={loading}>
          <RefreshCw size={16} /> Refresh
        </button>
      </div>
      <p className="super-admin-privacy-note">
        Subscription invoices and payout status are synced from Stripe. Invoice totals show the original currency, applicable tax, and refunds; revenue excludes Stripe Tax, is net of recorded refunds, and is before Stripe fees.
      </p>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      {data?.balance_error && <div className="alert error">{data.balance_error}</div>}

      <section className="payments-overview">
        <article className="panel payments-balance-card">
          <div className="payments-card-heading"><span className="subscription-summary-icon"><Wallet size={20} /></span><div><h2>Available to pay out</h2><p>Current Stripe balance</p></div></div>
          {!data?.stripe_configured && <p className="payments-empty-note">Configure STRIPE_SECRET_KEY to view balances and initiate payouts.</p>}
          {data?.stripe_configured && !data.balance_error && data.balances?.length === 0 && <p className="payments-empty-note">No available balance right now.</p>}
          {!!data?.balances?.length && <ul className="payments-balance-list">{data.balances.map((item) => <li key={item.currency}><strong>{formatMoney(item.amount, item.currency)}</strong><span>Available</span></li>)}</ul>}
          <button className="primary-btn payments-payout-button" type="button" onClick={requestPayout} disabled={!data?.stripe_configured || payoutLoading || !(data?.balances || []).some((item) => Number(item.amount) > 0)}>
            <ArrowDownToLine size={16} /> {payoutLoading ? 'Requesting payout...' : 'Pay out all available funds'}
          </button>
          <small className="payments-destination-note">Payouts go to the default payout destination configured in the platform Stripe account.</small>
        </article>
        <article className="panel payments-revenue-card">
          <span className="eyebrow">Net revenue, excluding tax</span>
          <h2>Subscription revenue</h2>
          {data?.revenue?.length
            ? <ul className="payments-balance-list">{data.revenue.map((item) => <li key={item.currency}><strong>{formatMoney(item.amount, item.currency)}</strong><span>{item.currency}</span></li>)}</ul>
            : <p className="payments-empty-note">No paid invoices recorded yet.</p>}
          <small>Amounts are shown per currency; currencies are not combined.</small>
        </article>
      </section>

      <section className="panel payments-history-panel">
        <div className="panel-heading"><div><h2>Subscription payments</h2><p>{data?.total || 0} invoice records</p></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Invoice ID</th><th>Organization</th><th>Plan</th><th>Subtotal</th><th>Tax</th><th>Total</th><th>Collected</th><th>Currency</th><th>Refunds</th><th>Status</th><th>Payment date</th><th>Download</th></tr></thead>
            <tbody>
              {(data?.items || []).map((item) => {
                const status = invoiceStatusDetails(item.status);
                const noCharge = String(item.status).toLowerCase().includes('no charge');
                return (
                  <tr key={item.id}>
                    <td><code title={item.invoice_id}>{item.invoice_id}</code></td>
                    <td><strong>{item.clinic_name}</strong><small className="subscription-org-type">{item.clinic_type || 'Clinic'}</small></td>
                    <td>{item.plan_name}</td>
                    <td>{formatInvoiceMoney(item.subtotal_amount, item.currency)}</td>
                    <td>{formatInvoiceMoney(item.tax_amount, item.currency, noCharge ? 'Not calculated' : '—')}</td>
                    <td>{formatInvoiceMoney(item.total_amount, item.currency, noCharge ? 'Not calculated' : '—')}</td>
                    <td>{formatInvoiceMoney(item.collected_amount, item.currency)}</td>
                    <td>{item.currency}</td>
                    <td>{Number(item.refunded_amount) > 0 ? formatMoney(item.refunded_amount, item.currency) : 'No refunds'}</td>
                    <td><span className={`status ${status.tone}`}>{status.label}</span></td>
                    <td>{formatDate(item.paid_at || item.created_at)}</td>
                    <td><InvoiceDownloadButton invoice={item} organization={item.clinic} /></td>
                  </tr>
                );
              })}
              {!loading && !data?.items?.length && <tr><td colSpan="12" className="empty">No subscription payments have been recorded.</td></tr>}
              {loading && <tr><td colSpan="12" className="empty">Loading payment records...</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="payments-pagination">
          <span>Page {page} of {totalPages}</span>
          <div>
            <button className="secondary-btn" type="button" disabled={page <= 1 || loading} onClick={() => setPage((value) => value - 1)} aria-label="Previous page"><ChevronLeft size={17} /></button>
            <button className="secondary-btn" type="button" disabled={page >= totalPages || loading} onClick={() => setPage((value) => value + 1)} aria-label="Next page"><ChevronRight size={17} /></button>
          </div>
        </div>
      </section>

      <section className="panel payments-history-panel">
        <div className="panel-heading"><div><h2>Payout history</h2><p>Latest 100 platform Stripe payouts initiated here.</p></div></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Amount</th><th>Status</th><th>Requested</th><th>Stripe payout</th></tr></thead>
            <tbody>
              {(data?.payouts || []).map((item) => (
                <tr key={item.id}>
                  <td>{formatMoney(item.amount, item.currency)}</td>
                  <td><span className={`status ${item.status === 'paid' ? 'confirmed' : 'pending'}`}>{item.status}</span></td>
                  <td>{formatDate(item.created_at)}</td>
                  <td><code title={item.stripe_payout_id}>{item.stripe_payout_id}</code></td>
                </tr>
              ))}
              {!data?.payouts?.length && <tr><td colSpan="4" className="empty">No payouts requested.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
