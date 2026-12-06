import { useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, ArrowUpRight, Bell, CalendarDays, CheckCircle2, ChevronDown, CircleHelp, ClipboardList, Clock3, Command, Download, LayoutDashboard, LogOut, Menu, Plus, Search, Settings2, ShieldCheck, Users, X } from 'lucide-react'
import { api, getToken, patch, post, runSchedulingJob, type SchedulingJob, useSupabase } from './api'
import { useAuth } from './auth'
import ConfigurationPage from './ConfigurationPage'
import UserManagementPage from './UserManagementPage'
import RosterCalendar from './RosterCalendar'
import RosterReoptimizationPanel from './RosterReoptimizationPanel'
import RosterScopePicker from './RosterScopePicker'
import './roster-reoptimization.css'
import './roster-scope.css'
import './coverage-heatmap.css'

type Dashboard = { employees: number; brands: number; processes: number; pods: number; pending_leaves: number; latest_roster: { id: string; version_id: string; status: string; validation: { critical_count: number } } | null }
type Item = Record<string, unknown> & { id: string }
type LinkedEmployee = { id?: string; full_name: string; employee_code?: string; pod_id?: string | null }
type LinkedEntity = { id?: string; name: string }
type AssignmentRecord = { id: string; employee?: LinkedEmployee; brand?: LinkedEntity; process?: LinkedEntity; allocation_percent: number; effective_start: string; effective_end?: string | null; max_weekly_hours?: number | null; active?: boolean }
type BrandProcessRecord = { id: string; brand?: LinkedEntity; process?: LinkedEntity }
type NotificationRecord = { id: string; title: string; message: string; created_at: string; read_at: string | null }
type RosterAssignmentRecord = { id: string; employee_id: string; brand_process_id: string; shift_id: string; date: string; employee?: LinkedEmployee; pod?: LinkedEntity | null; brand?: LinkedEntity; process?: LinkedEntity; shift?: LinkedEntity }
type RosterRecord = { id: string; name: string; year: number; month: number; status: string }
type LeaveRecord = { id: string; employee_id: string; leave_type: string; start_date: string; end_date: string; reason: string; status: string }
type CompOffRecord = { id: string; employee_id: string; earned_date: string; requested_date: string; reason: string; status: string }
type AvailabilityRecord = { id: string; employee_id: string; date: string; status: string; reason: string; mandatory: boolean }
type HolidayRecord = { id: string; name: string; date: string; region: string; applies_to: string[]; active: boolean }
type ShiftRecord = { id: string; name: string }
type RosterData = { id: string; name: string; year: number; month: number; status: string; pending_approval_stage?: string | null; version: { id: string; version_number: number; solver_status: string; scope?: { brand_ids?: string[]; pod_ids?: string[] }; validation: { valid: boolean; critical_count: number; conflicts: Array<Record<string, unknown>> } }; assignments: RosterAssignmentRecord[] }
type RosterVersionOption = { id: string; version_number: number; solver_status: string; created_at: string }
type ComparedAssignment = { employee: string | null; brand: string | null; process: string | null; date: string; shift: string | null }
type RosterComparison = { summary: { added: number; removed: number; modified: number }; added: ComparedAssignment[]; removed: ComparedAssignment[]; modified: Array<{ before: ComparedAssignment; after: ComparedAssignment }> }
type RosterJobResult = { roster_id: string; version_id: string; version_number: number; solver_status: string; assignment_count: number; validation?: { valid?: boolean } }

const links = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, group: 'Workspace' },
  { to: '/employees', label: 'Employees', icon: Users, group: 'Workspace' },
  { to: '/pods', label: 'Pods', icon: Command, group: 'Workspace' },
  { to: '/brands', label: 'Brands', icon: Activity, group: 'Configuration' },
  { to: '/processes', label: 'Processes', icon: ClipboardList, group: 'Configuration' },
  { to: '/assignments', label: 'Assignments', icon: Settings2, group: 'Configuration' },
  { to: '/configuration', label: 'Coverage & calendars', icon: CalendarDays, group: 'Configuration' },
  { to: '/users', label: 'Users & roles', icon: ShieldCheck, group: 'Configuration' },
  { to: '/rosters', label: 'Roster planner', icon: CalendarDays, group: 'Planning' },
  { to: '/leave', label: 'Leave requests', icon: Clock3, group: 'Planning' },
  { to: '/comp-offs', label: 'Comp-off requests', icon: Clock3, group: 'Planning' },
  { to: '/availability', label: 'Availability', icon: CheckCircle2, group: 'Planning' },
  { to: '/holidays', label: 'Holiday calendar', icon: CalendarDays, group: 'Planning' },
  { to: '/reports', label: 'Reports', icon: Activity, group: 'Insights' },
]

function Protected({ children }: { children: React.ReactNode }) {
  const { user, ready } = useAuth()
  if (!ready) return <div className="boot-screen"><div className="brand-mark">S</div><span>Opening your workspace…</span></div>
  return user ? <>{children}</> : <Navigate to="/login" replace />
}

function Login() {
  const { user, signIn, resetPassword, updatePassword, recovery, error } = useAuth()
  const localDemo = !useSupabase()
  const nav = useNavigate()
  const [email, setEmail] = useState(localDemo ? 'manager@example.test' : '')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [recover, setRecover] = useState(false)
  const [notice, setNotice] = useState('')
  if (user && !recovery) return <Navigate to="/" replace />
  const submit = async (event: React.FormEvent) => { event.preventDefault(); setBusy(true); setNotice(''); try { if (recovery) { if (password.length < 12) throw new Error('Choose a password with at least 12 characters.'); if (password !== confirmPassword) throw new Error('The password entries do not match.'); await updatePassword(password); setPassword(''); setConfirmPassword(''); setNotice('Password updated. You can sign in with your new password.') } else if (recover) { await resetPassword(email); setNotice('If the account exists, a password reset email is on its way.'); setRecover(false) } else { await signIn(email, password); nav('/') } } catch (cause) { setNotice((cause as Error).message) } finally { setBusy(false) } }
  const formError = (!recovery && !recover ? error : '') || (notice && !notice.startsWith('If the account') && !notice.startsWith('Password updated') ? notice : '')
  return <main className="login-shell">
    <div className="login-art"><div className="login-art-top"><div className="brand-mark">S</div><span>DataStraw <b>Operations</b></span></div><div className="art-copy"><div className="eyebrow light">WORKFORCE PLANNING, IN SYNC</div><h1>Every shift.<br />Every team.<br /><em>In rhythm.</em></h1><p>Make staffing decisions with a clear view of coverage, capacity and what changes next.</p></div><div className="art-calendar"><div className="art-cal-head"><span>DECEMBER 2026</span><span className="green-dot">● &nbsp; PLANNING LIVE</span></div><div className="art-days">{['M','T','W','T','F','S','S'].map((x, i) => <span key={i}>{x}</span>)}</div><div className="art-grid">{Array.from({ length: 35 }, (_, i) => <div key={i} className={`${i % 6 === 2 ? 'cal-on' : ''} ${i === 18 ? 'cal-today' : ''}`}>{i < 1 || i > 31 ? '' : i}</div>)}</div><div className="art-legend"><span><i className="legend-dot green" /> Fully covered</span><span><i className="legend-dot amber" /> Review needed</span></div></div><div className="login-foot">SMART ROSTER MANAGEMENT <span>•</span> DESIGNED FOR OPERATIONS</div></div>
    <div className="login-main"><div className="login-form-wrap"><div className="mobile-brand"><div className="brand-mark">S</div><b>DataStraw Operations</b></div><div className="eyebrow">YOUR OPERATIONS DESK</div><h2>{recovery ? 'Choose a new password' : recover ? 'Reset your password' : 'Welcome back'}</h2><p className="muted">{recovery ? 'Use at least 12 characters for your new password.' : recover ? 'We’ll send a secure reset link to your email.' : 'Sign in to view your teams and roster.'}</p><form onSubmit={submit} className="form-stack">{!recovery && <label>Email address<input type="email" value={email} autoComplete="username" onChange={e => setEmail(e.target.value)} required /></label>}{(!recover || recovery) && <><label>{recovery ? 'New password' : 'Password'}<div className="input-action"><input type="password" value={password} autoComplete={recovery ? 'new-password' : 'current-password'} minLength={recovery ? 12 : 8} onChange={e => setPassword(e.target.value)} required />{!recovery && <button type="button" className="text-button" onClick={() => { setRecover(true); setNotice('') }}>Forgot?</button>}</div></label>{recovery && <label>Confirm new password<input type="password" autoComplete="new-password" value={confirmPassword} minLength={12} onChange={e => setConfirmPassword(e.target.value)} required /></label>}</>}{formError && <div className="error-banner">{formError}</div>}{notice && !formError && <div className="success-banner">{notice}</div>}<button className="btn btn-primary btn-wide" disabled={busy}>{busy ? 'Please wait…' : recovery ? 'Update password' : recover ? 'Send reset link' : 'Sign in'} <ArrowUpRight size={16} /></button>{(recover || recovery) && <button className="text-button-inline" type="button" onClick={() => { setRecover(false); if (recovery) window.location.assign('/login') }}>Back to sign in</button>}</form><div className="login-security"><ShieldCheck size={16} /> Secure access for your operations team</div>{localDemo && <div className="login-demo"><b>Local demo account</b><span>manager@example.test</span><span>RosterDemo2026!</span></div>}</div><div className="login-copyright">© 2026 DataStraw Operations · Privacy · Help</div></div>
  </main>
}

