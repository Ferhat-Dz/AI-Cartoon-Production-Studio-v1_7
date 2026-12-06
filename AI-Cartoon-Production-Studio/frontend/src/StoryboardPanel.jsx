import React, { useEffect, useRef, useState } from 'react'
import { Images, CheckCircle2, AlertTriangle, Loader2, Sparkles, RefreshCw, ChevronDown, ChevronUp } from 'lucide-react'

const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const STATUSES = ['characters_approved', 'storyboard_generating', 'storyboard_blocked', 'storyboard_ready', 'storyboard_approved']
const BLOCKED_TEXT = {
  claude_api_missing: 'No Claude API key is configured.',
  claude_api_key_invalid: 'The Claude API key was rejected.',
  invalid_storyboard: 'Claude could not produce a valid storyboard.',
  output_truncated: 'Claude’s answer was cut off.',
  outline_missing: 'The approved scene outline is missing.',
  transcript_missing: 'The approved transcript is missing.',
  no_scenes: 'The approved outline has no scenes.',
  characters_missing: 'The approved cast is incomplete.',
  characters_not_approved: 'The cast must be approved and locked first.',
  provider_error: 'The Claude request failed.',
}
const BODY = ['#7FA8D8', '#E8735F', '#F2B84B', '#4B4E8C']
const TINT = { warm_soft: '#F3E1D0', cool_soft: '#DDE6F2', neutral_soft: '#F6EFE6' }
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`
const label = v => String(v || '').replace(/_/g, ' ')

// Pure-SVG thumbnail of a frame plan; mirrors the numbers in storyboard.json (nothing is re-computed here).
function FramePreview({ shot, format }) {
  const land = format === '16:9'
  const W = land ? 160 : 90, H = land ? 90 : 160
  const frame = shot.frame[format]
  const card = shot.shot_type === 'card_full'
  const ids = shot.characters.map(c => c.character_id)
  return <figure className="sb-frame">
    <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={`${format} composition of ${shot.shot_id}`}>
      <rect width={W} height={H} fill={card ? '#F6EFE6' : TINT[shot.lighting] || '#F6EFE6'} />
      {!land && <>
        <rect width={W} height={H * 0.10} fill="#2B243812" /><rect y={H * 0.80} width={W} height={H * 0.20} fill="#2B243812" />
        <line x1="0" x2={W} y1={H * 0.10} y2={H * 0.10} stroke="#2B243855" strokeDasharray="2 2" strokeWidth=".6" />
        <line x1="0" x2={W} y1={H * 0.80} y2={H * 0.80} stroke="#2B243855" strokeDasharray="2 2" strokeWidth=".6" />
      </>}
      {card && (shot.on_screen_text.length
        ? shot.on_screen_text.slice(0, 3).map((t, i) => <text key={i} x={W / 2} y={H * (0.42 + i * 0.12)} textAnchor="middle" fontSize={land ? 8 : 7} fill="#2B2438" fontWeight="700">{t.slice(0, 28)}</text>)
        : <text x={W / 2} y={H / 2} textAnchor="middle" fontSize="7" fill="#2B243888">card</text>)}
      {[...frame.characters].sort((a, b) => a.z - b.z).map(p => {
        const i = ids.indexOf(p.character_id), figH = p.scale * H, figW = 0.40 * figH, head = figH / 5.5, top = p.top * H
        return <g key={p.character_id}>
          <rect x={p.x * W - figW * 0.34} y={top + head * 0.95} width={figW * 0.68} height={figH - head * 0.95} rx={figW * 0.12} fill={BODY[i % BODY.length]} />
          <circle cx={p.x * W} cy={top + head / 2} r={head / 2} fill="#F0BE98" stroke="#2B243833" strokeWidth=".5" />
        </g>
      })}
    </svg>
    <figcaption>{format}</figcaption>
  </figure>
}

function ShotCard({ shot }) {
  const names = shot.characters.map(c => `${c.name} · ${c.expression}${c.role === 'speaking' ? ' (speaking)' : ''}`)
  return <article className="sb-shot">
    <div className="sb-shot-head">
      <b>{shot.shot_id}</b><span className="tp-time">{fmt(shot.start_seconds)}–{fmt(shot.end_seconds)}</span>
      <span className="sp-beat">{label(shot.shot_type)}</span>{shot.layout && <span className="sp-beat">{label(shot.layout)}</span>}
      <span className="sp-beat">{label(shot.purpose)}</span>
    </div>
    <p className="sb-narration">{shot.narration}</p>
    <div className="sb-previews"><FramePreview shot={shot} format="16:9" /><FramePreview shot={shot} format="9:16" /></div>
    <div className="sb-facts">
      {names.length > 0 && <p><b>Characters</b> {names.join(' → ')}</p>}
      <p><b>Action</b> {shot.action}</p>
      {shot.shot_type !== 'card_full' && <p><b>Background</b> {label(shot.background_id)}{shot.source_location ? ` (outline: ${shot.source_location})` : ''}</p>}
      <p><b>Camera</b> {label(shot.camera.angle)} · {label(shot.camera.movement)} · {label(shot.lighting)} · motion: {label(shot.environment_motion)}</p>
      {shot.props.length > 0 && <p><b>Props to generate</b> {shot.props.join(', ')}</p>}
      {shot.on_screen_text.length > 0 && <p><b>On-screen text</b> {shot.on_screen_text.join(' / ')}</p>}
      {shot.adaptation_note && <p className="sb-adapt"><b>Adapted</b> {shot.adaptation_note}</p>}
    </div>
  </article>
}

export default function StoryboardPanel({ project, onProject }) {
  const [provider, setProvider] = useState(null)
  const [data, setData] = useState(null)
  const [feedback, setFeedback] = useState('')
  const [open, setOpen] = useState({})
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const timer = useRef(null)
  const id = project.project_id
  const status = project.status
  const version = project.storyboard_version

  const refreshProject = async () => {
    const r = await fetch(`/api/projects/${id}`)
    if (r.ok) onProject(await r.json())
  }
  useEffect(() => { fetch('/api/script/status').then(r => r.json()).then(setProvider).catch(() => setProvider(null)) }, [])
  useEffect(() => {
    clearInterval(timer.current)
    if (status === 'storyboard_generating') timer.current = setInterval(() => refreshProject().catch(() => {}), 3000)
    return () => clearInterval(timer.current)
  }, [status, id])
  useEffect(() => {
    if (version) fetch(`/api/projects/${id}/storyboard`).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
    else setData(null)
  }, [id, status, version])

  if (!STATUSES.includes(status) && !version) return null

  async function generate() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/storyboard/generate`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ feedback: feedback.trim() || null }),
      })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Could not start the storyboard')
      setFeedback(''); await refreshProject()
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }
  async function approve() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/storyboard/approve`, { method: 'POST' })
      const body = await r.json()
      if (!r.ok) throw new Error(body.detail || 'Approval failed')
      onProject(body)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }

  const providerOk = provider?.ready
  const canGenerate = ['characters_approved', 'storyboard_blocked'].includes(status)
  const showBoard = data && status !== 'storyboard_generating'
  const locked = project.approvals?.storyboard === 'approved'
  const progress = project.storyboard_progress

  return <section className="panel transcript-panel">
    <div className="panel-head">
      <div><div className="section-kicker">STAGE 4 · STORYBOARD</div><h2>Shots &amp; compositions</h2></div>
      <Images size={18} />
    </div>

    {provider && !providerOk && <div className="tp-provider warn"><AlertTriangle size={13} /> Claude not ready — {provider.hint || provider.reason}</div>}
    {provider && providerOk && <div className="tp-provider ok"><CheckCircle2 size={13} /> claude · {provider.model} · front-view shots only</div>}

    {(canGenerate || status === 'storyboard_ready') && <>
      <textarea className="sb-feedback sp-feedback" rows={2} value={feedback} onChange={e => setFeedback(e.target.value)}
        placeholder={status === 'storyboard_ready' ? 'What should change? e.g. “More close-ups of Maya in chapter 2; fewer group shots.”' : 'Optional direction (pacing, emphasis, which moments deserve a close-up…)'} />
      <div className="tp-actions">
        {canGenerate && <button className="tp-primary" onClick={generate} disabled={working || !providerOk}><Sparkles size={14} /> Build storyboard</button>}
        {status === 'storyboard_ready' && <>
          <button className="tp-primary" onClick={approve} disabled={working}><CheckCircle2 size={14} /> Approve storyboard</button>
          <button className="tp-ghost" onClick={generate} disabled={working || !providerOk || !feedback.trim()}><RefreshCw size={13} /> Revise with notes</button>
        </>}
      </div>
    </>}

    {status === 'storyboard_generating' && <div className="tp-status"><Loader2 size={15} className="spin" />
      {progress ? `Storyboarding chapter ${Math.min(progress.done + 1, progress.total)} of ${progress.total}…` : 'Planning shots…'}</div>}
    {status === 'storyboard_blocked' && <div className="tp-blocked"><AlertTriangle size={14} />
      <div><b>{BLOCKED_TEXT[project.blocked_reason] || 'The storyboard is blocked.'}</b>{project.blocked_detail && <small>{project.blocked_detail}</small>}</div></div>}

    {showBoard && <>
      <div className="tp-meta">
        <span>{data.shots.length} shots</span><span>{data.chapters.length} chapters</span><span>v{data.version}</span>
        <span>front view only</span><span>{locked ? 'approved' : 'pending approval'}</span>
        <span>{plural(data.asset_requests.backgrounds.length, 'background')} · {plural(data.asset_requests.props.length, 'prop')} · {plural(data.asset_requests.cards.length, 'card')} to generate</span>
      </div>
      {data.warnings?.length > 0 && <div className="tp-blocked"><AlertTriangle size={14} /><div><b>Pacing notes</b><small>{data.warnings.join(' ')}</small></div></div>}
      {data.chapters.map((c, ci) => {
        const isOpen = open[c.chapter_id] ?? ci === 0
        return <div className="sb-chapter" key={c.chapter_id}>
          <button className="sp-chapter sb-chapter-btn" onClick={() => setOpen(o => ({ ...o, [c.chapter_id]: !isOpen }))}>
            <b>{c.chapter_id} · {c.title}</b><span>{c.shot_ids.length} shots · {fmt(c.start_seconds)}–{fmt(c.end_seconds)} {isOpen ? <ChevronUp size={13} /> : <ChevronDown size={13} />}</span>
          </button>
          {isOpen && <div className="sb-shots">{data.shots.filter(s => s.chapter_id === c.chapter_id).map(s => <ShotCard key={s.shot_id} shot={s} />)}</div>}
        </div>
      })}
      {locked && <div className="tp-actions"><span className="tp-approved"><CheckCircle2 size={14} /> Storyboard approved</span></div>}
    </>}
    {error && <div className="tp-error">{error}</div>}
  </section>
}
