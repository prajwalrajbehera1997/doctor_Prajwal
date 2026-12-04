import { ArrowLeft, CalendarClock } from 'lucide-react';
import { Link } from 'react-router-dom';
import WeeklyScheduleEditor from '../components/WeeklyScheduleEditor';

export default function WeeklyAvailability() {
  return (
    <div className="weekly-availability-page">
      <div className="page-heading availability-page-heading">
        <div>
          <span className="eyebrow">Schedule management</span>
          <h1>Weekly availability</h1>
          <p>Manage the recurring hours patients can book with you.</p>
        </div>
        <Link className="secondary-btn dashboard-back-link" to="/dashboard">
          <ArrowLeft size={16} /> Back to dashboard
        </Link>
      </div>

      <section className="availability-note">
        <span className="availability-note-icon"><CalendarClock size={20} /></span>
        <p>Only enabled days appear in appointment booking. Set hours approved by your clinic; changes update future available slots.</p>
      </section>

      <WeeklyScheduleEditor
        endpoint="/doctors/me/schedules"
        title="Your recurring hours"
        description="Enable the days you work, then set your hours and appointment length."
      />
    </div>
  );
}
