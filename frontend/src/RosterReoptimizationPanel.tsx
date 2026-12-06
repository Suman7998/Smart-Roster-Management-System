import { useState, type FormEvent } from 'react'
import { runSchedulingJob, type SchedulingJob } from './api'

type ReoptimizationResult = {
  version_id: string
  version_number: number
  solver_status: string
  assignment_count: number
  preserved_assignment_count: number
  full_month_fallback_available: boolean
}

type Props = {
  rosterId: string
  baseVersionId: string
  year: number
  month: number
  onComplete: (versionId: string) => Promise<void>
  onFullMonthFallback: () => Promise<void>
}

function isoDate(year: number, month: number, day: number) {
  return `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

export default function RosterReoptimizationPanel({ rosterId, baseVersionId, year, month, onComplete, onFullMonthFallback }: Props) {
  const lastDay = new Date(year, month, 0).getDate()
  const [startDate, setStartDate] = useState(isoDate(year, month, 1))
  const [endDate, setEndDate] = useState(isoDate(year, month, lastDay))
  const [busy, setBusy] = useState(false)
  const [fallbackBusy, setFallbackBusy] = useState(false)
  const [error, setError] = useState('')
  const [result, setResult] = useState<ReoptimizationResult | null>(null)
  const [stage, setStage] = useState('')

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    setResult(null)
    setStage('Queued · waiting for scheduler')
    try {
      const solved = await runSchedulingJob<ReoptimizationResult>(`/rosters/${rosterId}/reoptimize`, {
        base_version_id: baseVersionId,
        start_date: startDate,
        end_date: endDate,
        time_limit_seconds: 30,
      }, (job: SchedulingJob<ReoptimizationResult>) => setStage(`${job.status} · ${job.stage.replaceAll('_', ' ')}`))
      setResult(solved)
      await onComplete(solved.version_id)
    } catch (cause) {
      setError((cause as Error).message)
    } finally {
      setBusy(false)
      setStage('')
    }
  }

  const runFallback = async () => {
    setFallbackBusy(true)
    setError('')
    try {
      await onFullMonthFallback()
    } catch (cause) {
      setError((cause as Error).message)
    } finally {
      setFallbackBusy(false)
    }
  }

  return <section className="card reoptimization-panel" aria-labelledby="reoptimization-title">
    <div className="card-head"><div><div className="eyebrow">CHANGE IMPACT</div><h3 id="reoptimization-title">Re-optimize affected dates</h3></div><span className="helper-note">Assignments outside the selected range stay fixed.</span></div>
    <form className="reoptimization-form" onSubmit={submit}>
      <label>From<input type="date" min={isoDate(year, month, 1)} max={isoDate(year, month, lastDay)} required value={startDate} onChange={event => setStartDate(event.target.value)} /></label>
      <label>Through<input type="date" min={startDate} max={isoDate(year, month, lastDay)} required value={endDate} onChange={event => setEndDate(event.target.value)} /></label>
      <button className="btn btn-primary" disabled={busy || fallbackBusy || startDate > endDate}>{busy ? 'Re-optimizing…' : 'Re-optimize range'}</button>
    </form>
    {busy && <div className="empty-inline" role="status">{stage || 'Scheduling job is starting…'}</div>}
    {error && <div className="error-banner" role="alert">{error}</div>}
    {result && <div className="reoptimization-result" role="status"><span>Version {result.version_number} · {result.solver_status}</span><span>{result.preserved_assignment_count} assignments kept outside the range.</span>{result.full_month_fallback_available && <><p>The affected range could not be solved. Try a full-month reoptimization.</p><button className="btn btn-outline" type="button" disabled={fallbackBusy} onClick={() => void runFallback()}>{fallbackBusy ? 'Solving month…' : 'Run full-month reoptimization'}</button></>}</div>}
  </section>
}
