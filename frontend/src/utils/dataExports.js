import { invoiceStatusDetails } from './subscriptionInvoices';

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

export function printSubscriptionInvoice(invoice, organization) {
  const invoiceNumber = textValue(invoice.invoice_id) || `payment-${invoice.id}`;
  const filename = safeFilename(`smart-clinic-invoice-${invoiceNumber}`);
  const organizationName = textValue(organization?.name) || 'Clinic or hospital';
  const address = [
    organization?.address,
    [organization?.city, organization?.state, organization?.postal_code].filter(Boolean).join(', '),
    organization?.country,
  ].filter(Boolean).map(escapeHtml).join('<br>');
  const amount = Number(invoice.amount || 0);
  const refunded = Number(invoice.refunded_amount || 0);
  const noCharge = String(invoice.status).toLowerCase().includes('no charge');
  const netAmount = Math.max(0, amount - refunded);
  const taxKnown = invoice.tax_amount != null;
  const taxAmount = taxKnown ? Number(invoice.tax_amount) : null;
  const invoiceStatus = invoiceStatusDetails(invoice.status);
  const normalizedStatus = String(invoice.status || '').toLowerCase();
  const collectedAmount = invoice.collected_amount != null
    ? Number(invoice.collected_amount)
    : noCharge || !['paid', 'partially refunded', 'refunded'].includes(normalizedStatus)
      ? 0
      : netAmount;
  const subtotal = invoice.subtotal_amount != null
    ? Number(invoice.subtotal_amount)
    : taxKnown
      ? amount - taxAmount
      : noCharge
        ? amount
        : null;
  const totalAmount = invoice.total_amount != null
    ? Number(invoice.total_amount)
    : noCharge && !taxKnown
      ? null
      : amount;
  const money = (value) => new Intl.NumberFormat(undefined, {
    style: 'currency',
    currency: invoice.currency,
  }).format(value);
  const invoiceDate = invoice.paid_at || invoice.created_at;
  const formattedDate = invoiceDate
    ? new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(new Date(invoiceDate))
    : '—';
  const refundRow = refunded > 0
    ? `<tr><td>Refunds</td><td>-${escapeHtml(money(refunded))}</td></tr>`
    : '';
  const taxRow = taxKnown
    ? `<tr><td>Tax (Stripe Tax)</td><td>${escapeHtml(money(taxAmount))}</td></tr>`
    : `<tr><td>Tax</td><td class="muted">${noCharge ? 'Not calculated — Stripe Tax is not configured' : 'Tax breakdown unavailable'}</td></tr>`;
  const collectedRow = noCharge
    ? `<tr class="total"><td>Amount collected</td><td>${escapeHtml(money(0))}</td></tr>`
    : `<tr class="collected"><td>${refunded > 0 ? 'Collected after refunds' : 'Amount collected'}</td><td>${escapeHtml(money(collectedAmount))}</td></tr>`;
  const invoiceTotal = totalAmount == null ? 'Not calculated' : money(totalAmount);
  const invoiceTotalLabel = noCharge && totalAmount == null
    ? 'Total including tax'
    : 'Invoice total';
  const printWindow = window.open('', '_blank');
  if (!printWindow) throw new Error('Allow pop-ups to download this invoice as a PDF.');

  printWindow.document.open();
  printWindow.document.write(`<!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <title>${escapeHtml(filename)}</title>
        <style>
          @page { size: A4; margin: 16mm; }
          * { box-sizing: border-box; }
          body { margin: 0; color: #17324d; background: #fff; font: 13px Inter, "Segoe UI", Arial, sans-serif; }
          .invoice { max-width: 780px; margin: 0 auto; }
          .brand { display: flex; align-items: center; gap: 10px; color: #17324d; font-size: 18px; font-weight: 800; }
          .brand-mark { display: grid; width: 34px; height: 34px; place-items: center; border-radius: 10px; background: #087f8c; color: #087f8c; font-size: 24px; line-height: 1; box-shadow: inset 0 0 0 2px #087f8c; }
          .brand-mark span { display: grid; width: 30px; height: 30px; place-items: center; border-radius: 8px; background: white; }
          .brand-rule { height: 4px; margin: 16px 0 26px; border-radius: 4px; background: #087f8c; }
          .heading { display: flex; justify-content: space-between; gap: 20px; align-items: flex-start; }
          .eyebrow { color: #087f8c; font-size: 10px; font-weight: 800; letter-spacing: .12em; text-transform: uppercase; }
          h1 { margin: 5px 0 0; color: #17324d; font-size: 30px; letter-spacing: -.03em; }
          .number { min-width: 190px; text-align: right; overflow-wrap: anywhere; }
          .number strong { display: block; margin-top: 6px; color: #17324d; font-size: 16px; }
          .number p { margin: 6px 0 0; color: #526574; }
          .parties { display: grid; grid-template-columns: 1fr 1fr; gap: 28px; margin: 28px 0; padding: 19px; border: 1px solid #dce8eb; border-radius: 10px; background: #f7fafb; }
          .parties p { margin: 7px 0 0; color: #526574; line-height: 1.6; overflow-wrap: anywhere; }
          .org-name { color: #17324d; font-size: 15px; font-weight: 700; }
          .status { display: inline-block; padding: 5px 10px; border-radius: 20px; background: #e4f5f5; color: #087f8c; font-size: 11px; font-weight: 800; }
          table { width: 100%; border-collapse: collapse; }
          th { padding: 12px 14px; background: #087f8c; color: #fff; text-align: left; font-size: 10px; letter-spacing: .08em; text-transform: uppercase; }
          th:last-child, td:last-child { text-align: right; }
          td { padding: 13px 14px; border-bottom: 1px solid #e5edef; }
          tfoot td { border: 0; color: #526574; }
          tfoot tr:first-child td { padding-top: 16px; }
          tfoot tr.total td { padding-top: 14px; border-top: 2px solid #087f8c; color: #17324d; font-size: 16px; font-weight: 800; }
          tfoot tr.collected td { padding-top: 11px; color: #087f8c; font-weight: 700; }
          .muted { color: #78909c; font-size: 11px; }
          .footer { margin-top: 34px; padding-top: 14px; border-top: 1px solid #dce8eb; color: #78909c; font-size: 10px; line-height: 1.6; }
          @media print { .invoice { max-width: none; } }
          @media (max-width: 520px) { .heading { flex-direction: column; } .number { text-align: left; } .parties { grid-template-columns: 1fr; gap: 18px; } }
        </style>
      </head>
      <body>
        <main class="invoice">
          <div class="brand"><span class="brand-mark"><span>+</span></span><span>Smart Clinic</span></div>
          <div class="brand-rule"></div>
          <div class="heading">
            <div><span class="eyebrow">Subscription billing</span><h1>Invoice</h1></div>
            <div class="number"><span class="eyebrow">Invoice ID</span><strong>${escapeHtml(invoiceNumber)}</strong><p>${escapeHtml(formattedDate)} · ${escapeHtml(invoice.currency)}</p></div>
          </div>
          <section class="parties">
            <div><span class="eyebrow">Billed to</span><p class="org-name">${escapeHtml(organizationName)}</p><p>${escapeHtml(organization?.clinic_type || 'Clinic / Hospital')}${address ? `<br>${address}` : ''}${organization?.email ? `<br>${escapeHtml(organization.email)}` : ''}${organization?.phone ? `<br>${escapeHtml(organization.phone)}` : ''}</p></div>
            <div><span class="eyebrow">Payment status</span><p><span class="status">${escapeHtml(invoiceStatus.label)}</span></p><p>${escapeHtml(invoice.plan_name)} subscription · ${escapeHtml(formattedDate)}</p></div>
          </section>
          <table>
            <thead><tr><th>Description</th><th>Amount</th></tr></thead>
            <tbody><tr><td>${escapeHtml(invoice.plan_name)} subscription${noCharge ? ' plan value (no charge)' : ''}</td><td>${escapeHtml(money(subtotal ?? amount))}</td></tr></tbody>
            <tfoot>
              ${taxRow}
              <tr class="total"><td>${invoiceTotalLabel}</td><td>${escapeHtml(invoiceTotal)}</td></tr>
              ${refundRow}
              ${collectedRow}
            </tfoot>
          </table>
          <p class="footer">${noCharge ? 'This document records a demo or manually assigned plan activation. The plan value is shown for reference, but no payment was collected.' : 'This invoice records the Smart Clinic subscription billing.'} ${taxKnown ? 'Tax was calculated by Stripe Tax using the clinic billing address.' : noCharge ? 'Tax was not calculated because Stripe Tax is not configured; no tax-inclusive total is shown.' : 'This historical invoice did not include a tax breakdown from Stripe.'} Amounts are displayed in ${escapeHtml(invoice.currency)}.</p>
        </main>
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