function Shell() {
  const { user, signOut } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [mobileNav, setMobileNav] = useState(false)
  const [showNotifications, setShowNotifications] = useState(false)
  const health = useQuery({ queryKey: ['health'], queryFn: async () => { const base = (import.meta.env.VITE_API_URL || 'http://localhost:8000/api').replace(/\/api$/, ''); const response = await fetch(`${base}/health`); if (!response.ok) throw new Error('Health check failed'); return response.json() as Promise<{ status: string; database: string }> } })
  const title = links.find(x => x.to === location.pathname)?.label ?? 'Workspace'
  const groups = [...new Set(links.map(x => x.group))]
  return <div className="app-shell">
    {mobileNav && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileNav(false)} />}
    <aside className={`sidebar ${mobileNav ? 'sidebar-open' : ''}`}>
      <div className="sidebar-brand"><div className="brand-mark">S</div><div><b>DataStraw</b><small>ROSTER OPERATIONS</small></div><button className="icon-button sidebar-close" onClick={() => setMobileNav(false)}><X size={18} /></button></div>
      <div className="org-switch"><div className="org-avatar">DS</div><div className="org-copy"><b>DataStraw Demo</b><small>Operations workspace</small></div><ChevronDown size={15} /></div>
      <nav className="nav-list">{groups.map(group => <div className="nav-group" key={group}><div className="nav-caption">{group}</div>{links.filter(x => x.group === group).map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setMobileNav(false)} className={({ isActive }) => `nav-link ${isActive ? 'nav-link-active' : ''}`}><Icon size={17} strokeWidth={1.8} /><span>{label}</span></NavLink>)}</div>)}</nav>
      <div className="sidebar-bottom"><div className="help-card"><div className="help-icon"><CircleHelp size={17} /></div><b>Need a hand?</b><p>Review solver rules and coverage issues in the roster planner.</p><a href="/rosters">Open planner <ArrowUpRight size={13} /></a></div><button className="profile-card" onClick={() => void signOut()}><div className="profile-avatar">{user?.full_name?.split(' ').map(x => x[0]).join('').slice(0, 2) || 'DS'}</div><span><b>{user?.full_name || 'Team member'}</b><small>{user?.role?.replaceAll('_', ' ')}</small></span><LogOut size={16} /></button></div>
    </aside>
    <div className="main-column"><header className="topbar"><div className="title-side"><button className="icon-button menu-trigger" onClick={() => setMobileNav(true)}><Menu size={19} /></button><div className="breadcrumb">DataStraw <span>/</span> <b>{title}</b></div></div><div className="top-actions"><button className="search-shortcut" onClick={() => { navigate('/employees'); window.setTimeout(() => document.querySelector<HTMLInputElement>('[data-global-search]')?.focus(), 80) }}><Search size={15} /><span>Quick search</span><kbd>⌘ K</kbd></button><button className="icon-button notification-button" aria-label="Notifications" onClick={() => setShowNotifications(x => !x)}><Bell size={17} /></button>{showNotifications && <NotificationMenu close={() => setShowNotifications(false)} />}<div className="top-divider" /><div className="top-user"><div className={`status-pip ${health.data?.database === 'connected' ? '' : 'status-pip-off'}`} /><span>{health.data?.database === 'connected' ? 'Database connected' : 'API unavailable'}</span></div></div></header><main className="page-content"><Routes><Route path="/" element={<DashboardPage />} /><Route path="/employees" element={<EntityPage kind="employees" />} /><Route path="/pods" element={<EntityPage kind="pods" />} /><Route path="/brands" element={<EntityPage kind="brands" />} /><Route path="/processes" element={<EntityPage kind="processes" />} /><Route path="/assignments" element={<AssignmentsPage />} /><Route path="/configuration" element={<ConfigurationPage />} /><Route path="/users" element={<UserManagementPage />} /><Route path="/rosters" element={<RosterPage />} /><Route path="/leave" element={<LeavePage />} /><Route path="/comp-offs" element={<CompOffPage />} /><Route path="/availability" element={<AvailabilityPage />} /><Route path="/holidays" element={<HolidayPage />} /><Route path="/reports" element={<ReportsPage />} /><Route path="*" element={<Navigate to="/" replace />} /></Routes></main></div>
  </div>
}

function PageHeading({ eyebrow, title, subtitle, action }: { eyebrow: string; title: string; subtitle: string; action?: React.ReactNode }) {
  return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>{action}</div>
}

function NotificationMenu({ close }: { close: () => void }) {
  const client = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['notifications'], queryFn: () => api<NotificationRecord[]>('/notifications') })
  const markRead = async (id: string) => { await post(`/notifications/${id}/read`, {}); await client.invalidateQueries({ queryKey: ['notifications'] }) }
  return <div className="notification-menu"><div className="notification-menu-head"><b>Notifications</b><button className="icon-button" onClick={close}><X size={14} /></button></div>{isLoading ? <div className="empty-inline">Loading…</div> : data?.length ? data.map(item => <button key={item.id} className={`notification-item ${item.read_at ? '' : 'notification-unread'}`} onClick={() => void markRead(item.id)}><span className="notification-kind"><Bell size={13} /></span><span><b>{item.title}</b><small>{item.message}</small><time>{new Date(item.created_at).toLocaleString()}</time></span></button>) : <div className="empty-inline">No notifications yet.</div>}</div>
}

function DashboardPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ['dashboard'], queryFn: () => api<Dashboard>('/dashboard') })
  const { data: brands } = useQuery({ queryKey: ['brands'], queryFn: () => api<Item[]>('/brands') })
  const { data: workload } = useQuery({ queryKey: ['workload'], queryFn: () => api<Array<{ employee: string; hours: number }>>(`/reports/workload?year=${new Date().getFullYear()}&month=${new Date().getMonth() + 1}`) })
  const chartData = (workload || []).slice(0, 7).map(x => ({ name: x.employee.split(' ')[0], hours: x.hours }))
  return <>
    <PageHeading eyebrow={new Date().toLocaleDateString('en', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }).toUpperCase()} title="Good morning, team" subtitle="Here’s the pulse of your operations today." action={<a className="btn btn-primary" href="/rosters"><Plus size={16} /> Build a roster</a>} />
    {error && <div className="error-banner">Could not reach the operations API. Start the backend and check its database connection.</div>}
    <div className="welcome-strip"><div className="welcome-icon"><Activity size={21} /></div><div><b>Your planning workspace is ready</b><span>Employee capacity, brand coverage and monthly schedules in one clear view.</span></div><a href="/rosters">Open roster planner <ArrowUpRight size={15} /></a></div>
    <section className="metric-grid">
      <Metric label="Active employees" value={data?.employees ?? '—'} detail="Across all operational pods" icon={<Users size={18} />} tone="lavender" />
      <Metric label="Active brands" value={data?.brands ?? '—'} detail={`${data?.processes ?? 0} configured processes`} icon={<Activity size={18} />} tone="peach" />
      <Metric label="Operational pods" value={data?.pods ?? '—'} detail="Team structure and ownership" icon={<Command size={18} />} tone="mint" />
      <Metric label="Leave requests" value={data?.pending_leaves ?? '—'} detail="Waiting for a decision" icon={<Clock3 size={18} />} tone="butter" />
    </section>
    <section className="dashboard-grid"><div className="card coverage-card"><div className="card-head"><div><div className="eyebrow">SCHEDULE HEALTH</div><h3>Coverage overview</h3></div><span className="period-chip">This month <ChevronDown size={13} /></span></div><div className="coverage-main"><div className="coverage-ring"><div className="ring-value">{data?.latest_roster ? (data.latest_roster.validation.critical_count ? 'Review' : 'Ready') : '—'}<small>{data?.latest_roster?.status ?? 'No roster yet'}</small></div></div><div className="coverage-legend"><div><i className="legend-dot green" /><span>Latest solver run</span><b>{data?.latest_roster?.status ?? 'Not generated'}</b></div><div><i className="legend-dot amber" /><span>Critical gaps</span><b>{data?.latest_roster?.validation.critical_count ?? '—'}</b></div><div><i className="legend-dot purple" /><span>Brands in scope</span><b>{data?.brands ?? '—'}</b></div></div></div><div className="coverage-footer"><span>Independent validation runs after every generation.</span><a href="/rosters">Review roster <ArrowUpRight size={14} /></a></div></div>
      <div className="card workload-card"><div className="card-head"><div><div className="eyebrow">TEAM CAPACITY</div><h3>Workload distribution</h3></div><span className="chart-units">Hours / month</span></div>{chartData.length ? <MiniBars rows={chartData} /> : <div className="empty-chart"><div className="empty-chart-icon"><Activity size={20} /></div><b>{isLoading ? 'Loading team data…' : 'No roster data to chart'}</b><span>Generate a monthly roster to see assigned work.</span><a href="/rosters">Plan this month <ArrowUpRight size={14} /></a></div>}<div className="chart-legend"><i className="chart-legend-swatch" /> Scheduled hours <span>From saved roster assignments</span></div></div></section>
    <section className="bottom-grid"><div className="card table-card"><div className="card-head"><div><div className="eyebrow">BRAND PORTFOLIO</div><h3>Brands at a glance</h3></div><a className="text-link" href="/brands">View all <ArrowUpRight size={14} /></a></div><div className="mini-brand-list">{(brands || []).slice(0, 5).map((brand, i) => <div className="mini-brand-row" key={brand.id}><div className={`brand-dot brand-dot-${i % 5}`}>{String(brand.name || '?').slice(0, 1)}</div><div className="mini-brand-name"><b>{String(brand.name)}</b><small>{String(brand.code)}</small></div><span className={`status-tag ${brand.active ? 'tag-green' : 'tag-grey'}`}>{brand.active ? 'Active' : 'Inactive'}</span></div>)}{!brands?.length && <div className="empty-inline">Brand records will appear here after setup.</div>}</div></div>
      <div className="card attention-card"><div className="card-head"><div><div className="eyebrow">NEXT STEPS</div><h3>Keep plans on track</h3></div><span className="tiny-badge">{data?.pending_leaves ?? 0}</span></div><div className="attention-list"><a href="/leave" className="attention-row"><div className="attention-icon attention-amber"><Clock3 size={17} /></div><span><b>Review leave requests</b><small>Keep availability up to date</small></span><ArrowUpRight size={15} /></a><a href="/rosters" className="attention-row"><div className="attention-icon attention-green"><CalendarDays size={17} /></div><span><b>Plan the month ahead</b><small>Generate and validate coverage</small></span><ArrowUpRight size={15} /></a><a href="/assignments" className="attention-row"><div className="attention-icon attention-purple"><Settings2 size={17} /></div><span><b>Check resource allocation</b><small>Review process eligibility</small></span><ArrowUpRight size={15} /></a></div></div></section>
    <div className="page-footer"><span>Data is refreshed from the roster API.</span><span>Smart Roster Management <i>·</i> DataStraw</span></div>
  </>
}

