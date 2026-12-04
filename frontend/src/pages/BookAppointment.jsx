import { useEffect, useState } from 'react';
import { useForm } from 'react-hook-form';
import { Link } from 'react-router-dom';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { formatDate, formatTime } from '../utils/formatting';
import { currencyForRegion, formatCurrency } from '../utils/currencies';
import { fetchLatestExchangeRate } from '../utils/exchangeRates';
import {
  CountrySelect,
  findCountry,
  getCountryFromPhone,
  InternationalPhoneInput,
  setPhoneCountry,
  validateInternationalPhoneNumber,
} from '../components/InternationalFields';

function getBookingErrorMessage(error) {
  const detail = error?.response?.data?.detail;
  if (typeof detail === 'string') return detail;

  if (Array.isArray(detail)) {
    const messages = detail.map((issue) => {
      if (typeof issue === 'string') return issue;
      if (typeof issue?.msg !== 'string') return null;
      const location = Array.isArray(issue.loc)
        ? issue.loc.filter((part) => part !== 'body').join('.')
        : '';
      return location ? `${location}: ${issue.msg}` : issue.msg;
    }).filter(Boolean);
    if (messages.length) return messages.join('; ');
  }

  if (typeof error?.response?.data?.message === 'string') {
    return error.response.data.message;
  }
  if (error?.response) {
    return `Booking failed (HTTP ${error.response.status}). Check the details and try again.`;
  }
  return 'Cannot reach the clinic server. Check that the backend is running and try again.';
}

