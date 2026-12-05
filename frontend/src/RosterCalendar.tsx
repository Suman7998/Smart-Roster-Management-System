import { useMemo, useState } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import './roster-calendar.css'

type Employee = { id: string; full_name?: string; employee_code?: string; weekly_off_days?: number[]; active?: boolean; status?: string }
type Linked = { id?: string; name?: string }
type AssignmentEmployee = { id?: string; full_name: string; employee_code?: string; pod_id?: string | null }
type Assignment = { id: string; employee_id: string; date: string; employee?: AssignmentEmployee; pod?: Linked | null; brand?: Linked; process?: Linked; shift?: Linked }
type Conflict = Record<string, unknown> & { date?: string; severity?: string; type?: string; description?: string }
type Leave = { employee_id: string; start_date: string; end_date: string; status: string; leave_type?: string }
type Holiday = { date: string; name: string; region?: string }
type Shift = { id: string; name: string }

type Props = {
  year: number
  month: number
  assignments: Assignment[]
  conflicts: Conflict[]
  employees: Employee[]
  leaves: Leave[]
  holidays: Holiday[]
  shifts: Shift[]
  shiftFilter: string
  onShiftFilter: (value: string) => void
  statusFilter: string
  onStatusFilter: (value: string) => void
  onPreviousMonth: () => void
  onNextMonth: () => void
  hasRoster: boolean
}

const weekDays = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