function Metric({ label, value, detail, icon, tone }: { label: string; value: React.ReactNode; detail: string; icon: React.ReactNode; tone: string }) {
  return <div className="metric-card"><div className={`metric-icon ${tone}`}>{icon}</div><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-detail">{detail}</div><div className="metric-trend"><span>↗</span> Live from database</div></div>
}

function MiniBars({ rows }: { rows: Array<{ name: string; hours: number }> }) {
  const max = Math.max(1, ...rows.map(x => x.hours))
  return <div className="mini-bars">{rows.map((row, index) => <div className="mini-bar-col" key={row.name}><div className="bar-track"><div className={`bar-fill ${index === 1 ? 'bar-fill-highlight' : ''}`} style={{ height: `${Math.max(5, row.hours / max * 100)}%` }} title={`${row.hours} hours`} /></div><small>{row.name}</small></div>)}</div>
}

type Kind = 'employees' | 'pods' | 'brands' | 'processes'
const meta: Record<Kind, { title: string; subtitle: string; path: string; columns: string[]; fields: Array<{ name: string; label: string; type?: string; placeholder?: string; defaultValue?: string; options?: Array<{ value: string; label: string }> }> }> = {
  employees: { title: 'Employees', subtitle: 'People, skills and capacity across your operation.', path: '/employees', columns: ['employee_code', 'full_name', 'email', 'job_title', 'weekly_off_days', 'max_weekly_hours', 'skills', 'status'], fields: [{ name: 'employee_code', label: 'Employee ID', placeholder: 'DS-037' }, { name: 'full_name', label: 'Full name', placeholder: 'Alex Morgan' }, { name: 'email', label: 'Email', type: 'email', placeholder: 'alex@example.test' }, { name: 'job_title', label: 'Job title', placeholder: 'Operations Associate' }, { name: 'pod_id', label: 'Pod ID (optional)', placeholder: 'Select a pod in Pods first' }, { name: 'max_weekly_hours', label: 'Maximum weekly hours', type: 'number', defaultValue: '40' }, { name: 'min_rest_hours', label: 'Minimum rest hours', type: 'number', defaultValue: '11' }, { name: 'weekly_off_days', label: 'Weekly off days (0=Mon, comma separated)', placeholder: '5,6', defaultValue: '5,6' }, { name: 'skills', label: 'Skills (comma separated)', placeholder: 'support, returns' }] },
  pods: { title: 'Pods', subtitle: 'Organize employees into accountable operating teams.', path: '/pods', columns: ['code', 'name', 'employee_count'], fields: [{ name: 'code', label: 'Pod code', placeholder: 'POD-05' }, { name: 'name', label: 'Pod name', placeholder: 'Returns Operations' }, { name: 'lead_employee_id', label: 'Pod lead employee ID', placeholder: 'Optional employee UUID' }] },
  brands: { title: 'Brands', subtitle: 'Configure clients, operating days and holiday behavior.', path: '/brands', columns: ['code', 'name', 'timezone', 'holiday_policy', 'calendar_days', 'active'], fields: [{ name: 'code', label: 'Brand code', placeholder: 'BRAND' }, { name: 'name', label: 'Brand name', placeholder: 'Example Co' }, { name: 'timezone', label: 'Time zone', placeholder: 'Asia/Kolkata', defaultValue: 'Asia/Kolkata' }, { name: 'calendar_days', label: 'Open weekdays (0=Mon, comma separated)', placeholder: '0,1,2,3,4', defaultValue: '0,1,2,3,4' }, { name: 'holiday_policy', label: 'Holiday policy', defaultValue: 'closed', options: [{ value: 'closed', label: 'Closed · no holiday work' }, { value: 'open', label: 'Mandatory · normal coverage' }, { value: 'reduced', label: 'Mandatory · reduced coverage' }, { value: 'optional', label: 'Optional · up to configured coverage' }] }] },
  processes: { title: 'Processes', subtitle: 'Configure capabilities and the skills each process needs.', path: '/processes', columns: ['code', 'name', 'description', 'required_skills', 'active'], fields: [{ name: 'code', label: 'Process code', placeholder: 'RET' }, { name: 'name', label: 'Process name', placeholder: 'Retention' }, { name: 'description', label: 'Description', placeholder: 'Customer retention operations' }, { name: 'required_skills', label: 'Required skills (comma separated)', placeholder: 'retention, customer-support' }] },
}

