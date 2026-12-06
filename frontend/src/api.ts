export const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api'
const LOCAL_TOKEN_KEY = 'roster.session'

export function getToken(): string | null {
  return sessionStorage.getItem(LOCAL_TOKEN_KEY)
}

export function setToken(token: string | null) {
  if (token) sessionStorage.setItem(LOCAL_TOKEN_KEY, token)
  else sessionStorage.removeItem(LOCAL_TOKEN_KEY)
}

export async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken()
  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...init.headers,
      },
    })
  } catch (cause) {
    if (cause instanceof TypeError) {
      throw new Error('The API could not be reached. Check your connection and retry. Before retrying a save, refresh the list to check whether it was saved.', { cause })
    }
    throw cause
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail || `Request failed (${response.status})`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const post = (path: string, data: unknown) => api(path, { method: 'POST', body: JSON.stringify(data) })
export const patch = (path: string, values: unknown) => api(path, { method: 'PATCH', body: JSON.stringify({ values }) })

export type SchedulingJob<T = Record<string, unknown>> = {
  job_id: string
  kind: 'generate' | 'reoptimize'
  status: 'queued' | 'running' | 'succeeded' | 'failed'
  stage: string
  result: T | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export async function waitForSchedulingJob<T>(jobId: string, onUpdate?: (job: SchedulingJob<T>) => void): Promise<T> {
  const deadline = Date.now() + 20 * 60 * 1000
  let delay = 700
  while (Date.now() < deadline) {
    const job = await api<SchedulingJob<T>>(`/scheduling-jobs/${encodeURIComponent(jobId)}`)
    onUpdate?.(job)
    if (job.status === 'failed') throw new Error(job.error || 'Roster scheduling failed.')
    if (job.status === 'succeeded') {
      if (job.result === null) throw new Error('The scheduling job completed without a roster result. Contact an administrator.')
      return job.result
    }
    await new Promise(resolve => window.setTimeout(resolve, delay))
    delay = Math.min(2000, delay + 300)
  }
  throw new Error(`Scheduling job ${jobId} is still running. Check Recent scheduling jobs before retrying.`)
}

export async function runSchedulingJob<T>(path: string, payload: unknown, onUpdate?: (job: SchedulingJob<T>) => void): Promise<T> {
  const accepted = await post(path, payload) as SchedulingJob<T>
  if (!accepted.job_id) throw new Error('The API did not return a scheduling job ID.')
  onUpdate?.(accepted)
  return waitForSchedulingJob<T>(accepted.job_id, onUpdate)
}

export function useSupabase() {
  const url = import.meta.env.VITE_SUPABASE_URL
  const key = import.meta.env.VITE_SUPABASE_ANON_KEY
  return url && key ? { url, key } : null
}
