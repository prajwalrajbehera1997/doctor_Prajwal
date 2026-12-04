import { useEffect, useState } from 'react';
import { api } from '../services/api';

const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

function makeRows(schedules = []) {
  const savedByWeekday = new Map(schedules.map((schedule) => [schedule.weekday, schedule]));
  return weekdays.map((_, weekday) => {
    const schedule = savedByWeekday.get(weekday);
    return {
      weekday,
      is_active: schedule?.is_active || false,
      start_time: schedule?.start_time?.slice(0, 5) || '09:00',
      end_time: schedule?.end_time?.slice(0, 5) || '17:00',
      appointment_duration: schedule?.appointment_duration || 30,
    };
  });
}

export default function WeeklyScheduleEditor({
  endpoint,
  title = 'Weekly availability',
  description = 'Set the days and hours when you accept appointments.',
  onClose,
}) {
  const [rows, setRows] = useState(() => makeRows());
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    api.get(endpoint)
      .then(({ data }) => {
        if (active) setRows(makeRows(data));
      })
      .catch((err) => {
        if (active) setError(err.response?.data?.detail || 'Could not load the weekly schedule.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [endpoint]);

  const updateRow = (weekday, updates) => {
    setRows((current) => current.map((row) => (
      row.weekday === weekday ? { ...row, ...updates } : row
    )));
  };

  const save = async (event) => {
    event.preventDefault();
    setError('');
    setSuccess('');
    setSaving(true);
    try {
      await api.put(endpoint, rows);
      setSuccess(
        'Weekly availability saved. Future Pending and Confirmed appointments outside the new hours are moved where possible, with their statuses preserved. Portal patients are notified; staff are alerted if a patient needs follow-up or no replacement slot is available.',
      );
    } catch (err) {
      setError(err.response?.data?.detail || 'Could not save your weekly schedule.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="panel form-panel schedule-editor">
      <div className="schedule-heading">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        {onClose && (
          <button className="secondary-btn" type="button" onClick={onClose} disabled={saving}>
            Close
          </button>
        )}
      </div>
      {error && <div className="alert error">{error}</div>}
      {success && <div className="alert success">{success}</div>}
      {loading ? <div className="loading">Loading schedule...</div> : (
        <form onSubmit={save}>
          <div className="weekly-schedule">
            {rows.map((row) => (
              <div className="schedule-row" key={row.weekday}>
                <label className="schedule-day-toggle">
                  <input
                    type="checkbox"
                    checked={row.is_active}
                    onChange={(event) => updateRow(row.weekday, { is_active: event.target.checked })}
                  />
                  <strong>{weekdays[row.weekday]}</strong>
                </label>
                {row.is_active ? (
                  <>
                    <label>Start time<input type="time" required value={row.start_time} onChange={(event) => updateRow(row.weekday, { start_time: event.target.value })} /></label>
                    <label>End time<input type="time" required value={row.end_time} onChange={(event) => updateRow(row.weekday, { end_time: event.target.value })} /></label>
                    <label>Slot length
                      <select value={row.appointment_duration} onChange={(event) => updateRow(row.weekday, { appointment_duration: Number(event.target.value) })}>
                        {[15, 20, 30, 60].map((minutes) => <option key={minutes} value={minutes}>{minutes} minutes</option>)}
                      </select>
                    </label>
                  </>
                ) : <span className="schedule-disabled">Not scheduled</span>}
              </div>
            ))}
          </div>
          <div className="form-actions">
            {onClose && (
              <button className="secondary-btn" type="button" onClick={onClose} disabled={saving}>
                Cancel
              </button>
            )}
            <button className="primary-btn" type="submit" disabled={saving}>
              {saving ? 'Saving...' : 'Save schedule'}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