function EntityPage({ kind }: { kind: Kind }) {
  const config = meta[kind]
  const columns = config.columns.filter(column => column !== 'status' && column !== 'active')
  const queryClient = useQueryClient()
  const { user } = useAuth()
  const canManage = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const { data: employeeOptions } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500'), enabled: kind === 'pods' && canManage })
  const [search, setSearch] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [values, setValues] = useState<Record<string, string>>({})
  const [saveError, setSaveError] = useState('')
  const url = kind === 'employees' ? `${config.path}?search=${encodeURIComponent(search)}&limit=100` : config.path
  const { data, isLoading, error } = useQuery({ queryKey: [kind, search], queryFn: async () => {
    const result = await api<Item[] | { items: Item[] }>(kind === 'employees' ? url : config.path)
    return Array.isArray(result) ? result : result.items
  } })
  const items = data || []
  const save = async (event: React.FormEvent) => {
    event.preventDefault()
    const body: Record<string, unknown> = { ...values }
    if (kind === 'employees') {
      body.max_weekly_hours = Number(body.max_weekly_hours || 40); body.min_rest_hours = Number(body.min_rest_hours || 11)
      body.weekly_off_days = String(body.weekly_off_days || '').split(',').map(x => Number(x.trim())).filter(Number.isInteger)
      body.preferred_off_days = editingId ? (Array.isArray(items.find(item => item.id === editingId)?.preferred_off_days) ? items.find(item => item.id === editingId)?.preferred_off_days : []) : []
      body.skills = String(body.skills || '').split(',').map(x => x.trim()).filter(Boolean)
      if (!body.pod_id) body.pod_id = null
    }
    if (kind === 'pods' && !body.lead_employee_id) body.lead_employee_id = null
    if (editingId) { delete body.employee_code; delete body.code }
    if (kind === 'brands') { body.calendar_days = String(body.calendar_days || '').split(',').map(x => Number(x.trim())).filter(Number.isFinite); body.holiday_policy = String(body.holiday_policy || 'closed') }
    if (kind === 'processes') { body.required_skills = String(body.required_skills || '').split(',').map(x => x.trim()).filter(Boolean) }
    setSaveError('')
    try {
      if (editingId) await patch(`${config.path}/${editingId}`, body)
      else await post(config.path, body)
      setValues({}); setShowForm(false); setEditingId(null)
      await queryClient.invalidateQueries({ queryKey: [kind] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    } catch (cause) { setSaveError((cause as Error).message) }
  }
  const startEdit = (item: Item) => {
    setEditingId(item.id); setSaveError('')
    setValues(Object.fromEntries(config.fields.map(field => {
      const raw = item[field.name]
      return [field.name, Array.isArray(raw) ? raw.join(',') : String(raw ?? field.defaultValue ?? '')]
    })))
    setShowForm(true)
  }
  const toggleActive = async (item: Item) => {
    const active = item.active !== false && item.status !== 'inactive'
    const ok = window.confirm(`${active ? 'Deactivate' : 'Reactivate'} ${String(item.full_name || item.name || item.employee_code || 'this record')}?`)
    if (!ok) return
    try {
      if (kind === 'employees') await patch(`${config.path}/${item.id}`, { status: active ? 'inactive' : 'active' })
      else await patch(`${config.path}/${item.id}`, { active: !active })
      await queryClient.invalidateQueries({ queryKey: [kind] })
      await queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    } catch (cause) { setSaveError((cause as Error).message) }
  }
  return <>
    <PageHeading eyebrow="OPERATIONS DIRECTORY" title={config.title} subtitle={config.subtitle} action={canManage && <button className="btn btn-primary" onClick={() => { setEditingId(null); setValues({}); setSaveError(''); setShowForm(!showForm) }}><Plus size={16} /> Add {kind === 'employees' ? 'employee' : kind === 'processes' ? 'process' : kind.slice(0, -1)}</button>} />
    {showForm && canManage && <div className="card create-card"><div className="card-head"><div><div className="eyebrow">{editingId ? 'EDIT RECORD' : 'NEW RECORD'}</div><h3>{editingId ? 'Update' : 'Add'} {kind === 'employees' ? 'employee' : kind === 'processes' ? 'process' : kind.slice(0, -1)}</h3></div><button className="icon-button" onClick={() => { setShowForm(false); setEditingId(null); setValues({}) }}><X size={17} /></button></div><form className="record-form" onSubmit={save}>{config.fields.map(field => <label key={field.name}>{field.label}{kind === 'pods' && field.name === 'lead_employee_id' ? <select value={values[field.name] ?? ''} onChange={e => setValues(v => ({ ...v, [field.name]: e.target.value }))}><option value="">No pod lead</option>{employeeOptions?.items.map(employee => <option value={String(employee.id)} key={String(employee.id)}>{String(employee.full_name)} · {String(employee.employee_code)}</option>)}</select> : field.options ? <select value={values[field.name] ?? field.defaultValue ?? ''} onChange={e => setValues(v => ({ ...v, [field.name]: e.target.value }))} required>{field.options.map(option => <option value={option.value} key={option.value}>{option.label}</option>)}</select> : <input type={field.type || 'text'} value={values[field.name] ?? field.defaultValue ?? ''} placeholder={field.placeholder} onChange={e => setValues(v => ({ ...v, [field.name]: e.target.value }))} required={field.name !== 'description' && field.name !== 'pod_id' && field.name !== 'lead_employee_id' && field.name !== 'skills'} />}</label>)}{saveError && <div className="error-banner" role="alert">{saveError}</div>}<div className="form-actions"><button className="btn btn-secondary" type="button" onClick={() => { setShowForm(false); setEditingId(null) }}>Cancel</button><button className="btn btn-primary">{editingId ? 'Save changes' : 'Save record'}</button></div></form></div>}
     <div className="card directory-card"><div className="directory-tools"><div><b>{items.length} {kind === 'employees' ? 'employees' : kind}</b><span>Live records in your organization</span></div><div className="tool-actions">{kind === 'employees' && <div className="table-search"><Search size={15} /><input data-global-search placeholder="Search name, ID or email" value={search} onChange={e => setSearch(e.target.value)} /></div>}<button className="btn btn-outline" onClick={() => void queryClient.invalidateQueries({ queryKey: [kind] })}><Activity size={15} /> Refresh</button></div></div>{(error || saveError) && <div className="error-banner">{error?.message || saveError}</div>}{isLoading ? <div className="loading-row">Loading records…</div> : items.length ? <div className="table-scroll"><table className="data-table"><thead><tr>{columns.map(c => <th key={c}>{c.replaceAll('_', ' ')}</th>)}<th>Status</th>{canManage && <th>Actions</th>}</tr></thead><tbody>{items.map(item => { const inactive = item.active === false || item.status === 'inactive'; return <tr key={item.id}><td><span className="row-primary">{String(item[config.columns[0]] ?? '—')}</span></td>{columns.slice(1).map(col => <td key={col}>{Array.isArray(item[col]) ? (item[col] as unknown[]).join(', ') : String(item[col] ?? '—')}</td>)}<td><span className={`status-tag ${inactive ? 'tag-grey' : 'tag-green'}`}>{inactive ? 'Inactive' : 'Active'}</span></td>{canManage && <td><div className="inline-actions"><button className="small-button" onClick={() => startEdit(item)}>Edit</button><button className={`small-button ${inactive ? '' : 'danger'}`} onClick={() => void toggleActive(item)}>{inactive ? 'Reactivate' : 'Deactivate'}</button></div></td>}</tr>})}</tbody></table></div> : <div className="empty-state"><div className="empty-chart-icon"><Users size={20} /></div><b>No {kind} found</b><span>Add a record to begin configuring your operation.</span></div>}</div>
  </>
}

function AssignmentsPage() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const manager = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const { data: assignments } = useQuery({ queryKey: ['assignments'], queryFn: () => api<AssignmentRecord[]>('/assignments') })
  const { data: employees } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500') })
  const { data: relations } = useQuery({ queryKey: ['brand-processes'], queryFn: () => api<BrandProcessRecord[]>('/brand-processes') })
  const [editingId, setEditingId] = useState<string | null>(null)
  const [form, setForm] = useState({ employee_id: '', brand_process_id: '', allocation_percent: '100', effective_start: new Date().toISOString().slice(0, 10), effective_end: '', max_weekly_hours: '' })
  const [error, setError] = useState('')
  const save = async (e: React.FormEvent) => { e.preventDefault(); setError(''); const values = { allocation_percent: Number(form.allocation_percent), max_weekly_hours: form.max_weekly_hours ? Number(form.max_weekly_hours) : null, effective_start: form.effective_start, effective_end: form.effective_end || null }; try { if (editingId) await patch(`/assignments/${editingId}`, values); else await post('/assignments', { ...form, ...values }); await qc.invalidateQueries({ queryKey: ['assignments'] }); setEditingId(null); setForm({ employee_id: '', brand_process_id: '', allocation_percent: '100', effective_start: new Date().toISOString().slice(0, 10), effective_end: '', max_weekly_hours: '' }) } catch (x) { setError((x as Error).message) } }
  return <><PageHeading eyebrow="RESOURCE ALLOCATION" title="Assignments" subtitle="Connect qualified employees to the brands and processes they support." />
    {manager && <div className="card create-card"><div className="card-head"><div><div className="eyebrow">{editingId ? 'EDIT ALLOCATION' : 'NEW ALLOCATION'}</div><h3>{editingId ? 'Update resource assignment' : 'Assign a resource'}</h3></div><span className="helper-note">Total allocation per person is capped at 100%</span></div><form className="record-form" onSubmit={save}>{!editingId && <><label>Employee<select required value={form.employee_id} onChange={e => setForm(x => ({ ...x, employee_id: e.target.value }))}><option value="">Choose employee</option>{employees?.items.map(x => <option key={x.id} value={x.id}>{String(x.full_name)} · {String(x.employee_code)}</option>)}</select></label><label>Brand · process<select required value={form.brand_process_id} onChange={e => setForm(x => ({ ...x, brand_process_id: e.target.value }))}><option value="">Choose brand process</option>{relations?.map(x => <option key={x.id} value={x.id}>{x.brand?.name} · {x.process?.name}</option>)}</select></label></>}<label>Allocation percent<input type="number" min="1" max="100" value={form.allocation_percent} onChange={e => setForm(x => ({ ...x, allocation_percent: e.target.value }))} /></label><label>Effective start<input type="date" required value={form.effective_start} onChange={e => setForm(x => ({ ...x, effective_start: e.target.value }))} /></label><label>Effective end (optional)<input type="date" value={form.effective_end} onChange={e => setForm(x => ({ ...x, effective_end: e.target.value }))} /></label><label>Weekly hours cap (optional)<input type="number" min="1" max="168" value={form.max_weekly_hours} onChange={e => setForm(x => ({ ...x, max_weekly_hours: e.target.value }))} /></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> {editingId ? 'Save changes' : 'Save assignment'}</button>{editingId && <button type="button" className="btn btn-secondary" onClick={() => { setEditingId(null); setForm({ employee_id: '', brand_process_id: '', allocation_percent: '100', effective_start: new Date().toISOString().slice(0, 10), effective_end: '', max_weekly_hours: '' }) }}>Cancel</button>}</div></form>{error && <div className="error-banner">{error}</div>}</div>}
    <div className="card directory-card"><div className="directory-tools"><div><b>{assignments?.length ?? 0} resource assignments</b><span>Assignment history is stored server side</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Employee</th><th>Brand</th><th>Process</th><th>Allocation</th><th>Effective dates</th><th>Status</th>{manager && <th>Action</th>}</tr></thead><tbody>{assignments?.map(x => <tr key={x.id}><td><b>{x.employee?.full_name}</b><small className="table-sub">{x.employee?.employee_code}</small></td><td>{x.brand?.name}</td><td>{x.process?.name}</td><td>{x.allocation_percent}%{x.max_weekly_hours ? <small className="table-sub">{x.max_weekly_hours} h/week cap</small> : null}</td><td>{x.effective_start} – {x.effective_end || 'open'}</td><td><span className={`status-tag ${x.active === false ? 'tag-grey' : 'tag-green'}`}>{x.active === false ? 'Inactive' : 'Active'}</span></td>{manager && <td><div className="inline-actions"><button className="small-button" onClick={() => { setEditingId(x.id); setError(''); setForm({ employee_id: x.employee?.id || '', brand_process_id: '', allocation_percent: String(x.allocation_percent), effective_start: x.effective_start, effective_end: x.effective_end || '', max_weekly_hours: x.max_weekly_hours ? String(x.max_weekly_hours) : '' }) }}>Edit</button>{x.active !== false && <button className="small-button danger" onClick={async () => { await post(`/assignments/${x.id}/deactivate`, {}); await qc.invalidateQueries({ queryKey: ['assignments'] }) }}>Deactivate</button>}</div></td>}</tr>)}</tbody></table></div></div>
  </>
}

function RosterPage() {
  const qc = useQueryClient()
  const { data: rosters } = useQuery({ queryKey: ['rosters'], queryFn: () => api<RosterRecord[]>('/rosters') })
  const { data: employees } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500') })
  const { data: relations } = useQuery({ queryKey: ['brand-processes'], queryFn: () => api<BrandProcessRecord[]>('/brand-processes') })
  const { data: shifts } = useQuery({ queryKey: ['shifts'], queryFn: () => api<ShiftRecord[]>('/shifts') })
  const { data: leaves = [] } = useQuery({ queryKey: ['leaves'], queryFn: () => api<LeaveRecord[]>('/leaves') })
  const { data: holidays = [] } = useQuery({ queryKey: ['holidays'], queryFn: () => api<HolidayRecord[]>('/holidays') })
  const { data: pods } = useQuery({ queryKey: ['pods'], queryFn: () => api<Item[]>('/pods') })
  const { data: processes } = useQuery({ queryKey: ['processes'], queryFn: () => api<Item[]>('/processes') })
  const { data: brands } = useQuery({ queryKey: ['brands'], queryFn: () => api<Item[]>('/brands') })
  const { user } = useAuth()
  const canManage = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const brandOptions: Item[] = (brands || []).filter(brand => brand.active !== false).map(brand => ({ id: brand.id, name: String(brand.name || 'Brand') }))
  const [year, setYear] = useState(new Date().getFullYear())
  const [month, setMonth] = useState(new Date().getMonth() + 1)
  const [brandScope, setBrandScope] = useState<string[]>([])
  const [roster, setRoster] = useState<RosterData | null>(null)
  const { data: versions } = useQuery({ queryKey: ['roster-versions', roster?.id], enabled: Boolean(roster?.id), queryFn: () => api<RosterVersionOption[]>(`/rosters/${roster!.id}/versions`) })
  const canApprove = canManage || (user?.role === 'pod_lead' && roster?.pending_approval_stage === 'pod_lead')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [filter, setFilter] = useState('')
  const [rosterView, setRosterView] = useState<'company' | 'pod' | 'brand' | 'process' | 'employee'>('company')
  const [viewId, setViewId] = useState('')
  const [shiftFilter, setShiftFilter] = useState('')
  const [calendarStatus, setCalendarStatus] = useState('all')
  const [editForm, setEditForm] = useState<{ employee_id: string; brand_process_id: string; shift_id: string; date: string; action: 'add' | 'update'; assignment_id: string }>({ employee_id: '', brand_process_id: '', shift_id: '', date: '', action: 'add', assignment_id: '' })
  const [approvalComment, setApprovalComment] = useState('')
  const [compareLeft, setCompareLeft] = useState('')
  const [compareRight, setCompareRight] = useState('')
  const [comparison, setComparison] = useState<RosterComparison | null>(null)
  const [jobProgress, setJobProgress] = useState('')
  const { data: schedulingJobs } = useQuery<SchedulingJob<RosterJobResult>[]>({
    queryKey: ['scheduling-jobs'],
    queryFn: () => api<SchedulingJob<RosterJobResult>[]>('/scheduling-jobs?limit=8'),
    enabled: canManage,
    refetchInterval: query => query.state.data?.some(job => job.status === 'queued' || job.status === 'running') ? 2000 : false,
  })
  const recordJobUpdate = (job: SchedulingJob<RosterJobResult>) => {
    setJobProgress(`${job.status === 'queued' ? 'Queued' : job.status === 'running' ? 'Working' : job.status === 'succeeded' ? 'Complete' : 'Failed'} · ${job.stage.replaceAll('_', ' ')}`)
    if (job.status === 'queued' || job.status === 'succeeded' || job.status === 'failed') {
      void qc.invalidateQueries({ queryKey: ['scheduling-jobs'] })
    }
  }
  const generate = async () => { setBusy(true); setError(''); setJobProgress('Queued · waiting for scheduler'); try { const result = await runSchedulingJob<RosterJobResult>('/rosters/generate', { year, month, brand_ids: brandScope.length ? brandScope : undefined, time_limit_seconds: 20 }, recordJobUpdate); const detail = await api<RosterData>(`/rosters/${result.roster_id}?version_id=${encodeURIComponent(result.version_id)}`); setRoster(detail); await qc.invalidateQueries({ queryKey: ['rosters'] }) } catch (x) { setError((x as Error).message) } finally { setBusy(false); setJobProgress('') } }
  const selectedRoster = async (id: string) => { setError(''); try { const detail = await api<RosterData>(`/rosters/${id}`); setRoster(detail); setMonth(detail.month); setYear(detail.year); setBrandScope(detail.version.scope?.brand_ids || []); setShiftFilter(''); setCalendarStatus('all') } catch (e) { setError((e as Error).message) } }
  const navigateRosterMonth = (delta: number) => {
    const next = new Date(year, month - 1 + delta, 1)
    const nextYear = next.getFullYear()
    const nextMonth = next.getMonth() + 1
    setYear(nextYear); setMonth(nextMonth); setError('')
    const saved = rosters?.find(item => item.year === nextYear && item.month === nextMonth)
    if (saved) void selectedRoster(saved.id)
    else setRoster(null)
  }
  const compareVersions = async () => {
    if (!roster) return
    const left = compareLeft || versions?.at(-1)?.id
    const right = compareRight || versions?.[0]?.id
    if (!left || !right || left === right) { setError('Select two different roster versions to compare.'); return }
    setError('')
    try { setComparison(await api<RosterComparison>(`/rosters/${roster.id}/compare?left_version_id=${encodeURIComponent(left)}&right_version_id=${encodeURIComponent(right)}`)) }
    catch (cause) { setError((cause as Error).message) }
  }
  const reloadRosterVersion = async (versionId: string) => {
    if (!roster) return
    const rosterId = roster.id
    setRoster(await api<RosterData>(`/rosters/${rosterId}?version_id=${encodeURIComponent(versionId)}`))
    await qc.invalidateQueries({ queryKey: ['roster-versions', rosterId] })
    await qc.invalidateQueries({ queryKey: ['rosters'] })
  }
  const reoptimizeWholeMonth = async () => {
    if (!roster) return
    const result = await runSchedulingJob<RosterJobResult>('/rosters/generate', { year: roster.year, month: roster.month, name: roster.name, brand_ids: roster.version.scope?.brand_ids, pod_ids: roster.version.scope?.pod_ids, time_limit_seconds: 30 }, recordJobUpdate)
    await reloadRosterVersion(result.version_id)
  }
  const openJobRoster = async (job: SchedulingJob<RosterJobResult>) => {
    if (!job.result) return
    try {
      const detail = await api<RosterData>(`/rosters/${job.result.roster_id}?version_id=${encodeURIComponent(job.result.version_id)}`)
      setRoster(detail); setYear(detail.year); setMonth(detail.month)
      await qc.invalidateQueries({ queryKey: ['rosters'] })
    } catch (cause) { setError((cause as Error).message) }
  }
  const editAssignment = async (payload: { employee_id: string; brand_process_id: string; shift_id: string; date: string; action: 'add' | 'remove' | 'update'; assignment_id?: string }) => {
    if (!roster) return
    setError('')
    try {
      const result = await post(`/rosters/${roster.id}/edit`, payload) as { version_id: string }
      setRoster(await api<RosterData>(`/rosters/${roster.id}?version_id=${result.version_id}`))
      setEditForm({ employee_id: '', brand_process_id: '', shift_id: '', date: '', action: 'add', assignment_id: '' })
      await qc.invalidateQueries({ queryKey: ['rosters'] })
    } catch (x) { setError((x as Error).message) }
  }
  const approveRoster = async (status: 'submit' | 'approved' | 'rejected' | 'publish') => {
    if (!roster) return
    if (status === 'rejected' && !approvalComment.trim()) { setError('Add a rejection comment before returning this roster.'); return }
    setError('')
    try {
      if (status === 'publish') await post(`/rosters/${roster.id}/publish`, {})
      else if (status === 'submit') await post(`/rosters/${roster.id}/submit`, {})
      else await post(`/rosters/${roster.id}/approval`, { values: { status, comment: approvalComment.trim() } })
      setRoster(await api<RosterData>(`/rosters/${roster.id}`))
      await qc.invalidateQueries({ queryKey: ['rosters'] })
      setApprovalComment('')
    } catch (x) { setError((x as Error).message) }
  }
  const exportRoster = async (format: 'csv' | 'xlsx' | 'pdf') => { if (roster) { const response = await fetch(`${import.meta.env.VITE_API_URL || 'http://localhost:8000/api'}/rosters/${roster.id}/versions/${roster.version.id}/export.${format}`, { headers: { Authorization: `Bearer ${getToken() || ''}` } }); if (!response.ok) { setError('Export failed. Check your session and try again.'); return } const url = URL.createObjectURL(await response.blob()); const anchor = document.createElement('a'); anchor.href = url; anchor.download = `roster-${roster.year}-${String(roster.month).padStart(2, '0')}.${format}`; anchor.click(); URL.revokeObjectURL(url) } }
  const viewOptions: Item[] = rosterView === 'pod' ? pods || [] : rosterView === 'brand' ? brandOptions : rosterView === 'process' ? processes || [] : rosterView === 'employee' ? employees?.items || [] : []
  const rows = (roster?.assignments || []).filter(x => {
    const scopeMatch = !viewId || rosterView === 'company'
      || (rosterView === 'pod' && x.pod?.id === viewId)
      || (rosterView === 'brand' && x.brand?.id === viewId)
      || (rosterView === 'process' && x.process?.id === viewId)
      || (rosterView === 'employee' && x.employee_id === viewId)
    const textMatch = !filter || `${x.employee?.full_name} ${x.brand?.name} ${x.process?.name} ${x.pod?.name}`.toLowerCase().includes(filter.toLowerCase())
    return scopeMatch && textMatch
  })
  const calendarEmployees = (employees?.items || []).map(item => ({
    id: item.id,
    full_name: String(item.full_name || ''),
    employee_code: String(item.employee_code || ''),
    weekly_off_days: Array.isArray(item.weekly_off_days) ? item.weekly_off_days.map(Number) : [],
    active: item.active !== false,
    status: String(item.status || 'active'),
  }))
  return <><PageHeading eyebrow="MONTHLY PLANNING" title="Roster planner" subtitle="Generate a constrained schedule, inspect coverage gaps and revise a saved draft." action={roster && <div className="export-actions"><button className="btn btn-outline" onClick={() => void exportRoster('csv')}><Download size={15} /> CSV</button><button className="btn btn-outline" onClick={() => void exportRoster('xlsx')}>Excel</button><button className="btn btn-outline" onClick={() => void exportRoster('pdf')}>PDF</button></div>} />
    {canManage && <div className="card roster-builder"><div className="builder-copy"><div className="builder-icon"><CalendarDays size={20} /></div><div><div className="eyebrow">CP-SAT SCHEDULER</div><h3>Build a monthly roster</h3><p>Coverage is optimized against availability, skills, rest and weekly capacity.</p></div></div><div className="builder-controls"><label>Month<select value={month} onChange={e => setMonth(Number(e.target.value))}>{Array.from({ length: 12 }, (_, i) => <option key={i} value={i + 1}>{new Date(2026, i, 1).toLocaleString('en', { month: 'long' })}</option>)}</select></label><label>Year<input type="number" value={year} onChange={e => setYear(Number(e.target.value))} /></label><RosterScopePicker brands={brandOptions.map(brand => ({ id: brand.id, name: String(brand.name || 'Brand') }))} selectedIds={brandScope} onChange={setBrandScope} /><button className="btn btn-primary" disabled={busy} onClick={() => void generate()}>{busy ? <span className="spinner" /> : <Activity size={16} />}{busy ? 'Scheduling…' : 'Generate roster'}</button></div>{busy && <div className="empty-inline" role="status">{jobProgress || 'Queueing scheduling job…'}</div>}</div>}
    {error && <div className="error-banner">{error}</div>}
    {canManage && Boolean(schedulingJobs?.length) && <div className="card directory-card"><div className="directory-tools"><div><b>Recent scheduling jobs</b><span>Saved jobs remain available if you leave or refresh this page.</span></div></div><div className="saved-rosters">{schedulingJobs?.map(job => <div className="saved-roster" key={job.job_id}><span><b>{job.kind === 'reoptimize' ? 'Date-range re-optimization' : 'Monthly roster'} · {job.status}</b><small>{job.stage.replaceAll('_', ' ')}{job.error ? ` · ${job.error}` : ''}</small></span>{job.status === 'succeeded' && job.result && <button className="small-button" onClick={() => void openJobRoster(job)}>Open draft</button>}</div>)}</div></div>}
    <RosterCalendar year={year} month={month} assignments={rows} conflicts={roster?.version.validation?.conflicts || []} employees={calendarEmployees} leaves={leaves} holidays={holidays} shifts={shifts || []} shiftFilter={shiftFilter} onShiftFilter={setShiftFilter} statusFilter={calendarStatus} onStatusFilter={setCalendarStatus} onPreviousMonth={() => navigateRosterMonth(-1)} onNextMonth={() => navigateRosterMonth(1)} hasRoster={Boolean(roster)} />
    {roster && canManage && <RosterReoptimizationPanel key={`${roster.id}-${roster.year}-${roster.month}`} rosterId={roster.id} baseVersionId={roster.version.id} year={roster.year} month={roster.month} onComplete={reloadRosterVersion} onFullMonthFallback={reoptimizeWholeMonth} />}
    {roster && <><div className="roster-summary"><div className="summary-status"><div className={`status-orb ${roster.version.validation?.valid ? 'orb-good' : 'orb-warn'}`}>{roster.version.validation?.valid ? <CheckCircle2 size={20} /> : <Clock3 size={20} />}</div><div><b>{roster.version.solver_status} · Version {roster.version.version_number}</b><span>{roster.version.validation?.valid ? 'Independent validation passed.' : `${roster.version.validation?.critical_count ?? 0} critical issues need review.`}</span></div></div><span className="status-tag tag-grey">{roster.status}</span></div>
      <div className="card directory-card"><div className="directory-tools"><div><b>Review and approvals</b><span>Critical validation findings block submission and publication.</span></div><div className="tool-actions">{canManage && roster.status === 'draft' && <button className="btn btn-primary" disabled={!roster.version.validation?.valid} onClick={() => void approveRoster('submit')}>Submit for approval</button>}{canApprove && roster.status === 'pending_approval' && <><input aria-label="Approval comment" placeholder="Comment (required for rejection)" value={approvalComment} onChange={e => setApprovalComment(e.target.value)} /><button className="btn btn-outline" onClick={() => void approveRoster('rejected')}>Return with comment</button><button className="btn btn-primary" onClick={() => void approveRoster('approved')}>Approve stage</button></>}{canManage && roster.status === 'approved' && <button className="btn btn-primary" onClick={() => void approveRoster('publish')}>Publish roster</button>}</div></div></div>
      {canManage && roster.status === 'draft' && <div className="card create-card" id="roster-edit-form"><div className="card-head"><div><div className="eyebrow">MANUAL REVISION</div><h3>{editForm.action === 'update' ? 'Change an assignment' : 'Add a coverage assignment'}</h3></div><span className="helper-note">Saving a change creates a new version and reruns independent validation.</span></div><form className="record-form" onSubmit={e => { e.preventDefault(); void editAssignment({ ...editForm, assignment_id: editForm.assignment_id || undefined }) }}><label>Employee<select required value={editForm.employee_id} onChange={e => setEditForm(x => ({ ...x, employee_id: e.target.value }))}><option value="">Choose employee</option>{employees?.items.map(x => <option key={x.id} value={x.id}>{String(x.full_name)} · {String(x.employee_code)}</option>)}</select></label><label>Brand · process<select required value={editForm.brand_process_id} onChange={e => setEditForm(x => ({ ...x, brand_process_id: e.target.value }))}><option value="">Choose brand process</option>{relations?.map(x => <option key={x.id} value={x.id}>{x.brand?.name} · {x.process?.name}</option>)}</select></label><label>Shift<select required value={editForm.shift_id} onChange={e => setEditForm(x => ({ ...x, shift_id: e.target.value }))}><option value="">Choose shift</option>{shifts?.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label><label>Date<input required type="date" min={`${roster.year}-${String(roster.month).padStart(2, '0')}-01`} max={`${roster.year}-${String(roster.month).padStart(2, '0')}-${new Date(roster.year, roster.month, 0).getDate()}`} value={editForm.date} onChange={e => setEditForm(x => ({ ...x, date: e.target.value }))} /></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> {editForm.action === 'update' ? 'Save changes' : 'Add assignment'}</button>{editForm.action === 'update' && <button type="button" className="btn btn-secondary" onClick={() => setEditForm({ employee_id: '', brand_process_id: '', shift_id: '', date: '', action: 'add', assignment_id: '' })}>Cancel</button>}</div></form></div>}
      {roster.version.validation?.conflicts?.length > 0 && <div className="conflict-list">{roster.version.validation.conflicts.slice(0, 8).map((c, i) => <div className="conflict-row" key={i}><div className="conflict-level">!</div><div><b>{String(c.type).replaceAll('_', ' ')}</b><span>{String(c.description)} {Array.isArray(c.recommendations) && c.recommendations.length ? `Suggested backup: ${c.recommendations.join(', ')}` : ''}</span></div><time>{String(c.date || '')}</time></div>)}</div>}
      <div className="card directory-card roster-table-card"><div className="directory-tools"><div><b>{rows.length} scheduled assignments</b><span>{roster.assignments.length} saved entries · {new Date(roster.year, roster.month - 1).toLocaleString('en', { month: 'long', year: 'numeric' })}</span></div><div className="tool-actions"><label className="compact-filter">Roster view<select value={rosterView} onChange={e => { setRosterView(e.target.value as typeof rosterView); setViewId('') }}><option value="company">Company-wide</option><option value="pod">By pod</option><option value="brand">By brand</option><option value="process">By process</option><option value="employee">By employee</option></select></label>{rosterView !== 'company' && <label className="compact-filter">{`Filter ${rosterView}`}<select value={viewId} onChange={e => setViewId(e.target.value)}><option value="">All {rosterView}s</option>{viewOptions.map(x => <option key={x.id} value={x.id}>{String(x.name || x.full_name || x.employee_code || '—')}</option>)}</select></label>}<div className="table-search"><Search size={15} /><input value={filter} onChange={e => setFilter(e.target.value)} placeholder="Search roster" /></div></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Date</th><th>Employee</th><th>Pod</th><th>Brand</th><th>Process</th><th>Shift</th><th>Day status</th>{canManage && roster.status === 'draft' && <th>Action</th>}</tr></thead><tbody>{rows.slice(0, 250).map(x => <tr key={x.id}><td><b>{new Date(`${x.date}T00:00:00`).toLocaleDateString('en', { day: '2-digit', month: 'short' })}</b><small className="table-sub">{new Date(`${x.date}T00:00:00`).toLocaleDateString('en', { weekday: 'long' })}</small></td><td>{x.employee?.full_name}</td><td>{x.pod?.name || '—'}</td><td>{x.brand?.name}</td><td>{x.process?.name}</td><td>{x.shift?.name}</td><td><span className="status-tag tag-green">Working</span></td>{canManage && roster.status === 'draft' && <td><div className="inline-actions"><button className="small-button" onClick={() => { setEditForm({ employee_id: x.employee_id, brand_process_id: x.brand_process_id, shift_id: x.shift_id, date: x.date, action: 'update', assignment_id: x.id }); document.getElementById('roster-edit-form')?.scrollIntoView({ behavior: 'smooth', block: 'center' }) }}>Edit</button><button className="small-button danger" onClick={() => void editAssignment({ employee_id: x.employee_id, brand_process_id: x.brand_process_id, shift_id: x.shift_id, date: x.date, action: 'remove', assignment_id: x.id })}>Remove</button></div></td>}</tr>)}</tbody></table>{rows.length > 250 && <div className="empty-inline">Showing the first 250 of {rows.length} entries. Export CSV for the complete schedule.</div>}</div></div></>}
    <div className="card directory-card"><div className="directory-tools"><div><b>Saved rosters</b><span>Open a schedule to inspect its saved versions.</span></div></div>{roster && versions && versions.length > 1 && <div className="directory-tools"><div><b>Compare versions</b><span>See added, removed, and changed shifts between saved versions.</span></div><div className="tool-actions"><label className="compact-filter">From<select value={compareLeft || versions.at(-1)?.id || ''} onChange={e => { setCompareLeft(e.target.value); setComparison(null) }}>{versions.map(v => <option key={v.id} value={v.id}>Version {v.version_number} · {v.solver_status}</option>)}</select></label><label className="compact-filter">To<select value={compareRight || versions[0]?.id || ''} onChange={e => { setCompareRight(e.target.value); setComparison(null) }}>{versions.map(v => <option key={v.id} value={v.id}>Version {v.version_number} · {v.solver_status}</option>)}</select></label><button className="btn btn-outline" onClick={() => void compareVersions()}>Compare</button></div></div>}{comparison && <div className="saved-rosters"><div className="empty-inline">{comparison.summary.added} added · {comparison.summary.removed} removed · {comparison.summary.modified} changed</div>{comparison.added.slice(0, 20).map((x, i) => <div className="saved-roster" key={`a-${i}`}><span><b>Added · {x.employee}</b><small>{x.date} · {x.brand} / {x.process} · {x.shift}</small></span></div>)}{comparison.removed.slice(0, 20).map((x, i) => <div className="saved-roster" key={`r-${i}`}><span><b>Removed · {x.employee}</b><small>{x.date} · {x.brand} / {x.process} · {x.shift}</small></span></div>)}{comparison.modified.slice(0, 20).map((x, i) => <div className="saved-roster" key={`m-${i}`}><span><b>Changed · {x.after.employee}</b><small>{x.after.date} · {x.after.brand} / {x.after.process} · {x.before.shift} → {x.after.shift}</small></span></div>)}</div>}<div className="saved-rosters">{rosters?.map(r => <button className="saved-roster" key={r.id} onClick={() => { setCompareLeft(''); setCompareRight(''); setComparison(null); void selectedRoster(r.id) }}><div className="attention-icon attention-purple"><CalendarDays size={16} /></div><span><b>{r.name}</b><small>{r.year}-{String(r.month).padStart(2, '0')} · {r.status}</small></span><ArrowUpRight size={14} /></button>)}{!rosters?.length && <div className="empty-inline">Generate the first roster to see saved schedules.</div>}</div></div>
  </>
}

function LeavePage() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const { data: leaves = [], isLoading: leavesLoading, error: leavesError } = useQuery({ queryKey: ['leaves'], queryFn: () => api<LeaveRecord[]>('/leaves') })
  const { data: employeePage, isLoading: employeesLoading, error: employeesError } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500') })
  const employees = employeePage?.items ?? []
  const [form, setForm] = useState({ employee_id: user?.employee_id || '', leave_type: 'planned', start_date: '', end_date: '', reason: '' })
  const [error, setError] = useState('')
  const manager = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const submit = async (e: React.FormEvent) => { e.preventDefault(); setError(''); try { await post('/leaves', form); await qc.invalidateQueries({ queryKey: ['leaves'] }); await qc.invalidateQueries({ queryKey: ['dashboard'] }) } catch (x) { setError((x as Error).message) } }
  const decide = async (id: string, status: string) => { setError(''); try { await post(`/leaves/${id}/decision`, { values: { status } }); await qc.invalidateQueries({ queryKey: ['leaves'] }); await qc.invalidateQueries({ queryKey: ['dashboard'] }) } catch (cause) { setError((cause as Error).message) } }
  return <>
    <PageHeading eyebrow="TEAM AVAILABILITY" title="Leave requests" subtitle="Review requests and keep approved time away in the schedule model." />
    {leavesError && <div className="error-banner" role="alert">Could not load leave requests: {leavesError.message}</div>}
    {manager && employeesError && <div className="error-banner" role="alert">Could not load employee choices: {employeesError.message}</div>}
    <div className="card create-card"><div className="card-head"><div><div className="eyebrow">NEW REQUEST</div><h3>Submit leave</h3></div><span className="helper-note">Pending leave is a warning; only approved leave blocks scheduling.</span></div>
      <form className="record-form" onSubmit={submit}>
        {manager && <label>Employee<select required disabled={employeesLoading || !!employeesError} value={form.employee_id} onChange={e => setForm(x => ({ ...x, employee_id: e.target.value }))}><option value="">{employeesLoading ? 'Loading employees…' : 'Choose employee'}</option>{employees.map(e => <option value={String(e.id)} key={String(e.id)}>{String(e.full_name)}</option>)}</select></label>}
        <label>Leave type<select value={form.leave_type} onChange={e => setForm(x => ({ ...x, leave_type: e.target.value }))}>{['planned', 'sick', 'casual', 'emergency', 'unpaid'].map(x => <option key={x}>{x}</option>)}</select></label>
        <label>Start date<input type="date" required value={form.start_date} onChange={e => setForm(x => ({ ...x, start_date: e.target.value }))} /></label>
        <label>End date<input type="date" required value={form.end_date} onChange={e => setForm(x => ({ ...x, end_date: e.target.value }))} /></label>
        <label>Reason<input value={form.reason} onChange={e => setForm(x => ({ ...x, reason: e.target.value }))} placeholder="Optional details" /></label>
        <div className="form-actions"><button className="btn btn-primary">Submit request</button></div>
      </form>{error && <div className="error-banner" role="alert">{error}</div>}
    </div>
    <div className="card directory-card"><div className="directory-tools"><div><b>{leaves.length} leave requests</b><span>Approval history and status</span></div></div>
      <div className="table-scroll">{leavesLoading ? <div className="loading-row">Loading leave requests…</div> : <table className="data-table"><thead><tr><th>Employee</th><th>Type</th><th>Dates</th><th>Reason</th><th>Status</th>{manager && <th>Decision</th>}</tr></thead><tbody>{leaves.map(x => <tr key={x.id}><td>{String(employees.find(e => e.id === x.employee_id)?.full_name || 'Employee')}</td><td>{x.leave_type}</td><td>{x.start_date} – {x.end_date}</td><td>{x.reason || '—'}</td><td><span className={`status-tag ${x.status === 'approved' ? 'tag-green' : x.status === 'rejected' ? 'tag-grey' : 'tag-amber'}`}>{x.status}</span></td>{manager && <td>{x.status === 'pending' && <div className="inline-actions"><button className="small-button" onClick={() => void decide(x.id, 'approved')}>Approve</button><button className="small-button danger" onClick={() => void decide(x.id, 'rejected')}>Reject</button></div>}</td>}</tr>)}</tbody></table>}</div>
    </div>
  </>
}

function CompOffPage() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const { data: requests } = useQuery({ queryKey: ['comp-offs'], queryFn: () => api<CompOffRecord[]>('/comp-offs') })
  const { data: employees } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500') })
  const manager = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const [form, setForm] = useState({ employee_id: user?.employee_id || '', earned_date: '', requested_date: '', reason: '' })
  const [error, setError] = useState('')
  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError('')
    try {
      await post('/comp-offs', { values: form })
      await qc.invalidateQueries({ queryKey: ['comp-offs'] })
      setForm(x => ({ ...x, earned_date: '', requested_date: '', reason: '' }))
    } catch (cause) { setError((cause as Error).message) }
  }
  const decide = async (id: string, status: 'approved' | 'rejected') => {
    setError('')
    try {
      await post(`/comp-offs/${id}/decision`, { values: { status } })
      await qc.invalidateQueries({ queryKey: ['comp-offs'] })
      await qc.invalidateQueries({ queryKey: ['availability'] })
    } catch (cause) { setError((cause as Error).message) }
  }
  return <>
    <PageHeading eyebrow="TEAM AVAILABILITY" title="Comp-off requests" subtitle="Request earned time off and record manager decisions." />
    <div className="card create-card"><div className="card-head"><div><div className="eyebrow">NEW REQUEST</div><h3>Request comp-off</h3></div><span className="helper-note">Approval blocks the requested date and revalidates saved drafts.</span></div>
      <form className="record-form" onSubmit={submit}>
        {manager && <label>Employee<select required value={form.employee_id} onChange={event => setForm(x => ({ ...x, employee_id: event.target.value }))}><option value="">Choose employee</option>{employees?.items.map(employee => <option key={employee.id} value={employee.id}>{String(employee.full_name)}</option>)}</select></label>}
        <label>Earned on<input type="date" required value={form.earned_date} onChange={event => setForm(x => ({ ...x, earned_date: event.target.value }))} /></label>
        <label>Requested day off<input type="date" required value={form.requested_date} onChange={event => setForm(x => ({ ...x, requested_date: event.target.value }))} /></label>
        <label>Reason<input value={form.reason} onChange={event => setForm(x => ({ ...x, reason: event.target.value }))} placeholder="Optional details" /></label>
        <div className="form-actions"><button className="btn btn-primary">Submit request</button></div>
      </form>{error && <div className="error-banner">{error}</div>}
    </div>
    <div className="card directory-card"><div className="directory-tools"><div><b>{requests?.length ?? 0} comp-off requests</b><span>Approval status and dates</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Employee</th><th>Earned date</th><th>Requested date</th><th>Reason</th><th>Status</th>{manager && <th>Decision</th>}</tr></thead><tbody>{requests?.map(request => <tr key={request.id}><td>{String(employees?.items.find(employee => employee.id === request.employee_id)?.full_name || 'Employee')}</td><td>{request.earned_date}</td><td>{request.requested_date}</td><td>{request.reason || '—'}</td><td><span className={`status-tag ${request.status === 'approved' ? 'tag-green' : request.status === 'rejected' ? 'tag-grey' : 'tag-amber'}`}>{request.status}</span></td>{manager && <td>{request.status === 'pending' && <div className="inline-actions"><button className="small-button" onClick={() => void decide(request.id, 'approved')}>Approve</button><button className="small-button danger" onClick={() => void decide(request.id, 'rejected')}>Reject</button></div>}</td>}</tr>)}</tbody></table>{!requests?.length && <div className="empty-inline">No comp-off requests yet.</div>}</div></div>
  </>
}

