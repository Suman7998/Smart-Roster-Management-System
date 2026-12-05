import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { createClient, type Session } from '@supabase/supabase-js'
import { api, getToken, post, setToken, useSupabase } from './api'

export type User = { id: string; email: string; full_name: string; role: string; employee_id: string | null; organization_id: string }
type AuthValue = { user: User | null; ready: boolean; error: string; recovery: boolean; signIn: (email: string, password: string) => Promise<void>; signOut: () => Promise<void>; resetPassword: (email: string) => Promise<void>; updatePassword: (password: string) => Promise<void> }
const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const config = useSupabase()
  const supabaseUrl = config?.url
  const supabaseKey = config?.key
  const supabase = useMemo(() => supabaseUrl && supabaseKey ? createClient(supabaseUrl, supabaseKey, { auth: { persistSession: true, autoRefreshToken: true } }) : null, [supabaseUrl, supabaseKey])
  const [user, setUser] = useState<User | null>(null)
  const [ready, setReady] = useState(() => !config && !getToken())
  const [error, setError] = useState('')
  const [recovery, setRecovery] = useState(() => typeof window !== 'undefined' && new URLSearchParams(window.location.search).get('recovery') === '1')

  useEffect(() => {
    let mounted = true
    const loadProfile = async (token: string) => {
      setToken(token)
      try {
        const profile = await api<User>('/auth/me')
        if (mounted) setUser(profile)
      } catch {
        setToken(null)
        if (mounted) setUser(null)
      } finally {
        if (mounted) setReady(true)
      }
    }
    if (supabase) {
      supabase.auth.getSession().then(({ data }) => {
        if (data.session) void loadProfile(data.session.access_token)
        else setReady(true)
      })
      const { data: listener } = supabase.auth.onAuthStateChange((event, session: Session | null) => {
        if (event === 'PASSWORD_RECOVERY') setRecovery(true)
        if (session) {
          setToken(session.access_token)
          void loadProfile(session.access_token)
        } else {
          setToken(null)
          setUser(null)
          setReady(true)
        }
      })
      return () => { mounted = false; listener.subscription.unsubscribe() }
    }
    const token = getToken()
    if (token) void loadProfile(token).finally(() => { if (mounted) setReady(true) })
    return () => { mounted = false }
  }, [supabase])

  const signIn = async (email: string, password: string) => {
    setError('')
    try {
      if (supabase) {
        const { data, error: authError } = await supabase.auth.signInWithPassword({ email, password })
        if (authError) throw authError
        if (!data.session) throw new Error('No authenticated session was returned.')
        setToken(data.session.access_token)
        setUser(await api<User>('/auth/me'))
      } else {
        const result = await post('/auth/login', { email, password }) as { access_token: string; user: User }
        setToken(result.access_token)
        setUser(result.user)
      }
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : 'Sign in failed.'
      setError(message)
      throw new Error(message, { cause })
    }
  }
  const signOut = async () => {
    if (supabase) await supabase.auth.signOut()
    setToken(null)
    setUser(null)
  }
  const resetPassword = async (email: string) => {
    if (!supabase) throw new Error('Password recovery email requires Supabase Auth configuration. No email provider is configured for local development.')
    const { error: resetError } = await supabase.auth.resetPasswordForEmail(email, { redirectTo: `${window.location.origin}/login?recovery=1` })
    if (resetError) throw resetError
  }
  const updatePassword = async (password: string) => {
    if (!supabase) throw new Error('Password recovery requires Supabase Auth.')
    const { error: updateError } = await supabase.auth.updateUser({ password })
    if (updateError) throw updateError
    setRecovery(false)
    window.history.replaceState({}, '', '/login')
  }
  return <AuthContext.Provider value={{ user, ready, error, recovery, signIn, signOut, resetPassword, updatePassword }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}
