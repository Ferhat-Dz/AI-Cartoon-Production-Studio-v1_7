import React, { useEffect, useRef, useState } from 'react'
import { ScrollText, CheckCircle2, AlertTriangle, Loader2, Sparkles, RefreshCw } from 'lucide-react'

const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const SHOWN = ['transcript_approved', 'script_generating', 'script_blocked', 'script_ready', 'script_approved']
const BLOCKED_TEXT = {
  claude_api_missing: 'No Claude API key is configured.',
  claude_api_key_invalid: 'The Claude API key was rejected.',
  invalid_outline: 'Claude could not produce a valid scene outline.',
  output_truncated: 'Claude’s answer was cut off.',
  transcript_too_long: 'The transcript is too long for a single pass.',
  transcript_missing: 'The approved transcript file is missing.',
  provider_error: 'The Claude request failed.',
}

export default function ScriptPanel({ project, onProject }) {
  const [provider, setProvider] = useState(null)
  const [data, setData] = useState(null)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const timer = useRef(null)
  const id = project.project_id
  const status = project.status

  const refreshProject = async () => {
    const r = await fetch(`/api/projects/${id}`)
    if (r.ok) onProject(await r.json())
  }

  useEffect(() => { fetch('/api/script/status').then(r => r.json()).then(setProvider).catch(() => setProvider(null)) }, [])

  useEffect(() => {
    clearInterval(timer.current)
    if (status === 'script_generating') timer.current = setInterval(() => refreshProject().catch(() => {}), 3000)
    return () => clearInterval(timer.current)
  }, [status, id])

  useEffect(() => {
    setData(null)
    if (project.script_version) {
      fetch(`/api/projects/${id}/script`).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
    }
  }, [id, status, project.script_version])

  if (!SHOWN.includes(status) && !project.script_version) return null

  async function generate(force = false) {
    setError(''); setWorking(true)
    try {
      const q = force ? '?force=true' : ''
      const r = await fetch(`/api/projects/${id}/script/generate${q}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ feedback: feedback.trim() || null }),
      })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Could not start script generation')
      setFeedback(''); await refreshProject()
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }
  async function approve() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/script/approve`, { method: 'POST' })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Approval failed')
      onProject(body)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }

  const providerOk = provider?.ready
  const outline = data?.outline
  const chars = Object.fromEntries((outline?.characters || []).map(c => [c.character_id, c.name]))
  const canGenerate = ['transcript_approved', 'script_blocked'].includes(status)

  return <section className="panel transcript-panel">
    <div className="panel-head">
      <div><div className="section-kicker">STAGE 2 · SCRIPT DIRECTION</div><h2>Script &amp; scenes</h2></div>
      <ScrollText size={18} />
    </div>

    {provider && !providerOk && <div className="tp-provider warn"><AlertTriangle size={13} /> Claude not ready — {provider.hint || provider.reason}</div>}
    {provider && providerOk && <div className="tp-provider ok"><CheckCircle2 size={13} /> claude · {provider.model}</div>}

    {(canGenerate || status === 'script_ready') && <>
      <textarea className="sp-feedback" rows={2} value={feedback} onChange={e => setFeedback(e.target.value)}
        placeholder={status === 'script_ready' ? 'What should change? e.g. “Make chapter 2 more playful, add an infographic earlier.”' : 'Optional direction for the director (tone, characters, setting…)'} />
      <div className="tp-actions">
        {canGenerate && <button className="tp-primary" onClick={() => generate()} disabled={working || !providerOk}><Sparkles size={14} /> Generate script</button>}
        {status === 'script_ready' && <>
          <button className="tp-primary" onClick={approve} disabled={working}><CheckCircle2 size={14} /> Approve script</button>
          <button className="tp-ghost" onClick={() => generate()} disabled={working || !providerOk || !feedback.trim()}><RefreshCw size={13} /> Revise with notes</button>
        </>}
      </div>
    </>}

    {status === 'script_generating' && <div className="tp-status"><Loader2 size={15} className="spin" /> Planning scenes… this usually takes under a minute.</div>}

    {status === 'script_blocked' && <div className="tp-blocked"><AlertTriangle size={14} />
      <div><b>{BLOCKED_TEXT[project.blocked_reason] || 'Script generation is blocked.'}</b>{project.blocked_detail && <small>{project.blocked_detail}</small>}</div></div>}

    {outline && status !== 'script_generating' && <>
      <div className="tp-meta">
        <span>{outline.episode?.title || 'Untitled'}</span><span>{outline.chapters.length} chapters</span>
        <span>{outline.scenes.length} scenes</span><span>{outline.characters.length} characters</span><span>v{outline.version}</span>
      </div>
      {outline.episode?.central_idea && <p className="sp-idea">{outline.episode.central_idea}</p>}
      {outline.warnings?.length > 0 && <div className="tp-blocked"><AlertTriangle size={14} />
        <div><b>Pacing notes</b><small>{outline.warnings.join(' ')}</small></div></div>}
      <div className="tp-list sp-list">
        {outline.chapters.map(ch => <div key={ch.chapter_id}>
          <div className="sp-chapter"><b>{ch.title}</b><span>{fmt(ch.start_seconds)}–{fmt(ch.end_seconds)}</span></div>
          {outline.scenes.filter(s => s.chapter_id === ch.chapter_id).map(s => <div className="tp-seg" key={s.scene_id}>
            <span className="tp-time">{fmt(s.start_seconds)}</span>
            <span className={`sp-beat ${s.beat_type}`}>{s.beat_type.replace('_', ' ')}</span>
            <span>{s.purpose}{s.characters.length > 0 && <em className="sp-cast"> · {s.characters.map(c => chars[c]).join(', ')}</em>}</span>
          </div>)}
        </div>)}
      </div>
      {project.approvals?.script === 'approved' && <div className="tp-actions">
        <span className="tp-approved"><CheckCircle2 size={14} /> Script approved</span>
        {status === 'script_approved' && <button className="tp-ghost" onClick={() => generate(true)} disabled={working || !providerOk}><RefreshCw size={13} /> Redo</button>}
      </div>}
    </>}

    {error && <div className="tp-error">{error}</div>}
  </section>
}