function AvailabilityPage() {
  const qc = useQueryClient()
  const { data } = useQuery({ queryKey: ['availability'], queryFn: () => api<AvailabilityRecord[]>('/availability') })
  const { data: employees } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: Item[] }>('/employees?limit=500') })
  const [form, setForm] = useState({ employee_id: '', date: '', status: 'unavailable', reason: '', mandatory: true })
  const submit = async (e: React.FormEvent) => { e.preventDefault(); await post('/availability', form); await qc.invalidateQueries({ queryKey: ['availability'] }) }
  return <><PageHeading eyebrow="CAPACITY INPUTS" title="Availability" subtitle="Record dated restrictions before the solver builds coverage." /><div className="card create-card"><div className="card-head"><div><div className="eyebrow">DATE RESTRICTION</div><h3>Update availability</h3></div><span className="helper-note">Mandatory restrictions affect optimization; preferences remain soft.</span></div><form className="record-form" onSubmit={submit}><label>Employee<select required value={form.employee_id} onChange={e => setForm(x => ({ ...x, employee_id: e.target.value }))}><option value="">Choose employee</option>{employees?.items.map(e => <option key={e.id} value={e.id}>{String(e.full_name)}</option>)}</select></label><label>Date<input type="date" required value={form.date} onChange={e => setForm(x => ({ ...x, date: e.target.value }))} /></label><label>Availability<select value={form.status} onChange={e => setForm(x => ({ ...x, status: e.target.value }))}><option value="unavailable">Unavailable</option><option value="partial">Partially available</option><option value="available">Available</option></select></label><label>Reason<input value={form.reason} onChange={e => setForm(x => ({ ...x, reason: e.target.value }))} /></label><label className="checkbox-label"><input type="checkbox" checked={form.mandatory} onChange={e => setForm(x => ({ ...x, mandatory: e.target.checked }))} /> Mandatory scheduling restriction</label><div className="form-actions"><button className="btn btn-primary">Save availability</button></div></form></div><div className="card directory-card"><div className="directory-tools"><div><b>{data?.length ?? 0} availability records</b><span>Saved restrictions</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Employee</th><th>Date</th><th>Status</th><th>Reason</th><th>Restriction</th></tr></thead><tbody>{data?.map(x => <tr key={x.id}><td>{String(employees?.items.find(e => e.id === x.employee_id)?.full_name || 'Employee')}</td><td>{x.date}</td><td>{x.status}</td><td>{x.reason || '—'}</td><td>{x.mandatory ? 'Mandatory' : 'Preference'}</td></tr>)}</tbody></table></div></div></>
}

