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
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(init.body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new Error(body.detail || `Request failed (${response.status})`)
  }
  return response.status === 204 ? (undefined as T) : response.json()
}

export const post = (path: string, data: unknown) => api(path, { method: 'POST', body: JSON.stringify(data) })
export const patch = (path: string, values: unknown) => api(path, { method: 'PATCH', body: JSON.stringify({ values }) })

export function useSupabase() {
  const url = import.meta.env.VITE_SUPABASE_URL
  const key = import.meta.env.VITE_SUPABASE_ANON_KEY
  return url && key ? { url, key } : null
}
