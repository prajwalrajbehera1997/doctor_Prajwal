export function invoiceStatusDetails(status) {
  const rawStatus = String(status || '').trim();
  const normalized = rawStatus.toLowerCase();

  if (normalized.includes('demo') && normalized.includes('no charge')) {
    return { label: 'No charge', tone: 'completed' };
  }
  if (normalized.includes('manual') && normalized.includes('no charge')) {
    return { label: 'No charge', tone: 'completed' };
  }
  if (normalized === 'partially refunded') {
    return { label: 'Partially refunded', tone: 'pending' };
  }
  if (normalized === 'refunded') {
    return { label: 'Refunded', tone: 'completed' };
  }
  if (normalized === 'paid') {
    return { label: 'Paid', tone: 'confirmed' };
  }
  if (normalized === 'failed') {
    return { label: 'Failed', tone: 'cancelled' };
  }
  if (normalized === 'pending' || normalized === 'open') {
    return { label: 'Pending', tone: 'pending' };
  }
  if (normalized === 'uncollectible') {
    return { label: 'Uncollectible', tone: 'cancelled' };
  }
  return { label: rawStatus || 'Status unavailable', tone: 'pending' };
}

export function subscriptionStatusLabel(status) {
  if (String(status).toLowerCase() === 'past due') return 'Renewal grace period';
  return status || 'Status unavailable';
}
