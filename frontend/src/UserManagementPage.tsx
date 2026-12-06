import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Plus, ShieldCheck } from 'lucide-react'
import { api, patch, post } from './api'
import { useAuth } from './auth'

type UserProfile = { id: string; email: string; full_name: string; role: string; employee_id: string | null; active: boolean }
type EmployeeOption = { id: string; full_name: string; employee_code: string }
const roles = ['super_admin', 'operations_manager', 'pod_lead', 'employee', 'read_only_viewer']

export default function UserManagementPage() {
  const client = useQueryClient()
  const { user } = useAuth()
  const isManager = ['super_admin', 'operations_manager'].includes(user?.role || '')
  const { data: profiles = [], isLoading, error } = useQuery({ queryKey: ['users'], queryFn: () => api<UserProfile[]>('/users'), enabled: isManager })
  const { data: employeePage, isLoading: employeesLoading, error: employeesError } = useQuery({ queryKey: ['employees-options'], queryFn: () => api<{ items: EmployeeOption[] }>('/employees?limit=500'), enabled: isManager })
  const employees = employeePage?.items ?? []
  const [form, setForm] = useState({ auth_user_id: '', email: '', full_name: '', role: 'read_only_viewer', employee_id: '' })
  const [notice, setNotice] = useState('')
  const [saving, setSaving] = useState(false)
  const submit = async (event: React.FormEvent) => {
    event.preventDefault(); setNotice(''); setSaving(true)
    try {
      await post('/users', { ...form, employee_id: form.employee_id || null })
      setForm({ auth_user_id: '', email: '', full_name: '', role: 'read_only_viewer', employee_id: '' })
      await client.invalidateQueries({ queryKey: ['users'] })
      setNotice('Profile linked. The user can sign in with their Supabase Auth account.')
    } catch (cause) { setNotice((cause as Error).message) }
    finally { setSaving(false) }
  }
  const update = async (profile: UserProfile, values: Record<string, unknown>) => {
    setNotice('')
    try { await patch(`/users/${profile.id}`, values); await client.invalidateQueries({ queryKey: ['users'] }) }
    catch (cause) { setNotice((cause as Error).message) }
  }
  if (!isManager) return <><div className="page-heading"><div><div className="eyebrow">ACCESS CONTROL</div><h1>Not available</h1><p>User administration is restricted to operations managers.</p></div></div></>
  return <>
    <div className="page-heading"><div><div className="eyebrow">ACCESS CONTROL</div><h1>Users & roles</h1><p>Link Supabase Auth accounts to organization profiles and set their server-enforced role.</p></div></div>
    <div className="card create-card"><div className="card-head"><div><div className="eyebrow">SUPABASE AUTH ACCOUNT</div><h3>Link a user profile</h3></div><ShieldCheck size={18} /></div><p className="helper-note">Create the user in Supabase Auth first. This form never handles or stores their password.</p><form className="record-form" onSubmit={submit}>
      <label>Auth user UUID<input required minLength={36} maxLength={36} value={form.auth_user_id} onChange={event => setForm(value => ({ ...value, auth_user_id: event.target.value }))} placeholder="00000000-0000-0000-0000-000000000000" /></label>
      <label>Email<input required type="email" value={form.email} onChange={event => setForm(value => ({ ...value, email: event.target.value }))} /></label>
      <label>Full name<input required minLength={2} value={form.full_name} onChange={event => setForm(value => ({ ...value, full_name: event.target.value }))} /></label>
      <label>Role<select value={form.role} onChange={event => setForm(value => ({ ...value, role: event.target.value }))}>{roles.map(role => <option key={role} value={role}>{role.replaceAll('_', ' ')}</option>)}</select></label>
      <label>Employee link (for employee and pod lead)<select value={form.employee_id} onChange={event => setForm(value => ({ ...value, employee_id: event.target.value }))}><option value="">No employee link</option>{employees.map(employee => <option key={employee.id} value={employee.id}>{employee.full_name} · {employee.employee_code}</option>)}</select></label>
      <div className="form-actions"><button className="btn btn-primary" disabled={saving}><Plus size={15} /> {saving ? 'Linking…' : 'Link profile'}</button></div>
    </form>{notice && <div className={notice.startsWith('Profile linked') ? 'success-banner' : 'error-banner'} role="status">{notice}</div>}{employeesLoading && <div className="loading-row">Loading employee choices…</div>}{employeesError && <div className="error-banner" role="alert">Could not load employee choices: {employeesError.message}</div>}</div>
    <div className="card directory-card"><div className="directory-tools"><div><b>{profiles.length} organization users</b><span>Roles are checked by the API on every request</span></div></div>{error && <div className="error-banner">{error.message}</div>}{isLoading ? <div className="loading-row">Loading user profiles…</div> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Name</th><th>Email</th><th>Employee</th><th>Role</th><th>State</th><th>Action</th></tr></thead><tbody>{profiles.map(profile => { const employee = employees.find(item => item.id === profile.employee_id); return <tr key={profile.id}><td>{profile.full_name}</td><td>{profile.email}</td><td>{employee ? `${employee.full_name} · ${employee.employee_code}` : '—'}</td><td><select aria-label={`Role for ${profile.email}`} value={profile.role} onChange={event => void update(profile, { role: event.target.value })}>{roles.filter(role => role !== 'super_admin' || user?.role === 'super_admin' || profile.role === 'super_admin').map(role => <option key={role} value={role}>{role.replaceAll('_', ' ')}</option>)}</select></td><td>{profile.active ? 'Active' : 'Inactive'}</td><td><button className={`small-button ${profile.active ? 'danger' : ''}`} disabled={profile.id === user?.id} onClick={() => void update(profile, { active: !profile.active })}>{profile.active ? 'Deactivate' : 'Reactivate'}</button></td></tr> })}</tbody></table></div>}</div>
  </>
}