function HolidayPage() {
  const qc = useQueryClient()
  const { user } = useAuth()
  const canManage = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const { data } = useQuery({ queryKey: ['holidays'], queryFn: () => api<HolidayRecord[]>('/holidays') })
  const [form, setForm] = useState({ name: '', date: '', region: 'Fictional DataStraw demo calendar', applies_to: ['organization'] })
  const [editingId, setEditingId] = useState<string | null>(null)
  const [appliesToText, setAppliesToText] = useState('organization')
  const [error, setError] = useState('')
  const reset = () => { setEditingId(null); setAppliesToText('organization'); setForm({ name: '', date: '', region: 'Fictional DataStraw demo calendar', applies_to: ['organization'] }) }
  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    const values = { ...form, applies_to: appliesToText.split(',').map(value => value.trim()).filter(Boolean) }
    try {
      if (editingId) await patch(`/holidays/${editingId}`, values)
      else await post('/holidays', values)
      reset()
      await qc.invalidateQueries({ queryKey: ['holidays'] })
    } catch (cause) { setError((cause as Error).message) }
  }
  const edit = (holiday: HolidayRecord) => {
    setEditingId(holiday.id)
    setForm({ name: holiday.name, date: holiday.date, region: holiday.region, applies_to: holiday.applies_to || ['organization'] })
    setAppliesToText((holiday.applies_to || ['organization']).join(', '))
    setError('')
  }
  const toggleActive = async (holiday: HolidayRecord) => {
    setError('')
    try {
      if (holiday.active) await post(`/holidays/${holiday.id}/deactivate`, {})
      else await patch(`/holidays/${holiday.id}`, { active: true })
      await qc.invalidateQueries({ queryKey: ['holidays'] })
    } catch (cause) { setError((cause as Error).message) }
  }
  return <>
    <PageHeading eyebrow="OPERATING CALENDARS" title="Holiday calendar" subtitle="Configure organization dates with an explicit fictional sample region." />
    {canManage && <div className="card create-card"><div className="card-head"><div><div className="eyebrow">{editingId ? 'EDIT A DATE' : 'ADD A DATE'}</div><h3>{editingId ? 'Update public holiday' : 'New public holiday'}</h3></div><span className="helper-note">Seeded sample dates are fictional, not an authoritative holiday calendar.</span></div><form className="record-form" onSubmit={submit}><label>Holiday name<input required value={form.name} onChange={e => setForm(x => ({ ...x, name: e.target.value }))} /></label><label>Date<input type="date" required value={form.date} onChange={e => setForm(x => ({ ...x, date: e.target.value }))} /></label><label>Region<input value={form.region} onChange={e => setForm(x => ({ ...x, region: e.target.value }))} /></label><label>Applies to<input value={appliesToText} onChange={e => setAppliesToText(e.target.value)} /><small>Enter organization or comma-separated brand/process IDs (or brand:ID / process:ID).</small></label><div className="form-actions"><button className="btn btn-primary"><Plus size={15} /> {editingId ? 'Save changes' : 'Add date'}</button>{editingId && <button className="btn btn-outline" type="button" onClick={reset}>Cancel</button>}</div></form>{error && <div className="error-banner">{error}</div>}</div>}
    <div className="card directory-card"><div className="directory-tools"><div><b>{data?.length ?? 0} calendar dates</b><span>Inactive dates remain in history but do not affect scheduling.</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Date</th><th>Holiday</th><th>Region</th><th>Applies to</th><th>Status</th>{canManage && <th>Actions</th>}</tr></thead><tbody>{data?.map(x => <tr key={x.id}><td>{new Date(`${x.date}T00:00:00`).toLocaleDateString('en', { day: '2-digit', month: 'short', year: 'numeric' })}</td><td>{x.name}</td><td>{x.region}</td><td>{x.applies_to?.join(', ')}</td><td><span className={`status-tag ${x.active ? 'tag-green' : 'tag-grey'}`}>{x.active ? 'Active' : 'Inactive'}</span></td>{canManage && <td><div className="inline-actions"><button className="small-button" onClick={() => edit(x)}>Edit</button><button className={`small-button ${x.active ? 'danger' : ''}`} onClick={() => void toggleActive(x)}>{x.active ? 'Deactivate' : 'Reactivate'}</button></div></td>}</tr>)}</tbody></table>{!data?.length && <div className="empty-inline">No holiday dates configured.</div>}</div></div>
  </>
}

