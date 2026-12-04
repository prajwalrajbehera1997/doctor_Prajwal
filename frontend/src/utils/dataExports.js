function textValue(value) {
  if (value == null || value === '') return '';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  return String(value);
}

function escapeHtml(value) {
  return textValue(value)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function safeFilename(filename) {
  return filename.toLowerCase().replace(/[^a-z0-9-]+/g, '-').replace(/^-|-$/g, '') || 'clinic-export';
}

export function downloadCsv(filename, records) {
  if (!records.length) throw new Error('There are no records to export.');

  const headers = Object.keys(records[0]);
  const csvValue = (value) => {
    let text = textValue(value);
    if (/^[\t\r\n ]*[=+\-@]/.test(text)) text = `'${text}`;
    return `"${text.replaceAll('"', '""')}"`;
  };
  const csv = [
    headers.map(csvValue).join(','),
    ...records.map((record) => headers.map((header) => csvValue(record[header])).join(',')),
  ].join('\r\n');
  const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `${safeFilename(filename)}.csv`;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function printPdf(title, filename, records) {
  if (!records.length) throw new Error('There are no records to export.');

  const printWindow = window.open('', '_blank');
  if (!printWindow) throw new Error('Allow pop-ups to export this report as a PDF.');

  const headers = Object.keys(records[0]);
  const tableHead = headers.map((header) => `<th>${escapeHtml(header)}</th>`).join('');
  const tableRows = records.map((record) => (
    `<tr>${headers.map((header) => `<td>${escapeHtml(record[header])}</td>`).join('')}</tr>`
  )).join('');
  const safeTitle = escapeHtml(title);
  const generatedAt = escapeHtml(new Date().toLocaleString());
  printWindow.document.open();
  printWindow.document.write(`<!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <title>${escapeHtml(filename)}</title>
        <style>
          @page { size: landscape; margin: 12mm; }
          body { color: #172b3a; font: 12px Arial, sans-serif; }
          h1 { font-size: 20px; margin: 0 0 6px; }
          p { color: #526574; margin: 0 0 16px; }
          table { border-collapse: collapse; width: 100%; }
          th, td { border: 1px solid #cbd5dc; padding: 6px; text-align: left; vertical-align: top; overflow-wrap: anywhere; }
          th { background: #edf3f6; }
          tr { break-inside: avoid; }
        </style>
      </head>
      <body>
        <h1>${safeTitle}</h1>
        <p>Generated ${generatedAt} · ${records.length} record${records.length === 1 ? '' : 's'}</p>
        <table><thead><tr>${tableHead}</tr></thead><tbody>${tableRows}</tbody></table>
      </body>
    </html>`);
  printWindow.document.close();
  window.setTimeout(() => {
    if (!printWindow.closed) {
      printWindow.focus();
      printWindow.print();
    }
  }, 300);
}
