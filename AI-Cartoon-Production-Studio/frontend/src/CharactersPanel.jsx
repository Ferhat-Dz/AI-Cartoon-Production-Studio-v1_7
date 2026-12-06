import React, { useEffect, useRef, useState } from 'react'
import { Users, CheckCircle2, AlertTriangle, Loader2, Sparkles, RefreshCw, ChevronDown, ChevronUp } from 'lucide-react'

const STATUSES = ['script_approved', 'characters_generating', 'characters_blocked', 'characters_ready', 'characters_approved']
const BLOCKED_TEXT = {
  claude_api_missing: 'No Claude API key is configured.',
  claude_api_key_invalid: 'The Claude API key was rejected.',
  invalid_designs: 'Claude could not produce a valid cast.',
  render_failed: 'A model sheet could not be rendered.',
  output_truncated: 'Claude’s answer was cut off.',
  script_missing: 'The approved script is missing.',
  no_characters: 'The approved script defines no characters.',
  style_tokens_incomplete: 'The style tokens are incomplete.',
  provider_error: 'The Claude request failed.',
}

export default function CharactersPanel({ project, onProject }) {
  const [provider, setProvider] = useState(null)
  const [data, setData] = useState(null)
  const [feedback, setFeedback] = useState('')
  const [open, setOpen] = useState({})
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const [turnKey, setTurnKey] = useState(0)
  const timer = useRef(null)
  const id = project.project_id
  const status = project.status
  const version = project.characters_version

  const refreshProject = async () => {
    const r = await fetch(`/api/projects/${id}`)
    if (r.ok) onProject(await r.json())
  }
  useEffect(() => { fetch('/api/script/status').then(r => r.json()).then(setProvider).catch(() => setProvider(null)) }, [])
  useEffect(() => {
    clearInterval(timer.current)
    if (status === 'characters_generating') timer.current = setInterval(() => refreshProject().catch(() => {}), 3000)
    return () => clearInterval(timer.current)
  }, [status, id])
  useEffect(() => {
    if (version) fetch(`/api/projects/${id}/characters`).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
    else setData(null)
  }, [id, status, version])

  if (!STATUSES.includes(status) && !version) return null

  async function generate(force = false) {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/characters/generate${force ? '?force=true' : ''}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ feedback: feedback.trim() || null }),
      })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Could not start character design')
      setFeedback(''); await refreshProject()
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }
  async function approve() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/characters/approve`, { method: 'POST' })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Approval failed')
      onProject(body)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }

  async function drawTurnarounds() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/characters/turnaround`, { method: 'POST' })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Could not draw the turnaround views')
      setTurnKey(k => k + 1)
      const d = await fetch(`/api/projects/${id}/characters`).then(x => (x.ok ? x.json() : null))
      if (d) setData(d)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }

  const providerOk = provider?.ready
  const canGenerate = ['script_approved', 'characters_blocked'].includes(status)
  const showCast = data && status !== 'characters_generating'
  const locked = project.approvals?.characters === 'approved'

  return <section className="panel transcript-panel">
    <div className="panel-head">
      <div><div className="section-kicker">STAGE 3 · CHARACTER BIBLE</div><h2>Cast, model sheets &amp; turnaround</h2></div>
      <Users size={18} />
    </div>

    {provider && !providerOk && <div className="tp-provider warn"><AlertTriangle size={13} /> Claude not ready — {provider.hint || provider.reason}</div>}
    {provider && providerOk && <div className="tp-provider ok"><CheckCircle2 size={13} /> claude · {provider.model} · flat-vector sheet renderer</div>}

    {(canGenerate || status === 'characters_ready') && <>
      <textarea className="sp-feedback" rows={2} value={feedback} onChange={e => setFeedback(e.target.value)}
        placeholder={status === 'characters_ready' ? 'What should change? e.g. “Give Leo a gold hoodie and make Sam look younger.”' : 'Optional direction for the designer (looks, age feel, outfits…)'} />
      <div className="tp-actions">
        {canGenerate && <button className="tp-primary" onClick={() => generate()} disabled={working || !providerOk}><Sparkles size={14} /> Design characters</button>}
        {status === 'characters_ready' && <>
          <button className="tp-primary" onClick={approve} disabled={working}><CheckCircle2 size={14} /> Approve &amp; lock cast</button>
          <button className="tp-ghost" onClick={() => generate()} disabled={working || !providerOk || !feedback.trim()}><RefreshCw size={13} /> Revise with notes</button>
        </>}
      </div>
    </>}

    {status === 'characters_generating' && <div className="tp-status"><Loader2 size={15} className="spin" /> Designing the cast and drawing model sheets…</div>}
    {status === 'characters_blocked' && <div className="tp-blocked"><AlertTriangle size={14} />
      <div><b>{BLOCKED_TEXT[project.blocked_reason] || 'Character design is blocked.'}</b>{project.blocked_detail && <small>{project.blocked_detail}</small>}</div></div>}

    {showCast && <>
      <div className="tp-meta">
        <span>{data.characters.length} characters</span><span>v{data.bible.version}</span><span>style v{data.bible.style_version}</span>
        <span>{locked ? 'identity locked' : 'pending approval'}</span>
      </div>
      {data.bible.warnings?.length > 0 && <div className="tp-blocked"><AlertTriangle size={14} /><div><b>Design notes</b><small>{data.bible.warnings.join(' ')}</small></div></div>}
      <div className="cp-list">
        {data.characters.map(c => <article className="cp-card" key={c.character_id}>
          <div className="cp-head">
            <div><b>{c.name}</b><span>{c.role} · {c.age_group}</span></div>
            <button className="tp-icon" aria-label="Toggle details" onClick={() => setOpen(o => ({ ...o, [c.character_id]: !o[c.character_id] }))}>
              {open[c.character_id] ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
            </button>
          </div>
          <img className="cp-sheet" alt={`${c.name} model sheet`} src={`/api/projects/${id}/characters/${c.character_id}/sheet.svg?v=${data.bible.version}`} />
          {c.references?.side
            ? <img className="cp-sheet" alt={`${c.name} turnaround: front, three-quarter, side, back`} src={`/api/projects/${id}/characters/${c.character_id}/turnaround.svg?v=${data.bible.version}-${turnKey}`} />
            : <div className="tp-provider warn"><AlertTriangle size={13} /> No side / three-quarter / back views yet for this cast.</div>}
          <div className="tp-meta">{c.personality_traits.map(t => <span key={t}>{t}</span>)}</div>
          {open[c.character_id] && <div className="cp-detail">
            <p><b>Silhouette</b> {c.design.silhouette}</p>
            <p><b>Face lock</b> {c.design.face_lock.eye_shape} eyes, {c.design.face_lock.eye_spacing}; {c.design.face_lock.brow_thickness} brows; nose {c.design.face_lock.nose_mark}</p>
            <p><b>Outfit</b> {c.design.outfit}</p>
            <p><b>Posture</b> {c.posture_and_gestures}</p>
            <p><b>Signature poses</b> {c.signature_poses.join(' · ')}</p>
            <p><b>Never drift</b> {c.negative_constraints.join(' · ')}</p>
            <p><b>Views</b> front · three-quarter · side · back (procedural reference views, same locked design)</p>
            <p><b>Still needed</b> {c.asset_checklist.filter(a => a.status === 'required').map(a => a.asset).join(' · ')}</p>
          </div>}
        </article>)}
      </div>
      {locked && <div className="tp-actions">
        <span className="tp-approved"><CheckCircle2 size={14} /> Cast approved &amp; locked</span>
      </div>}
      {!['characters_generating'].includes(status) && data.characters.some(c => !c.references?.side) &&
        <div className="tp-actions"><button className="tp-ghost" onClick={drawTurnarounds} disabled={working}><RefreshCw size={13} /> Draw side / three-quarter / back views</button></div>}
    </>}
    {error && <div className="tp-error">{error}</div>}
  </section>
}
