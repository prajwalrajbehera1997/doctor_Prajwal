import { useState } from 'react';
import { downloadCsv, printPdf } from '../utils/dataExports';

export default function ExportActions({ title, filename, records }) {
  const [error, setError] = useState('');
  const disabled = records.length === 0;

  const exportCsv = () => {
    setError('');
    try {
      downloadCsv(filename, records);
    } catch (exportError) {
      setError(exportError.message || 'Could not export this CSV file.');
    }
  };

  const exportPdf = () => {
    setError('');
    try {
      printPdf(title, filename, records);
    } catch (exportError) {
      setError(exportError.message || 'Could not export this PDF file.');
    }
  };

  return (
    <div className="export-actions" aria-label={`${title} export options`}>
      <button className="secondary-btn compact" type="button" onClick={exportCsv} disabled={disabled}>
        Export CSV
      </button>
      <button className="secondary-btn compact" type="button" onClick={exportPdf} disabled={disabled}>
        Export PDF
      </button>
      {error && <span className="export-error" role="alert">{error}</span>}
    </div>
  );
}
