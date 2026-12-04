export async function fetchLatestExchangeRate(baseCurrency, targetCurrency, signal) {
  const url = new URL('https://api.frankfurter.dev/v1/latest');
  url.searchParams.set('base', baseCurrency);
  url.searchParams.set('symbols', targetCurrency);

  const response = await fetch(url, { signal });
  if (!response.ok) {
    throw new Error(`Exchange-rate service returned HTTP ${response.status}.`);
  }

  const data = await response.json();
  const rate = data.rates?.[targetCurrency];
  if (!Number.isFinite(rate) || rate <= 0 || typeof data.date !== 'string') {
    throw new Error('The exchange-rate service returned an invalid rate.');
  }

  return { rate, date: data.date };
}
