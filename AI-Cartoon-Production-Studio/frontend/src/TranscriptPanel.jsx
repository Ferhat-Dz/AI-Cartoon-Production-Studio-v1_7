import React, { useEffect, useRef, useState } from 'react'
import { AudioLines, CheckCircle2, AlertTriangle, Loader2, Play, Pause, Pencil, RefreshCw, Save, Undo2, Check } from 'lucide-react'

const fmt = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`
const norm = w => w.toLowerCase().replace(/[^\p{L}\p{N}']/gu, '')
const BLOCKED_TEXT = {
  transcription_provider_missing: 'No transcription provider is available.',
  audio_unreadable: 'The audio file could not be read.',
  audio_missing: 'The narration file is missing.',
  audio_too_large_for_provider: 'The audio is too large for this provider.',
  dependency_missing: 'A required Python package is missing.',
  provider_error: 'The transcription provider returned an error.',
  invalid_transcript: 'The transcript did not pass validation.',
}

export default function TranscriptPanel({ project, onProject }) {
  const [provider, setProvider] = useState(null)
  const [language, setLanguage] = useState('en')
  const [transcript, setTranscript] = useState(null)
  const [drafts, setDrafts] = useState({})        // { SEG_001: { text, confirmed } } — unsaved
  const [editingId, setEditingId] = useState(null)
  const [editText, setEditText] = useState('')
  const [onlyReview, setOnlyReview] = useState(false)
  const [playingId, setPlayingId] = useState(null)
  const [error, setError] = useState('')
  const [working, setWorking] = useState(false)
  const timer = useRef(null)
  const audioRef = useRef(null)
  const stopAt = useRef(0)
  const id = project.project_id
  const status = project.status
  const editable = ['transcript_ready', 'transcript_approved'].includes(status)

  const refreshProject = async () => {
    const r = await fetch(`/api/projects/${id}`)
    if (r.ok) onProject(await r.json())
  }

  useEffect(() => {
    fetch('/api/transcription/status').then(r => r.json()).then(setProvider).catch(() => setProvider(null))
  }, [])

  useEffect(() => {
    clearInterval(timer.current)
    if (status === 'transcribing') timer.current = setInterval(() => refreshProject().catch(() => {}), 3000)
    return () => clearInterval(timer.current)
  }, [status, id])

  useEffect(() => { setTranscript(null); setDrafts({}); setEditingId(null); setPlayingId(null) }, [id])

  useEffect(() => {
    setDrafts({}); setEditingId(null)  // a new version or status invalidates unsaved drafts
    if (status === 'transcript_ready' || status === 'transcript_approved' || project.transcript_version) {
      fetch(`/api/projects/${id}/transcript`).then(r => (r.ok ? r.json() : null)).then(setTranscript).catch(() => {})
    }
  }, [id, status, project.transcript_version])

  async function start(force = false) {
    const edited = (transcript?.edit_log?.length || 0) > 0 || Object.keys(drafts).length > 0
    if (force && edited && !window.confirm('Re-running replaces the transcript, including your corrections (previous versions stay saved). Continue?')) return
    setError(''); setWorking(true)
    try {
      const q = new URLSearchParams({ language }); if (force) q.set('force', 'true')
      const r = await fetch(`/api/projects/${id}/transcribe?${q}`, { method: 'POST' })
      const data = await r.json()
      if (!r.ok) throw new Error(data.detail || 'Could not start transcription')
      await refreshProject()
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }
  async function approve() {
    setError(''); setWorking(true)
    try {
      const r = await fetch(`/api/projects/${id}/transcript/approve`, { method: 'POST' })
      const data = await r.json()
      if (!r.ok) throw new Error(data.detail || 'Approval failed')
      onProject(data)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }
  async function saveEdits() {
    setError(''); setWorking(true)
    try {
      const edits = Object.entries(drafts).map(([segId, d]) => ({ id: segId, text: d.text }))
      const r = await fetch(`/api/projects/${id}/transcript`, {
        method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ edits }),
      })
      const data = await r.json()
      if (!r.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not save the corrections')
      setDrafts({}); setEditingId(null); setTranscript(data.transcript); onProject(data.project)
    } catch (e) { setError(e.message) } finally { setWorking(false) }
  }

  function playSegment(seg) {
    const a = audioRef.current
    if (!a) return
    if (playingId === seg.id) { a.pause(); setPlayingId(null); return }
    a.currentTime = Math.max(0, seg.start - 0.15)
    stopAt.current = seg.end + 0.1
    a.play().then(() => setPlayingId(seg.id)).catch(() => setError('The audio could not be played in this browser.'))
  }
  function onTime() {
    const a = audioRef.current
    if (a && playingId && a.currentTime >= stopAt.current) { a.pause(); setPlayingId(null) }
  }

  function beginEdit(seg) { setEditingId(seg.id); setEditText(drafts[seg.id]?.text ?? seg.text) }
  function finishEdit(seg) {
    const text = editText.replace(/\s+/g, ' ').trim()
    if (text) setDrafts(d => {
      if (text === seg.text && !(seg.id in d)) return { ...d, [seg.id]: { text, confirmed: true } }
      if (text === seg.text && d[seg.id]?.confirmed) return d
      return { ...d, [seg.id]: { text, confirmed: text === seg.text } }
    })
    setEditingId(null)
  }
  function confirmSeg(seg) { setDrafts(d => ({ ...d, [seg.id]: { text: seg.text, confirmed: true } })) }
  function undoDraft(segId) { setDrafts(d => { const n = { ...d }; delete n[segId]; return n }) }

  const canStart = ['audio_uploaded', 'transcription_blocked'].includes(status)
  const providerOk = provider?.ready
  const uncertain = new Set(transcript?.uncertain_segments || [])
  const draftCount = Object.keys(drafts).length
  const pendingReview = [...uncertain].filter(sid => !drafts[sid]).length
  const segments = transcript?.segments || []
  const visible = onlyReview ? segments.filter(s => uncertain.has(s.id) || drafts[s.id]) : segments

  const renderText = (seg) => {
    const draft = drafts[seg.id]
    if (draft && draft.text !== seg.text) return draft.text
    const weak = new Set((seg.uncertain_words || []).map(norm).filter(Boolean))
    if (!weak.size || draft) return seg.text
    return seg.text.split(/(\s+)/).map((tok, i) => (weak.has(norm(tok)) ? <mark key={i}>{tok}</mark> : tok))
  }

  return <section className="panel transcript-panel">
    <div className="panel-head">
      <div><div className="section-kicker">STAGE 1 · AUDIO ANALYSIS</div><h2>Transcript</h2></div>
      <AudioLines size={18} />
    </div>

    {provider && <div className={`tp-provider ${providerOk ? 'ok' : 'warn'}`}>
      {providerOk ? <CheckCircle2 size={13} /> : <AlertTriangle size={13} />}
      {providerOk ? `${provider.provider} · ${provider.model}` : `${provider.provider} not ready — ${provider.hint || provider.reason}`}
    </div>}

    {canStart && <div className="tp-actions">
      <select value={language} onChange={e => setLanguage(e.target.value)} aria-label="Narration language">
        <option value="en">English</option><option value="auto">Auto-detect</option>
      </select>
      <button className="tp-primary" onClick={() => start()} disabled={working || !providerOk}><Play size={14} /> Start transcription</button>
    </div>}

    {status === 'transcribing' && <div className="tp-status"><Loader2 size={15} className="spin" /> Transcribing… long narration can take several minutes.</div>}

    {status === 'transcription_blocked' && <div className="tp-blocked">
      <AlertTriangle size={14} /> <div><b>{BLOCKED_TEXT[project.blocked_reason] || 'Transcription is blocked.'}</b>
        {project.blocked_detail && <small>{project.blocked_detail}</small>}</div>
    </div>}

    {transcript && !['transcribing', 'transcription_blocked'].includes(status) && <>
      <audio ref={audioRef} src={`/api/projects/${id}/audio`} preload="metadata" onTimeUpdate={onTime} onPause={() => setPlayingId(null)} onEnded={() => setPlayingId(null)} />
      <div className="tp-meta">
        <span>{transcript.language}</span>
        <span>{transcript.duration_seconds ? fmt(transcript.duration_seconds) : '—'}</span>
        <span>{segments.length} segments</span>
        <span>{transcript.timing_precision}-level timing</span>
        <span>v{project.transcript_version || 1}</span>
        {pendingReview > 0 && <span className="tp-flag">{pendingReview} to review</span>}
      </div>
      {transcript.review_required && status === 'transcript_ready' && <div className="tp-blocked">
        <AlertTriangle size={14} /> <div><b>Review recommended before approval</b><small>{transcript.review_reasons.join(' ')} Listen with ▶, then edit or confirm each flagged segment.</small></div>
      </div>}
      {(uncertain.size > 0 || draftCount > 0) && <label className="tp-toggle"><input type="checkbox" checked={onlyReview} onChange={e => setOnlyReview(e.target.checked)} /> Show only segments needing review</label>}

      <div className="tp-list tp-edit-list">
        {visible.map(s => {
          const draft = drafts[s.id]
          const low = uncertain.has(s.id) && !draft
          return <div key={s.id} className={`tp-seg ${low ? 'low' : ''} ${draft ? 'drafted' : ''}`}>
            <button className={`tp-icon ${playingId === s.id ? 'on' : ''}`} onClick={() => playSegment(s)} aria-label={playingId === s.id ? 'Pause segment' : 'Play segment'}>
              {playingId === s.id ? <Pause size={12} /> : <Play size={12} />}
            </button>
            <span className="tp-time">{fmt(s.start)}</span>
            {editingId === s.id
              ? <div className="tp-editor">
                  <textarea autoFocus rows={2} value={editText} onChange={e => setEditText(e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); finishEdit(s) } if (e.key === 'Escape') setEditingId(null) }} />
                  <div className="tp-editor-actions">
                    <button className="tp-primary sm" onClick={() => finishEdit(s)}><Check size={12} /> Done</button>
                    <button className="tp-ghost sm" onClick={() => setEditingId(null)}>Cancel</button>
                  </div>
                </div>
              : <span className="tp-text">{renderText(s)}
                  {s.edited && !draft && <em className="tp-tag">edited</em>}
                  {s.reviewed && !s.edited && !draft && <em className="tp-tag ok">reviewed</em>}
                  {draft && <em className="tp-tag draft">{draft.text !== s.text ? 'unsaved edit' : 'confirmed'}</em>}
                </span>}
            {editingId !== s.id && <span className="tp-seg-actions">
              {low && editable && <em className="tp-low">low confidence</em>}
              {low && editable && <button className="tp-icon" title="Mark as correct" onClick={() => confirmSeg(s)}><Check size={12} /></button>}
              {editable && <button className="tp-icon" title="Edit text" onClick={() => beginEdit(s)}><Pencil size={12} /></button>}
              {draft && <button className="tp-icon" title="Undo" onClick={() => undoDraft(s.id)}><Undo2 size={12} /></button>}
            </span>}
          </div>
        })}
        {visible.length === 0 && <small className="tp-more">Nothing left to review.</small>}
      </div>

      {draftCount > 0 && <div className="tp-savebar">
        <span>{draftCount} unsaved {draftCount === 1 ? 'change' : 'changes'}{status === 'transcript_approved' ? ' · saving requires approving again' : ''}</span>
        <div>
          <button className="tp-ghost sm" onClick={() => { setDrafts({}); setEditingId(null) }} disabled={working}>Discard</button>
          <button className="tp-primary sm" onClick={saveEdits} disabled={working}><Save size={12} /> Save changes</button>
        </div>
      </div>}

      <div className="tp-actions">
        {status === 'transcript_ready' && <button className="tp-primary" onClick={approve} disabled={working || draftCount > 0} title={draftCount > 0 ? 'Save your changes first' : ''}><CheckCircle2 size={14} /> Approve transcript</button>}
        {project.approvals?.transcript === 'approved' && <span className="tp-approved"><CheckCircle2 size={14} /> Transcript approved</span>}
        {['transcript_ready', 'transcript_approved'].includes(status) && <button className="tp-ghost" onClick={() => start(true)} disabled={working || !providerOk}><RefreshCw size={13} /> Re-run</button>}
      </div>
    </>}

    {error && <div className="tp-error">{error}</div>}
  </section>
}
