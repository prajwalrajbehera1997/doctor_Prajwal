import { useEffect, useRef } from 'react';
import {
  getCountries,
  getCountryCallingCode as getDialCode,
  isValidPhoneNumber,
  validatePhoneNumberLength,
} from 'libphonenumber-js';

const regionNames = new Intl.DisplayNames(['en'], { type: 'region' });

export const countries = getCountries()
  .map((code) => ({
    code,
    name: regionNames.of(code) || code,
    callingCode: `+${getDialCode(code)}`,
  }))
  .sort((left, right) => left.name.localeCompare(right.name));

export function findCountry(value) {
  const normalized = String(value || '').trim().toLowerCase();
  return countries.find((country) => (
    country.name.toLowerCase() === normalized || country.code.toLowerCase() === normalized
  ));
}

export function getCountryCallingCode(country) {
  return findCountry(country)?.callingCode || '';
}

export function getCountryFromPhone(phone) {
  const normalized = String(phone || '').trim();
  if (!normalized.startsWith('+')) return '';
  const matches = countries
    .filter((country) => normalized.startsWith(country.callingCode))
    .sort((left, right) => right.callingCode.length - left.callingCode.length);
  const bestMatch = matches[0];
  if (!bestMatch || matches.some((country) => country.callingCode === bestMatch.callingCode && country.code !== bestMatch.code)) {
    return '';
  }
  return bestMatch.name;
}

export function getNationalPhoneNumber(phone, country) {
  const value = String(phone || '').trim();
  const callingCode = getCountryCallingCode(country);
  const nationalNumber = callingCode && value.startsWith(callingCode)
    ? value.slice(callingCode.length).trim()
    : value;
  return nationalNumber.replace(/\D/g, '');
}

export function setPhoneCountry(phone, oldCountry, newCountry) {
  return formatInternationalPhone(newCountry, getNationalPhoneNumber(phone, oldCountry));
}

function formatInternationalPhone(country, number) {
  const nationalNumber = String(number || '').replace(/\D/g, '');
  if (!nationalNumber) return '';
  const callingCode = getCountryCallingCode(country);
  return callingCode ? `${callingCode} ${nationalNumber}` : nationalNumber;
}

function getMaxNationalNumberLength(country) {
  const selectedCountry = findCountry(country);
  if (!selectedCountry) return 15;
  if (selectedCountry.code === 'IN' || selectedCountry.callingCode === '+1') return 10;
  return Math.max(1, 15 - selectedCountry.callingCode.slice(1).length);
}

function getPhoneNumberValidationMessage(number, country) {
  if (!number) return '';
  const selectedCountry = findCountry(country);
  if (!selectedCountry) return 'Select a country before entering a phone number.';
  if (selectedCountry.code === 'IN' && number.length !== 10) {
    return 'Enter a 10-digit phone number for India.';
  }

  const lengthError = validatePhoneNumberLength(number, selectedCountry.code);
  if (lengthError === 'TOO_SHORT') return `Enter a longer phone number for ${selectedCountry.name}.`;
  if (lengthError === 'TOO_LONG') return `This phone number is too long for ${selectedCountry.name}.`;
  if (!isValidPhoneNumber(number, selectedCountry.code)) {
    return `Enter a valid phone number for ${selectedCountry.name}.`;
  }
  return '';
}

export function validateInternationalPhoneNumber(phone, country) {
  const validationMessage = getPhoneNumberValidationMessage(
    getNationalPhoneNumber(phone, country),
    country,
  );
  return validationMessage || true;
}

export function CountrySelect({ value, onChange, name, required = false, id }) {
  const selectedCountry = findCountry(value);
  return (
    <label htmlFor={id}>
      Country
      <select
        id={id}
        name={name}
        autoComplete="country-name"
        required={required}
        value={selectedCountry?.name || ''}
        onChange={(event) => onChange(findCountry(event.target.value)?.name || '')}
      >
        <option value="">Select country</option>
        {countries.map((country) => (
          <option key={country.code} value={country.name}>
            {country.name} ({country.callingCode})
          </option>
        ))}
      </select>
    </label>
  );
}

export function InternationalPhoneInput({
  country,
  phone,
  onChange,
  name,
  label = 'Phone number',
  required = false,
  autoComplete = 'tel-national',
}) {
  const callingCode = getCountryCallingCode(country);
  const maxLength = getMaxNationalNumberLength(country);
  const nationalNumber = getNationalPhoneNumber(phone, country);
  const validationMessage = getPhoneNumberValidationMessage(nationalNumber, country);
  const inputRef = useRef(null);

  useEffect(() => {
    inputRef.current?.setCustomValidity(validationMessage);
  }, [validationMessage]);

  return (
    <label>
      {label}
      <span className="phone-input-row">
        <span className="phone-country-code" aria-label="Country calling code">
          {callingCode || 'Select country'}
        </span>
        <input
          ref={inputRef}
          type="tel"
          inputMode="numeric"
          pattern="[0-9]*"
          autoComplete={autoComplete}
          value={nationalNumber}
          maxLength={maxLength}
          required={required}
          placeholder="Phone number"
          aria-invalid={Boolean(validationMessage)}
          onChange={(event) => {
            const digits = event.target.value.replace(/\D/g, '').slice(0, maxLength);
            let acceptedDigits = digits;
            while (
              acceptedDigits
              && country
              && validatePhoneNumberLength(acceptedDigits, findCountry(country)?.code) === 'TOO_LONG'
            ) {
              acceptedDigits = acceptedDigits.slice(0, -1);
            }
            event.currentTarget.setCustomValidity(getPhoneNumberValidationMessage(acceptedDigits, country));
            onChange(formatInternationalPhone(country, acceptedDigits));
          }}
        />
      </span>
      {name && <input type="hidden" name={name} value={phone || ''} readOnly />}
      <span className="field-hint">
        Enter digits only. Country calling code and number length are based on the selected country.
      </span>
    </label>
  );
}
