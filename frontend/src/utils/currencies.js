export const currencyCodes = typeof Intl.supportedValuesOf === 'function'
  ? Intl.supportedValuesOf('currency')
  : ['AUD', 'CAD', 'CNY', 'EUR', 'GBP', 'INR', 'JPY', 'USD'];

const currencyByRegion = {
  AU: 'AUD', BR: 'BRL', CA: 'CAD', CH: 'CHF', CN: 'CNY', DE: 'EUR',
  ES: 'EUR', FR: 'EUR', GB: 'GBP', IN: 'INR', IT: 'EUR', JP: 'JPY',
  MX: 'MXN', NZ: 'NZD', SG: 'SGD', US: 'USD', ZA: 'ZAR',
};

export function currencyForRegion(region) {
  return currencyByRegion[String(region || '').toUpperCase()] || null;
}

export function formatCurrency(amount, currency, locale) {
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency: currency || 'INR',
    currencyDisplay: 'code',
  }).format(Number(amount) || 0);
}