function isoDate(year: number, month: number, day: number) {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

export default function RosterCalendar({ year, month, assignments, conflicts, employees, leaves, holidays, shifts, shiftFilter, onShiftFilter, statusFilter, onStatusFilter, onPreviousMonth, onNextMonth, hasRoster }: Props) {
  const [savedSelection, setSavedSelection] = useState(() => isoDate(year, month, 1))
  const selectedDate = savedSelection.startsWith(`${year}-${String(month).padStart(2, '0')}-`) ? savedSelection : isoDate(year, month, 1)
  const setSelectedDate = setSavedSelection

  const days = useMemo(() => {
    const firstWeekday = new Date(year, month - 1, 1).getDay()
    const mondayOffset = (firstWeekday + 6) % 7
    const count = new Date(year, month, 0).getDate()
    return [...Array<null>(mondayOffset).fill(null), ...Array.from({ length: count }, (_, i) => i + 1)]
  }, [year, month])

  const summary = (day: number) => {
    const date = isoDate(year, month, day)
    const dayAssignments = assignments.filter(item => item.date === date && (!shiftFilter || item.shift?.id === shiftFilter))
    const dayConflicts = conflicts.filter(item => item.date === date)
    const critical = dayConflicts.filter(item => item.severity === 'critical' || item.severity === 'error')
    const dayHolidays = holidays.filter(item => item.date === date)
    const dayLeaves = leaves.filter(item => item.status === 'approved' && item.start_date <= date && item.end_date >= date)
    const weekday = (new Date(year, month - 1, day).getDay() + 6) % 7
    const weeklyOff = employees.filter(item => item.active !== false && item.status !== 'inactive' && item.weekly_off_days?.includes(weekday)).length
    const matchesFilter = statusFilter === 'all'
      || (statusFilter === 'review' && critical.length > 0)
      || (statusFilter === 'coverage' && dayConflicts.some(item => item.type === 'coverage_gap'))
      || (statusFilter === 'holiday' && dayHolidays.length > 0)
      || (statusFilter === 'leave' && dayLeaves.length > 0)
      || (statusFilter === 'weekly-off' && weeklyOff > 0)
      || (statusFilter === 'scheduled' && dayAssignments.length > 0)
      || (statusFilter === 'no-shifts' && dayAssignments.length === 0)
    return { date, dayAssignments, dayConflicts, critical, dayHolidays, dayLeaves, weeklyOff, matchesFilter }
  }

  const selected = Math.min(selectedDate ? Number(selectedDate.slice(-2)) : 1, new Date(year, month, 0).getDate())
  const selectedDay = summary(selected)
  const title = new Date(year, month - 1, 1).toLocaleDateString('en', { month: 'long', year: 'numeric' })

  return <section className="card roster-calendar" aria-label="Monthly roster calendar">
    <div className="calendar-toolbar">
      <div><div className="eyebrow">MONTH AT A GLANCE</div><h3>{title}</h3><p>Daily assignments, validation issues, holidays, approved leave, and weekly offs.</p></div>
      <div className="calendar-controls">
        <button className="icon-button" aria-label="Previous month" onClick={onPreviousMonth}><ChevronLeft size={17} /></button>
        <button className="icon-button" aria-label="Next month" onClick={onNextMonth}><ChevronRight size={17} /></button>
        <label className="compact-filter">Shift<select value={shiftFilter} onChange={event => onShiftFilter(event.target.value)}><option value="">All shifts</option>{shifts.map(shift => <option key={shift.id} value={shift.id}>{shift.name}</option>)}</select></label>
        <label className="compact-filter">Day status<select value={statusFilter} onChange={event => onStatusFilter(event.target.value)}><option value="all">All dates</option><option value="review">Needs review</option><option value="coverage">Coverage gaps</option><option value="holiday">Public holidays</option><option value="leave">Approved leave</option><option value="weekly-off">Weekly off</option><option value="scheduled">Scheduled</option><option value="no-shifts">No shifts</option></select></label>
      </div>
    </div>
    <div className="calendar-legend" aria-label="Calendar legend"><span><i className="calendar-dot covered" /> Scheduled</span><span><i className="calendar-dot warning" /> Needs review</span><span><i className="calendar-dot holiday" /> Holiday</span><span><i className="calendar-dot leave" /> Leave</span><span><i className="calendar-dot weekly-off" /> Weekly off</span></div>
    <div className="roster-month-grid" role="grid" aria-label={title}>
      {weekDays.map(day => <div className="month-weekday" role="columnheader" key={day}>{day}</div>)}
      {days.map((day, index) => {
        if (day === null) return <div className="month-empty" key={`empty-${index}`} aria-hidden="true" />
        const item = summary(day)
        const selectedClass = item.date === selectedDate ? ' day-selected' : ''
        const fadedClass = item.matchesFilter ? '' : ' day-muted'
        const tone = item.critical.length ? ' needs-review' : item.dayAssignments.length ? ' has-assignments' : ''
        return <button type="button" key={item.date} className={`month-day${tone}${selectedClass}${fadedClass}`} role="gridcell" aria-pressed={item.date === selectedDate} aria-label={`${item.date}, ${item.dayAssignments.length} assignments, ${item.critical.length} critical issues`} onClick={() => setSelectedDate(item.date)}>
          <span className="month-day-number">{day}</span>
          {item.dayAssignments.length > 0 && <span className="day-count">{item.dayAssignments.length} {item.dayAssignments.length === 1 ? 'shift' : 'shifts'}</span>}
          {item.critical.length > 0 && <span className="day-marker marker-warning">{item.critical.length} review {item.critical.length === 1 ? 'item' : 'items'}</span>}
          {item.dayHolidays.slice(0, 1).map(holiday => <span className="day-marker marker-holiday" key={holiday.name}>{holiday.name}</span>)}
          {item.dayLeaves.length > 0 && <span className="day-marker marker-leave">{item.dayLeaves.length} on leave</span>}
          {item.weeklyOff > 0 && <span className="day-marker marker-weekly-off">{item.weeklyOff} weekly off</span>}
          {item.dayAssignments.length === 0 && item.critical.length === 0 && item.dayHolidays.length === 0 && item.dayLeaves.length === 0 && <span className="day-count day-count-empty">No shifts</span>}
        </button>
      })}
    </div>
    <div className="calendar-day-detail">
      <div className="day-detail-heading"><div><div className="eyebrow">SELECTED DAY</div><h4>{new Date(year, month - 1, selected, 12).toLocaleDateString('en', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</h4></div><span className="status-tag tag-grey">{selectedDay.dayAssignments.length} assignments</span></div>
      {!hasRoster ? <div className="empty-inline">No roster is loaded for {title}. Generate a draft or choose a saved roster below.</div> : <>
        {selectedDay.dayHolidays.map(holiday => <div className="calendar-detail-note holiday-note" key={holiday.name}>Public holiday: {holiday.name}{holiday.region ? ` · ${holiday.region}` : ''}</div>)}
        {selectedDay.dayLeaves.map(leave => <div className="calendar-detail-note leave-note" key={`${leave.employee_id}-${leave.start_date}`}>Approved {leave.leave_type || 'leave'} leave: {employees.find(item => item.id === leave.employee_id)?.full_name || 'Employee'}</div>)}
        {selectedDay.dayConflicts.map((conflict, index) => <div className={`calendar-detail-note ${conflict.severity === 'warning' ? 'leave-note' : 'conflict-note'}`} key={`${String(conflict.type)}-${index}`}><b>{String(conflict.type || 'conflict').replaceAll('_', ' ')}</b>: {String(conflict.description || 'Roster issue')}</div>)}
        {selectedDay.dayAssignments.length ? <div className="calendar-assignment-list">{selectedDay.dayAssignments.map(item => <article className="calendar-assignment" key={item.id}><span className="assignment-time">{item.shift?.name || 'Shift'}</span><span className="assignment-person"><b>{item.employee?.full_name || 'Employee'}</b><small>{item.pod?.name || 'No pod'} · {item.brand?.name || 'Brand'} / {item.process?.name || 'Process'}</small></span></article>)}</div> : <div className="empty-inline">No assignments are saved for this date.</div>}
      </>}
    </div>
  </section>
}