export default function BookAppointment() {
  const { user, preferences } = useAuth();
  const {
    register,
    handleSubmit,
    watch,
    setValue,
    trigger,
    formState: { errors },
  } = useForm({
    defaultValues: {
      gender: '',
      preferred_doctor_gender: '',
      appointment_type: 'New Consultation',
      consultation_mode: 'In-person',
    },
  });
  const [departments, setDepartments] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [patients, setPatients] = useState([]);
  const [patientId, setPatientId] = useState(null);
  const [showPatientSuggestions, setShowPatientSuggestions] = useState(false);
  const [slots, setSlots] = useState([]);
  const [step, setStep] = useState(1);
  const [loadingDirectory, setLoadingDirectory] = useState(true);
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [error, setError] = useState('');
  const [slotError, setSlotError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [bookingResult, setBookingResult] = useState(null);
  const [exchangeRate, setExchangeRate] = useState(null);
  const [exchangeRateLoading, setExchangeRateLoading] = useState(false);
  const [exchangeRateError, setExchangeRateError] = useState('');
  const departmentId = watch('department_id');
  const doctorId = watch('doctor_id');
  const preferredDoctorGender = watch('preferred_doctor_gender');
  const appointmentDate = watch('appointment_date');
  const appointmentTime = watch('appointment_time');
  const appointmentType = watch('appointment_type');
  const consultationMode = watch('consultation_mode');
  const patientName = watch('full_name') || '';
  const patientPhone = watch('phone') || '';
  const patientCity = watch('city') || '';
  const patientState = watch('state') || '';
  const patientCountry = watch('country') || '';
  const isPatientAccount = user?.role === 'Patient';
  const hasPatientLocation = [patientCity, patientState, patientCountry]
    .every((value) => value.trim().length > 0);
  const patientMatches = patients
    .filter((patient) => patientName.trim().length > 0
      && patient.full_name.toLowerCase().includes(patientName.trim().toLowerCase()))
    .slice(0, 8);

  const localToday = new Date();
  const minDate = [
    localToday.getFullYear(),
    String(localToday.getMonth() + 1).padStart(2, '0'),
    String(localToday.getDate()).padStart(2, '0'),
  ].join('-');

  const clearInPersonSelection = () => {
    if (consultationMode === 'In-person') {
      setValue('doctor_id', '');
      setValue('appointment_time', '');
    }
  };

  const changeBookingCountry = (country) => {
    setValue('country', country, { shouldDirty: true, shouldValidate: true });
    setValue('phone', setPhoneCountry(patientPhone, patientCountry, country), { shouldDirty: true, shouldValidate: true });
    clearInPersonSelection();
  };

  const changeBookingPhone = (phone) => {
    setValue('phone', phone, { shouldDirty: true, shouldValidate: true });
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      api.get('/departments'),
      api.get('/doctors'),
      isPatientAccount ? api.get('/auth/me') : api.get('/patients'),
    ])
      .then(([departmentResponse, doctorResponse, patientResponse]) => {
        if (!active) return;
        setDepartments(departmentResponse.data);
        setDoctors(doctorResponse.data);
        if (isPatientAccount) {
          const profile = patientResponse.data;
          const phone = profile.patient_phone || profile.phone || '';
          setPatientId(profile.patient_id ?? null);
          setValue('full_name', profile.full_name || '');
          setValue('phone', phone);
          setValue('email', profile.patient_email || profile.email || '');
          setValue('date_of_birth', profile.date_of_birth || '');
          setValue('gender', profile.gender || '');
          setValue('address', profile.address || '');
          setValue('city', profile.city || '');
          setValue('state', profile.state || '');
          setValue('country', profile.country || getCountryFromPhone(phone));
        } else {
          setPatients(patientResponse.data);
        }
        setError('');
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Could not load departments and doctors');
      })
      .finally(() => {
        if (active) setLoadingDirectory(false);
      });
    return () => { active = false; };
  }, [isPatientAccount, setValue]);

  useEffect(() => {
    let active = true;
    setSlots([]);
    setSlotError('');
    setValue('appointment_time', '');

    if (!doctorId || !appointmentDate) {
      setLoadingSlots(false);
      return () => { active = false; };
    }

    setLoadingSlots(true);
    api.get('/appointments/available-slots', {
      params: { doctor_id: doctorId, appointment_date: appointmentDate },
    })
      .then(({ data }) => {
        if (active) setSlots(data);
      })
      .catch((err) => {
        if (active) setSlotError(err.response?.data?.detail || 'Could not load available time slots');
      })
      .finally(() => {
        if (active) setLoadingSlots(false);
      });
    return () => { active = false; };
  }, [doctorId, appointmentDate, setValue]);

  const stepFields = {
    1: ['full_name', 'phone', 'country', 'date_of_birth'],
    2: ['department_id', 'doctor_id', 'appointment_date', 'appointment_time'],
    3: ['complaint'],
  };

  const continueToNextStep = async () => {
    if (await trigger(stepFields[step])) setStep((current) => current + 1);
  };

  const submit = async (values) => {
    setError('');
    const selectedSlot = slots.find((slot) => slot.time === values.appointment_time);
    if (!selectedSlot || selectedSlot.status !== 'available') {
      setError('Select an available appointment time before submitting.');
      setStep(2);
      return;
    }

    const appointmentTime = /^\d{2}:\d{2}$/.test(values.appointment_time)
      ? `${values.appointment_time}:00`
      : values.appointment_time;
    setSubmitting(true);
    try {
      const { data } = await api.post('/appointments', {
        ...(patientId ? { patient_id: patientId } : {}),
        patient: {
          full_name: values.full_name,
          phone: values.phone,
          email: values.email || null,
          date_of_birth: values.date_of_birth || null,
          gender: values.gender,
          address: values.address,
          city: values.city || null,
          state: values.state || null,
          country: values.country || null,
        },
        department_id: Number(values.department_id),
        doctor_id: Number(values.doctor_id),
        appointment_date: values.appointment_date,
        appointment_time: appointmentTime,
        appointment_type: values.appointment_type,
        consultation_mode: values.consultation_mode,
        complaint: values.complaint,
        symptoms: values.symptoms,
        problem_duration: values.problem_duration,
        medical_history: values.medical_history,
        medications: values.medications,
        allergies: values.allergies,
      });
      setBookingResult(data);
    } catch (err) {
      const message = getBookingErrorMessage(err);
      setError(message);
      if (err.response?.status === 409 && /slot|booked/i.test(message)) {
        setStep(2);
        setSlots([]);
        setSlotError('');
        setLoadingSlots(true);
        try {
          const { data } = await api.get('/appointments/available-slots', {
            params: { doctor_id: values.doctor_id, appointment_date: values.appointment_date },
          });
          setSlots(data);
        } catch (refreshError) {
          setSlotError(refreshError.response?.data?.detail || 'Could not refresh available time slots');
        } finally {
          setLoadingSlots(false);
        }
      }
    } finally {
      setSubmitting(false);
    }
  };

  const filteredDoctors = doctors.filter((doctor) => {
    if (departmentId && doctor.department_id !== Number(departmentId)) return false;
    if (preferredDoctorGender && doctor.gender !== preferredDoctorGender) return false;
    if (consultationMode !== 'In-person') return true;
    if (!doctor.is_available || !hasPatientLocation) return false;
    return ['city', 'state', 'country'].every((field) => (
      String(doctor[field] || '').trim().toLowerCase()
      === String(watch(field) || '').trim().toLowerCase()
    ));
  });
  const selectedDepartment = departments.find((department) => department.id === Number(departmentId));
  const selectedDoctor = doctors.find((doctor) => doctor.id === Number(doctorId));
  const formatFee = (fee, currency) => formatCurrency(fee, currency, preferences.locale);
  const doctorCurrency = selectedDoctor?.consultation_fee_currency || 'INR';
  const patientCountryCurrency = currencyForRegion(findCountry(patientCountry)?.code);
  const patientCurrency = user?.role === 'Patient'
    ? preferences.currency || 'USD'
    : patientCountryCurrency || preferences.currency || 'USD';

  useEffect(() => {
    if (!selectedDoctor || doctorCurrency === patientCurrency) {
      setExchangeRate(null);
      setExchangeRateError('');
      setExchangeRateLoading(false);
      return undefined;
    }

    const controller = new AbortController();
    let active = true;
    setExchangeRate(null);
    setExchangeRateError('');
    setExchangeRateLoading(true);
    fetchLatestExchangeRate(doctorCurrency, patientCurrency, controller.signal)
      .then((rate) => {
        if (active) setExchangeRate(rate);
      })
      .catch((error) => {
        if (active && error.name !== 'AbortError') {
          setExchangeRateError('Could not load a conversion rate. The doctor’s fee is still shown in its original currency.');
        }
      })
      .finally(() => {
        if (active) setExchangeRateLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [selectedDoctor?.id, doctorCurrency, patientCurrency]);

  const renderFeeQuote = () => {
    if (!selectedDoctor) return null;
    const sourceLabel = selectedDoctor.country
      ? `Doctor’s fee — ${selectedDoctor.country} (${doctorCurrency})`
      : `Doctor’s fee (${doctorCurrency})`;
    const patientLabel = user?.role === 'Patient'
      ? `Approx. in your preferred currency (${patientCurrency})`
      : patientCountryCurrency
        ? `Approx. patient amount — ${patientCountry} (${patientCurrency})`
        : `Approx. in selected currency (${patientCurrency})`;

    return (
      <>
        <div className="consultation-fee-amount">
          <span>{sourceLabel}</span>
          <strong>{formatFee(selectedDoctor.consultation_fee, doctorCurrency)}</strong>
        </div>
        {doctorCurrency !== patientCurrency && (
          <div className="consultation-fee-amount">
            <span>{patientLabel}</span>
            <strong>
              {exchangeRateLoading
                ? 'Loading rate…'
                : exchangeRate
                  ? formatFee(selectedDoctor.consultation_fee * exchangeRate.rate, patientCurrency)
                  : 'Unavailable'}
            </strong>
          </div>
        )}
        {exchangeRate && (
          <p className="consultation-fee-note">
            Latest reference rate dated {formatDate(exchangeRate.date, preferences.locale)}. The converted amount is an estimate; the doctor’s fee remains {doctorCurrency}.
          </p>
        )}
        {doctorCurrency === patientCurrency && (
          <p className="consultation-fee-note">The doctor’s fee is already in the patient’s selected currency.</p>
        )}
        {exchangeRateError && <p className="consultation-fee-error" role="status">{exchangeRateError}</p>}
      </>
    );
  };

  if (bookingResult) {
    return (
      <section className="panel booking-success">
        <div className="success-mark" aria-hidden="true">✓</div>
        <span className="eyebrow">Appointment request received</span>
        <h1>Appointment request sent</h1>
        <p>Your appointment request has been submitted. Its current status is <strong>{bookingResult.status}</strong>.</p>
        <div className="booking-id">
          <span>Booking ID</span>
          <strong>{bookingResult.booking_id}</strong>
        </div>
        <div className="booking-id">
          <span>Patient ID</span>
          <strong>{bookingResult.patient_code}</strong>
        </div>
        <div className="consultation-fee booking-success-fee" aria-live="polite">
          {renderFeeQuote()}
        </div>
        <div className="booking-success-details">
          <span>{formatDate(bookingResult.appointment_date, preferences.locale)}</span>
          <span>{formatTime(bookingResult.appointment_time, preferences.locale)}</span>
        </div>
        <Link className="primary-btn success-link" to="/appointments">View appointments</Link>
      </section>
    );
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (step === 4) void handleSubmit(submit)();
      }}
    >
      <div className="page-heading">
        <div><span className="eyebrow">New visit</span><h1>Book an appointment</h1></div>
      </div>
      <div className="stepper" aria-label="Appointment booking progress">
        {['Patient details', 'Visit details', 'Health details', 'Review'].map((label, index) => (
          <div key={label} className={`booking-step ${step >= index + 1 ? 'active' : ''}`}>
            <span className="booking-step-number">{index + 1}</span>
            <span className="booking-step-label">{label}</span>
          </div>
        ))}
      </div>
      {error && <div className="alert error">{error}</div>}
      <section className="panel form-panel">
        {step === 1 && (
          <div className="form-grid">
            <input
              type="hidden"
              {...register('phone', {
                required: 'Enter a phone number',
                validate: (value) => validateInternationalPhoneNumber(value, patientCountry),
              })}
            />
            <div className="patient-autocomplete">
              <label htmlFor="patient-full-name">Patient full name</label>
              <input
                id="patient-full-name"
                required
                autoComplete="off"
                role="combobox"
                aria-autocomplete="list"
                aria-expanded={!isPatientAccount && showPatientSuggestions && patientName.trim().length > 0}
                aria-controls={!isPatientAccount ? 'patient-suggestions' : undefined}
                {...register('full_name', {
                  required: 'Enter the patient name',
                  onChange: () => setShowPatientSuggestions(true),
                })}
                onFocus={() => setShowPatientSuggestions(true)}
              />
              {errors.full_name && <span className="field-error">{errors.full_name.message}</span>}
              {!isPatientAccount && showPatientSuggestions && patientName.trim().length > 0 && (
                <div id="patient-suggestions" className="patient-suggestions" role="listbox" aria-label="Registered patients">
                  {patientMatches.length ? patientMatches.map((patient) => (
                    <button
                      type="button"
                      role="option"
                      aria-selected={patient.id === patientId}
                      key={patient.id}
                      onClick={() => {
                        setPatientId(patient.id);
                        setValue('full_name', patient.full_name);
                        setValue('phone', patient.phone || '');
                        setValue('email', patient.email || '');
                        setValue('date_of_birth', patient.date_of_birth || '');
                        setValue('gender', patient.gender || '');
                        setValue('address', patient.address || '');
                        setValue('city', patient.city || '');
                        setValue('state', patient.state || '');
                        setValue('country', patient.country || getCountryFromPhone(patient.phone));
                        setValue('doctor_id', '');
                        setValue('appointment_time', '');
                        setShowPatientSuggestions(false);
                      }}
                    >
                      <strong>{patient.full_name}</strong>
                      <span>{patient.phone || 'No phone number'}</span>
                    </button>
                  )) : (
                    <p>No matching patient found. You can continue with a new patient.</p>
                  )}
                </div>
              )}
              {isPatientAccount ? (
                <span className="patient-form-hint">Your saved patient details are pre-filled and can be edited.</span>
              ) : patientId ? (
                <div className="patient-selection">
                  <span>Editing a saved patient record. Details below are editable.</span>
                  <button type="button" onClick={() => setPatientId(null)}>Use as a new patient</button>
                </div>
              ) : (
                <span className="patient-form-hint">Search a saved patient by name, or enter details for a new patient.</span>
              )}
            </div>
            <label>Date of birth<input type="date" {...register('date_of_birth')} /></label>
            <label>Gender
              <select {...register('gender')}>
                <option value="">Select gender</option>
                <option>Male</option>
                <option>Female</option>
                <option>Other</option>
              </select>
            </label>
            <CountrySelect
              id="booking-country"
              value={patientCountry}
              required
              onChange={changeBookingCountry}
            />
            {errors.country && <span className="field-error">{errors.country.message}</span>}
            <input type="hidden" {...register('country', { required: 'Select a country' })} />
            <InternationalPhoneInput
              country={patientCountry}
              phone={patientPhone}
              required
              onChange={changeBookingPhone}
            />
            {errors.phone && <span className="field-error">{errors.phone.message}</span>}
            <label>Email address<input type="email" {...register('email')} /></label>
            <label className="span-2">Address<textarea {...register('address')} /></label>
            <label>City<input maxLength={100} autoComplete="address-level2" {...register('city', { onChange: clearInPersonSelection })} /></label>
            <label>State or province<input maxLength={100} autoComplete="address-level1" {...register('state', { onChange: clearInPersonSelection })} /></label>
          </div>
        )}
        {step === 2 && (
          <div className="form-grid">
            <label>Consultation mode
              <select {...register('consultation_mode', {
                onChange: () => {
                  setValue('doctor_id', '');
                  setValue('appointment_time', '');
                },
              })}>
                <option>In-person</option><option>Online</option>
              </select>
            </label>
            <label>Department
              <select
                required
                {...register('department_id', {
                  required: 'Select a department',
                  onChange: () => setValue('doctor_id', ''),
                })}
                disabled={loadingDirectory}
              >
                <option value="">Select department</option>
                {departments.map((department) => (
                  <option key={department.id} value={department.id}>{department.name}</option>
                ))}
              </select>
              {errors.department_id && <span className="field-error">{errors.department_id.message}</span>}
            </label>
            <label>Preferred doctor gender
              <select
                {...register('preferred_doctor_gender', {
                  onChange: () => {
                    setValue('doctor_id', '');
                    setValue('appointment_time', '');
                  },
                })}
              >
                <option value="">No preference</option>
                <option value="Male">Male doctor</option>
                <option value="Female">Female doctor</option>
              </select>
            </label>
            <label>Preferred doctor
              <select
                required
                {...register('doctor_id', { required: 'Select a doctor' })}
                disabled={loadingDirectory || !departmentId || (consultationMode === 'In-person' && !hasPatientLocation)}
              >
                <option value="">
                  {consultationMode === 'In-person' && !hasPatientLocation
                    ? 'Enter patient city, state, and country first'
                    : !departmentId
                      ? 'Select a department first'
                      : filteredDoctors.length ? 'Select doctor' : 'No matching doctors available'}
                </option>
                {filteredDoctors.map((doctor) => (
                  <option key={doctor.id} value={doctor.id}>{doctor.full_name}</option>
                ))}
              </select>
              {errors.doctor_id && <span className="field-error">{errors.doctor_id.message}</span>}
              {consultationMode === 'In-person' && !hasPatientLocation && (
                <span className="patient-form-hint">Add the patient’s city, state or province, and country in the patient details step.</span>
              )}
              {departmentId && preferredDoctorGender && !filteredDoctors.length
                && !(consultationMode === 'In-person' && !hasPatientLocation) && (
                <span className="patient-form-hint">
                  No {preferredDoctorGender.toLowerCase()} doctors match the current department and availability. Choose No preference or another gender.
                </span>
              )}
            </label>
            <label>Appointment date
              <input
                type="date"
                min={minDate}
                required
                {...register('appointment_date', { required: 'Choose an appointment date' })}
              />
              {errors.appointment_date && <span className="field-error">{errors.appointment_date.message}</span>}
            </label>
            {selectedDoctor && (
              <div className="consultation-fee span-2" aria-live="polite">
                {renderFeeQuote()}
              </div>
            )}
            <fieldset className="slot-fieldset">
              <legend>Choose an available time</legend>
              {!doctorId || !appointmentDate ? (
                <p className="slot-hint">Select a doctor and date to see available times.</p>
              ) : loadingSlots ? (
                <p className="slot-hint">Loading available times...</p>
              ) : slotError ? (
                <p className="slot-hint" role="status">{slotError}</p>
              ) : slots.length ? (
                <div className="slot-grid">
                  {slots.map((slot) => (
                    <label
                      className={`slot-option ${slot.status !== 'available' ? `slot-${slot.status}` : ''}`}
                      key={slot.time}
                    >
                      <input
                        type="radio"
                        value={slot.time}
                        disabled={slot.status !== 'available'}
                        {...register('appointment_time', { required: 'Select an available time' })}
                      />
                      <span>
                        {formatTime(slot.time, preferences.locale)}
                        {slot.status !== 'available' && ` · ${slot.status === 'booked' ? 'Booked' : 'Unavailable'}`}
                      </span>
                    </label>
                  ))}
                </div>
              ) : (
                <p className="slot-hint">No slots remain for this date. Choose another date or ask the clinic for help.</p>
              )}
              {errors.appointment_time && <span className="field-error">{errors.appointment_time.message}</span>}
            </fieldset>
            <label>Appointment type
              <select {...register('appointment_type')}>
                <option>New Consultation</option><option>Follow-up</option><option>Emergency</option>
              </select>
            </label>
          </div>
        )}
        {step === 3 && (
          <div className="form-grid">
            <label className="span-2">Main complaint
              <textarea required {...register('complaint', { required: 'Describe the main complaint' })} />
              {errors.complaint && <span className="field-error">{errors.complaint.message}</span>}
            </label>
            <label className="span-2">Symptoms description<textarea {...register('symptoms')} /></label>
            <label>Duration<input {...register('problem_duration')} /></label>
            <label>Current medications<input {...register('medications')} /></label>
            <label>Medical history<textarea {...register('medical_history')} /></label>
            <label>Allergies<textarea {...register('allergies')} /></label>
          </div>
        )}
        {step === 4 && (
          <div className="booking-review">
            <h2>Review appointment</h2>
            <dl>
              <div><dt>Patient</dt><dd>{watch('full_name')}</dd></div>
              <div><dt>Department</dt><dd>{selectedDepartment?.name || '—'}</dd></div>
              <div><dt>Doctor</dt><dd>{selectedDoctor?.full_name || '—'}</dd></div>
              <div><dt>Date</dt><dd>{appointmentDate ? formatDate(appointmentDate, preferences.locale) : '—'}</dd></div>
              <div><dt>Time</dt><dd>{appointmentTime ? formatTime(appointmentTime, preferences.locale) : '—'}</dd></div>
              <div><dt>Type</dt><dd>{appointmentType}</dd></div>
              <div><dt>Mode</dt><dd>{consultationMode}</dd></div>
            </dl>
            {selectedDoctor && (
              <div className="consultation-fee booking-review-fee" aria-live="polite">
                {renderFeeQuote()}
              </div>
            )}
            <p className="slot-hint">The request will show as Pending until the clinic confirms it.</p>
          </div>
        )}
        <div className="form-actions">
          {step > 1 && (
            <button type="button" className="secondary-btn" onClick={() => setStep((current) => current - 1)}>
              Back
            </button>
          )}
          <button
            key={step < 4 ? 'continue' : 'confirm'}
            type="button"
            className="primary-btn"
            disabled={step < 4 ? loadingDirectory || loadingSlots : submitting}
            onClick={step < 4 ? continueToNextStep : () => void handleSubmit(submit)()}
          >
            {step < 4 ? 'Continue' : submitting ? 'Submitting...' : 'Confirm booking'}
          </button>
        </div>
      </section>
    </form>
  );
}
