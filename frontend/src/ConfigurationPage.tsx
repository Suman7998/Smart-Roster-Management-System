import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarDays, Plus, Settings2 } from 'lucide-react'
import { api, post } from './api'
import { useAuth } from './auth'
import './configuration.css'

type Item = { id: string; name: string; code?: string; active?: boolean; [key: string]: unknown }
type Relation = { id: string; brand?: Item; process?: Item; calendar_days?: number[] | null; holiday_policy?: string | null; default_shift_id?: string | null; active: boolean }
type Shift = { id: string; code: string; name: string; start_time: string; end_time: string; break_minutes: number; duration_hours: number; active: boolean }
type Coverage = { id: string; brand_process_id: string; weekday: number | null; date: string | null; min_staff: number; max_staff: number | null; shift_id: string | null }
type Exception = { id: string; brand_process_id: string; date: string; is_open: boolean; min_staff: number; shift_id: string | null; approved: boolean }

const weekdays = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

export default function ConfigurationPage() {
  const client = useQueryClient()
  const { user } = useAuth()
  const canManage = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const { data: brands = [] } = useQuery({ queryKey: ['brands'], queryFn: () => api<Item[]>('/brands') })
  const { data: processes = [] } = useQuery({ queryKey: ['processes'], queryFn: () => api<Item[]>('/processes') })
  const { data: shifts = [] } = useQuery({ queryKey: ['shifts'], queryFn: () => api<Shift[]>('/shifts') })
  const { data: relations = [] } = useQuery({ queryKey: ['brand-processes'], queryFn: () => api<Relation[]>('/brand-processes') })
  const { data: coverage = [] } = useQuery({ queryKey: ['coverage-requirements'], queryFn: () => api<Coverage[]>('/coverage-requirements') })
  const { data: exceptions = [] } = useQuery({ queryKey: ['calendar-exceptions'], queryFn: () => api<Exception[]>('/calendar-exceptions') })
  const [message, setMessage] = useState('')
  const [relationForm, setRelationForm] = useState({ brand_id: '', process_id: '', calendar_days: '0,1,2,3,4', holiday_policy: 'closed', default_shift_id: '' })
  const [coverageForm, setCoverageForm] = useState({ brand_process_id: '', weekday: '0', date: '', min_staff: '1', max_staff: '', shift_id: '' })
  const [exceptionForm, setExceptionForm] = useState({ brand_process_id: '', date: '', is_open: true, min_staff: '1', shift_id: '', approved: true })
  const [shiftForm, setShiftForm] = useState({ code: '', name: '', start_time: '09:00', end_time: '17:00', break_minutes: '60' })

  const refresh = async () => {
    await Promise.all([
      client.invalidateQueries({ queryKey: ['shifts'] }),
      client.invalidateQueries({ queryKey: ['brand-processes'] }),
      client.invalidateQueries({ queryKey: ['coverage-requirements'] }),
      client.invalidateQueries({ queryKey: ['calendar-exceptions'] }),
      client.invalidateQueries({ queryKey: ['assignments'] }),
    ])
  }
  const save = async (work: () => Promise<unknown>) => {
    setMessage('')
    try { await work(); await refresh(); setMessage('Saved successfully.') }
    catch (error) { setMessage((error as Error).message) }
  }
  const relationName = (id: string) => {
    const relation = relations.find(item => item.id === id)
    return `${relation?.brand?.name || 'Brand'} · ${relation?.process?.name || 'Process'}`
  }
  const removeRule = async (path: string) => {
    if (!window.confirm('Remove this rule? Existing roster versions stay unchanged.')) return
    await save(() => api(path, { method: 'DELETE' }))
  }

  return <>
    <div className="page-heading"><div><div className="eyebrow">OPERATING CONFIGURATION</div><h1>Coverage & calendars</h1><p>Set shifts, process calendars, staffing minimums and date exceptions used by the optimizer.</p></div></div>
    {message && <div className={message === 'Saved successfully.' ? 'success-banner' : 'error-banner'} role="status">{message}</div>}

    {canManage && <section className="configuration-grid">
      <div className="card create-card"><div className="card-head"><div><div className="eyebrow">SHIFT DEFINITIONS</div><h3>Add a shift</h3></div><Settings2 size={18} /></div><form className="record-form" onSubmit={event => { event.preventDefault(); void save(async () => { await post('/shifts', { ...shiftForm, break_minutes: Number(shiftForm.break_minutes) }); setShiftForm({ code: '', name: '', start_time: '09:00', end_time: '17:00', break_minutes: '60' }) }) }}>
        <label>Code<input required value={shiftForm.code} onChange={event => setShiftForm(form => ({ ...form, code: event.target.value }))} /></label><label>Name<input required value={shiftForm.name} onChange={event => setShiftForm(form => ({ ...form, name: event.target.value }))} /></label><label>Start<input required type="time" value={shiftForm.start_time} onChange={event => setShiftForm(form => ({ ...form, start_time: event.target.value }))} /></label><label>End<input required type="time" value={shiftForm.end_time} onChange={event => setShiftForm(form => ({ ...form, end_time: event.target.value }))} /></label><label>Break minutes<input required type="number" min="0" max="240" value={shiftForm.break_minutes} onChange={event => setShiftForm(form => ({ ...form, break_minutes: event.target.value }))} /></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> Save shift</button></div>
      </form></div>

      <div className="card create-card"><div className="card-head"><div><div className="eyebrow">BRAND · PROCESS CALENDAR</div><h3>Link a process to a brand</h3></div><CalendarDays size={18} /></div><form className="record-form" onSubmit={event => { event.preventDefault(); void save(async () => { await post('/brand-processes', { ...relationForm, calendar_days: relationForm.calendar_days ? relationForm.calendar_days.split(',').map(value => Number(value.trim())) : null, default_shift_id: relationForm.default_shift_id || null }); setRelationForm({ brand_id: '', process_id: '', calendar_days: '0,1,2,3,4', holiday_policy: 'closed', default_shift_id: '' }) }) }}>
        <label>Brand<select required value={relationForm.brand_id} onChange={event => setRelationForm(form => ({ ...form, brand_id: event.target.value }))}><option value="">Choose brand</option>{brands.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Process<select required value={relationForm.process_id} onChange={event => setRelationForm(form => ({ ...form, process_id: event.target.value }))}><option value="">Choose process</option>{processes.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label>Open weekdays<input value={relationForm.calendar_days} placeholder="Blank inherits brand days" onChange={event => setRelationForm(form => ({ ...form, calendar_days: event.target.value }))} /><small>0=Monday … 6=Sunday. Blank inherits the brand calendar.</small></label><label>Holiday operations<select value={relationForm.holiday_policy} onChange={event => setRelationForm(form => ({ ...form, holiday_policy: event.target.value }))}><option value="closed">Closed · no holiday work</option><option value="open">Mandatory · normal coverage</option><option value="reduced">Mandatory · reduced coverage</option><option value="optional">Optional · up to configured coverage</option></select><small>Set a date-specific coverage rule for custom holiday staffing and shifts.</small></label><label>Default shift<select value={relationForm.default_shift_id} onChange={event => setRelationForm(form => ({ ...form, default_shift_id: event.target.value }))}><option value="">Choose later</option>{shifts.filter(item => item.active).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> Link process</button></div>
      </form></div>

      <div className="card create-card"><div className="card-head"><div><div className="eyebrow">MINIMUM COVERAGE</div><h3>Add a staffing requirement</h3></div><CalendarDays size={18} /></div><form className="record-form" onSubmit={event => { event.preventDefault(); void save(async () => { await post('/coverage-requirements', { ...coverageForm, weekday: coverageForm.date || coverageForm.weekday === '' ? null : Number(coverageForm.weekday), date: coverageForm.date || null, min_staff: Number(coverageForm.min_staff), max_staff: coverageForm.max_staff ? Number(coverageForm.max_staff) : null, shift_id: coverageForm.shift_id || null }); setCoverageForm({ brand_process_id: '', weekday: '0', date: '', min_staff: '1', max_staff: '', shift_id: '' }) }) }}>
        <label>Brand · process<select required value={coverageForm.brand_process_id} onChange={event => setCoverageForm(form => ({ ...form, brand_process_id: event.target.value }))}><option value="">Choose brand process</option>{relations.filter(item => item.active).map(item => <option key={item.id} value={item.id}>{item.brand?.name} · {item.process?.name}</option>)}</select></label><label>Specific date (optional)<input type="date" value={coverageForm.date} onChange={event => setCoverageForm(form => ({ ...form, date: event.target.value }))} /></label>{!coverageForm.date && <label>Weekday or default<select value={coverageForm.weekday} onChange={event => setCoverageForm(form => ({ ...form, weekday: event.target.value }))}><option value="">Every open day</option>{weekdays.map((day, index) => <option key={day} value={index}>{day}</option>)}</select></label>}<label>Minimum staff<input required type="number" min="0" value={coverageForm.min_staff} onChange={event => setCoverageForm(form => ({ ...form, min_staff: event.target.value }))} /></label><label>Maximum staff (optional)<input type="number" min="1" value={coverageForm.max_staff} onChange={event => setCoverageForm(form => ({ ...form, max_staff: event.target.value }))} /></label><label>Shift (optional)<select value={coverageForm.shift_id} onChange={event => setCoverageForm(form => ({ ...form, shift_id: event.target.value }))}><option value="">Use default shift</option>{shifts.filter(item => item.active).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> Add coverage</button></div>
      </form></div>

      <div className="card create-card"><div className="card-head"><div><div className="eyebrow">DATE OVERRIDE</div><h3>Open or close a process date</h3></div><CalendarDays size={18} /></div><form className="record-form" onSubmit={event => { event.preventDefault(); void save(async () => { await post('/calendar-exceptions', { ...exceptionForm, min_staff: Number(exceptionForm.min_staff), shift_id: exceptionForm.shift_id || null }); setExceptionForm({ brand_process_id: '', date: '', is_open: true, min_staff: '1', shift_id: '', approved: true }) }) }}>
        <label>Brand · process<select required value={exceptionForm.brand_process_id} onChange={event => setExceptionForm(form => ({ ...form, brand_process_id: event.target.value }))}><option value="">Choose brand process</option>{relations.map(item => <option key={item.id} value={item.id}>{item.brand?.name} · {item.process?.name}</option>)}</select></label><label>Date<input required type="date" value={exceptionForm.date} onChange={event => setExceptionForm(form => ({ ...form, date: event.target.value }))} /></label><label>Operating status<select value={String(exceptionForm.is_open)} onChange={event => setExceptionForm(form => ({ ...form, is_open: event.target.value === 'true' }))}><option value="true">Open</option><option value="false">Closed</option></select></label><label>Minimum staff<input type="number" min="0" value={exceptionForm.min_staff} onChange={event => setExceptionForm(form => ({ ...form, min_staff: event.target.value }))} /></label><label>Shift override (optional)<select value={exceptionForm.shift_id} onChange={event => setExceptionForm(form => ({ ...form, shift_id: event.target.value }))}><option value="">Use normal shift</option>{shifts.filter(item => item.active).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label><label className="checkbox-label"><input type="checkbox" checked={exceptionForm.approved} onChange={event => setExceptionForm(form => ({ ...form, approved: event.target.checked }))} /> Approved for roster generation</label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> Save date override</button></div>
      </form></div>
    </section>}

    <section className="configuration-grid">
      <div className="card directory-card"><div className="directory-tools"><div><b>Shift catalog</b><span>Net paid time subtracts each shift's break</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Code</th><th>Shift</th><th>Hours</th><th>Status</th></tr></thead><tbody>{shifts.map(item => <tr key={item.id}><td>{item.code}</td><td>{item.name}<small className="table-sub">{item.start_time}–{item.end_time} · {item.break_minutes}m break</small></td><td>{item.duration_hours.toFixed(1)}</td><td>{item.active ? 'Active' : 'Inactive'}</td></tr>)}</tbody></table></div></div>
      <div className="card directory-card"><div className="directory-tools"><div><b>Brand-process calendars</b><span>Blank process days inherit the brand's weekly calendar</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Brand</th><th>Process</th><th>Open days</th><th>Holiday policy</th><th>Status</th></tr></thead><tbody>{relations.map(item => <tr key={item.id}><td>{item.brand?.name}</td><td>{item.process?.name}</td><td>{item.calendar_days?.map(day => weekdays[day]?.slice(0, 3)).join(', ') || 'Inherit brand'}</td><td>{item.holiday_policy || 'Inherit brand'}</td><td>{item.active ? 'Active' : 'Inactive'}</td></tr>)}</tbody></table>{canManage && <div className="rule-list">{relations.filter(item => item.active).map(item => <button className="small-button danger" key={item.id} onClick={() => void save(() => post(`/brand-processes/${item.id}/deactivate`, {}))}>Deactivate {item.brand?.name} · {item.process?.name}</button>)}</div>}</div></div>
      <div className="card directory-card"><div className="directory-tools"><div><b>Coverage requirements</b><span>Date rules override weekday rules, which override the every-open-day default</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Brand · process</th><th>When</th><th>Minimum</th><th>Maximum</th><th>Shift</th>{canManage && <th>Action</th>}</tr></thead><tbody>{coverage.map(item => <tr key={item.id}><td>{relationName(item.brand_process_id)}</td><td>{item.date || (item.weekday === null ? 'Every open day' : weekdays[item.weekday])}</td><td>{item.min_staff}</td><td>{item.max_staff ?? '—'}</td><td>{shifts.find(shift => shift.id === item.shift_id)?.name || 'Default'}</td>{canManage && <td><button className="small-button danger" onClick={() => void removeRule(`/coverage-requirements/${item.id}`)}>Remove</button></td>}</tr>)}</tbody></table>{!coverage.length && <div className="empty-inline">No minimum staffing requirements configured yet.</div>}</div></div>
      <div className="card directory-card"><div className="directory-tools"><div><b>Calendar exceptions</b><span>Approved date overrides are used by the solver</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Brand · process</th><th>Date</th><th>Status</th><th>Minimum</th><th>Approval</th>{canManage && <th>Action</th>}</tr></thead><tbody>{exceptions.map(item => <tr key={item.id}><td>{relationName(item.brand_process_id)}</td><td>{item.date}</td><td>{item.is_open ? 'Open' : 'Closed'}</td><td>{item.min_staff}</td><td>{item.approved ? 'Approved' : 'Pending'}</td>{canManage && <td><button className="small-button danger" onClick={() => void removeRule(`/calendar-exceptions/${item.id}`)}>Remove</button></td>}</tr>)}</tbody></table>{!exceptions.length && <div className="empty-inline">No date exceptions configured yet.</div>}</div></div>
    </section>
  </>
}