function ReportsPage() {
  const currentDate = new Date()
  const [month, setMonth] = useState(currentDate.getMonth() + 1)
  const [year, setYear] = useState(currentDate.getFullYear())
  const { data } = useQuery({ queryKey: ['workload', year, month], queryFn: () => api<Array<{ employee_id: string; employee: string; assignments: number; hours: number }>>(`/reports/workload?year=${year}&month=${month}`) })
  const { data: coverage, error: coverageError, isLoading: coverageLoading } = useQuery({
    queryKey: ['coverage-report', year, month],
    queryFn: () => api<{ roster: { name: string; status: string; version_number: number; solver_status: string; validation: { valid?: boolean; critical_count?: number } }; days_in_month: number; rows: Array<{ brand_id: string; brand_name: string; process_id: string; process_name: string; cells: Array<{ day: number; required: number; assigned: number; status: 'covered' | 'gap' | 'closed' | 'over' }> }> } | null>(`/reports/coverage?year=${year}&month=${month}`),
  })
  const period = new Date(year, month - 1).toLocaleString('en', { month: 'long', year: 'numeric' })
  const gaps = coverage?.rows.reduce((total, row) => total + row.cells.filter(cell => cell.status === 'gap' || cell.status === 'over').length, 0) ?? 0
  return <>
    <PageHeading eyebrow="REPORTING & ANALYTICS" title="Workload & coverage" subtitle="Review employee hours and daily staffing coverage for the latest saved roster version." />
    <section className="card coverage-report-card" aria-label="Process coverage heatmap">
      <div className="directory-tools coverage-report-tools">
        <div><b>Daily coverage by brand and process</b><span>{coverage ? `${coverage.roster.name} · Version ${coverage.roster.version_number} · ${coverage.roster.solver_status}${gaps ? ` · ${gaps} days need review` : ' · No coverage gaps'}` : period}</span></div>
        <div className="coverage-period-controls">
          <label>Month<select aria-label="Report month" value={month} onChange={event => setMonth(Number(event.target.value))}>{Array.from({ length: 12 }, (_, index) => <option key={index + 1} value={index + 1}>{new Date(2026, index, 1).toLocaleString('en', { month: 'long' })}</option>)}</select></label>
          <label>Year<input aria-label="Report year" type="number" min="2000" max="2200" value={year} onChange={event => setYear(Number(event.target.value))} /></label>
        </div>
      </div>
      {coverageError && <div className="error-banner">Unable to load coverage report: {coverageError.message}</div>}
      {coverageLoading ? <div className="loading-row">Loading process coverage…</div> : coverage?.rows.length ? <>
        <div className="coverage-legend" aria-label="Coverage legend"><span><i className="coverage-swatch covered" /> Covered</span><span><i className="coverage-swatch gap" /> Staffing gap</span><span><i className="coverage-swatch closed" /> Closed</span><span><i className="coverage-swatch over" /> Assigned while closed</span></div>
        <div className="coverage-heatmap-scroll"><table className="coverage-heatmap"><thead><tr><th scope="col">Brand · process</th>{Array.from({ length: coverage.days_in_month }, (_, index) => <th key={index + 1} scope="col">{index + 1}</th>)}</tr></thead><tbody>{coverage.rows.map(row => <tr key={`${row.brand_id}:${row.process_id}`}><th scope="row"><span>{row.brand_name}</span><small>{row.process_name}</small></th>{row.cells.map(cell => <td key={cell.day} className={`coverage-cell coverage-${cell.status}`} title={`${row.brand_name} · ${row.process_name} · ${period} ${cell.day}: ${cell.assigned} assigned / ${cell.required} required`} aria-label={`${row.brand_name}, ${row.process_name}, day ${cell.day}: ${cell.assigned} assigned of ${cell.required} required, ${cell.status}`}><span>{cell.status === 'closed' ? '—' : `${cell.assigned}/${cell.required}`}</span></td>)}</tr>)}</tbody></table></div>
      </> : <div className="empty-state"><div className="empty-chart-icon"><Activity size={20} /></div><b>{coverage ? 'No process coverage to report' : 'No roster available for this period'}</b><span>{coverage ? 'The latest saved roster has no visible active brand-process rows.' : 'Generate a roster to compare assigned staffing with coverage requirements.'}</span><a className="btn btn-outline" href="/rosters">Open planner <ArrowUpRight size={14} /></a></div>}
    </section>
    <div className="card directory-card workload-report-card"><div className="directory-tools"><div><b>{data?.length ?? 0} employees with assignments</b><span>{period}</span></div></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Employee</th><th>Assignments</th><th>Scheduled hours</th><th>Workload</th></tr></thead><tbody>{data?.map(x => <tr key={x.employee_id}><td><b>{x.employee}</b></td><td>{x.assignments}</td><td>{x.hours.toFixed(1)} h</td><td><div className="load-track"><div className="load-fill" style={{ width: `${Math.min(100, x.hours / 160 * 100)}%` }} /></div></td></tr>)}</tbody></table>{!data?.length && <div className="empty-inline">No workload for the selected month.</div>}</div></div>
  </>
}

function App() {
  return <Routes><Route path="/login" element={<Login />} /><Route path="/*" element={<Protected><Shell /></Protected>} /></Routes>
}

export default App
