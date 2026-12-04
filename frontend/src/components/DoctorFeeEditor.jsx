import { useEffect, useState } from 'react';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { currencyCodes, formatCurrency } from '../utils/currencies';

export default function DoctorFeeEditor({ consultationFee, consultationFeeCurrency, onUpdated }) {
  const { preferences } = useAuth();
  const [fee, setFee] = useState(String(consultationFee ?? 0));
  const [currency, setCurrency] = useState(consultationFeeCurrency || 'INR');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const formattedFee = formatCurrency(consultationFee, consultationFeeCurrency, preferences.locale);

  useEffect(() => {
    setFee(String(consultationFee ?? 0));
    setCurrency(consultationFeeCurrency || 'INR');
  }, [consultationFee, consultationFeeCurrency]);

  const save = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      const { data } = await api.put('/doctors/me/consultation-fee', {
        consultation_fee: Number(fee),
        consultation_fee_currency: currency,
      });
      onUpdated(data.consultation_fee, data.consultation_fee_currency);
      setSuccess('Your consultation fee has been updated.');
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not update your consultation fee.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel doctor-fee-panel">
      <div className="panel-heading">
        <h2>Consultation fee</h2>
        <p>Update the fee patients see when booking an appointment with you.</p>
      </div>
      <div className="doctor-fee-content">
        <div className="doctor-fee-current">
          <span>Current fee</span>
          <strong>{formattedFee}</strong>
        </div>
        <form className="doctor-fee-form" onSubmit={save}>
          <label htmlFor="doctor-consultation-fee">New fee</label>
          <input
            id="doctor-consultation-fee"
            type="number"
            min="0"
            max="99999999.99"
            step="0.01"
            required
            value={fee}
            onChange={(event) => setFee(event.target.value)}
          />
          <label htmlFor="doctor-fee-currency">Currency</label>
          <select
            id="doctor-fee-currency"
            value={currency}
            onChange={(event) => setCurrency(event.target.value)}
          >
            {!currencyCodes.includes(currency) && <option value={currency}>{currency}</option>}
            {currencyCodes.map((code) => <option key={code} value={code}>{code}</option>)}
          </select>
          <button className="primary-btn" type="submit" disabled={saving}>
            {saving ? 'Saving...' : 'Update fee'}
          </button>
        </form>
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      <p className="doctor-fee-note">This currency and amount are shown to admins and patients. Existing amounts are not converted when you change currency.</p>
    </section>
  );
}
