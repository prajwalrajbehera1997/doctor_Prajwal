import { useState } from 'react';
import { Download } from 'lucide-react';
import { printSubscriptionInvoice } from '../utils/dataExports';

export default function InvoiceDownloadButton({ invoice, organization }) {
  const [error, setError] = useState('');

  const downloadInvoice = () => {
    setError('');
    try {
      printSubscriptionInvoice(invoice, organization);
    } catch (downloadError) {
      setError(downloadError.message);
    }
  };

  return (
    <span className="invoice-download">
      <button className="secondary-btn" type="button" onClick={downloadInvoice}>
        <Download size={15} /> Invoice PDF
      </button>
      {error && <small role="alert">{error}</small>}
    </span>
  );
}
