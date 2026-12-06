import React, { useEffect, useRef, useState } from 'react'
import TranscriptPanel from './TranscriptPanel.jsx'
import ScriptPanel from './ScriptPanel.jsx'
import CharactersPanel from './CharactersPanel.jsx'
import StoryboardPanel from './StoryboardPanel.jsx'
import {
  AudioLines, Bot, Clapperboard, Sun, Moon, UploadCloud, FileAudio,
  MessageCircle, Send, CheckCircle2, Circle, LockKeyhole, Film,
  Users, Images, WandSparkles, Settings2, FolderOpen, Sparkles,
  ChevronRight, Menu, X, Activity, Plus
} from 'lucide-react'

const stages = [
  ['Audio analysis','Transcription, speakers and timing',AudioLines],
  ['Script direction','Story structure and emotional beats',Bot],
  ['Character bible','Reusable characters and expressions',Users],
  ['Storyboard','Shot-by-shot scene planning',Images],
  ['Image generation','Scene artwork and visual consistency',WandSparkles],
  ['Animation','Character motion, camera and lip-sync',Film],
  ['Final edit','Sound design and dual-format export',Clapperboard],
]
const initialMessages = [
  {role:'assistant', text:'Welcome to your production studio. Upload narration to create an episode. I can help plan each stage, but production steps will only be marked complete after their integrations run successfully.'}
]

const PROGRESS = { transcript_approved: 1, script_generating: 1, script_blocked: 1, script_ready: 1, script_approved: 2, characters_generating: 2, characters_blocked: 2, characters_ready: 2, characters_approved: 3, storyboard_generating: 3, storyboard_blocked: 3, storyboard_ready: 3, storyboard_approved: 4 }
const doneCount = s => PROGRESS[s] ?? 0
const stage1Label = s => s==='transcript_approved'||doneCount(s)>=1 ? 'Transcript approved' : s==='transcript_ready' ? 'Transcript awaiting review' : s==='transcribing' ? 'Transcribing…' : s==='transcription_blocked' ? 'Blocked — see Transcript panel' : 'Audio received'
const stage2Label = s => ({ transcript_approved: 'Ready to generate', script_generating: 'Planning scenes…', script_ready: 'Script awaiting review', script_blocked: 'Blocked — see Script panel', script_approved: 'Script approved' })[s] || null
const stage3Label = s => ({ script_approved: 'Ready to design', characters_generating: 'Designing…', characters_ready: 'Cast awaiting review', characters_blocked: 'Blocked — see Cast panel', characters_approved: 'Cast approved' })[s] || null
const stage4Label = s => ({ characters_approved: 'Ready to storyboard', storyboard_generating: 'Planning shots…', storyboard_ready: 'Storyboard awaiting review', storyboard_blocked: 'Blocked — see Storyboard panel', storyboard_approved: 'Storyboard approved' })[s] || null
const stageLabel = (i, s) => i===0 ? stage1Label(s) : i===1 ? (doneCount(s)>=2 ? 'Script approved' : stage2Label(s)) : i===2 ? (doneCount(s)>=3 && s.startsWith('storyboard') ? 'Cast approved' : stage3Label(s)) : i===3 ? stage4Label(s) : null

export default function App(){
  const [theme,setTheme] = useState('dark')
  const [project,setProject] = useState(null)
  const [projects,setProjects] = useState([])
  const [busy,setBusy] = useState(false)
  const [messages,setMessages] = useState(initialMessages)
  const [input,setInput] = useState('')
  const [apiStatus,setApiStatus] = useState('checking')
  const [mobileNav,setMobileNav] = useState(false)
  const fileRef = useRef(null)
  const chatEnd = useRef(null)

  useEffect(()=>{ document.documentElement.dataset.theme=theme },[theme])
  useEffect(()=>{
    fetch('/api/health').then(r=>r.ok?setApiStatus('online'):setApiStatus('offline')).catch(()=>setApiStatus('offline'))
    loadProjects()
  },[])
  useEffect(()=>{chatEnd.current?.scrollIntoView({behavior:'smooth'})},[messages])

  async function loadProjects(){
    try { const r=await fetch('/api/projects'); if(r.ok) setProjects(await r.json()) } catch {}
  }
  async function upload(file){
    if(!file) return
    setBusy(true)
    const fd=new FormData(); fd.append('file',file)
    try{
      const r=await fetch('/api/audio/upload',{method:'POST',body:fd})
      const data=await r.json()
      if(!r.ok) throw new Error(data.detail||'Upload failed')
      setProject(data.project); await loadProjects()
      setMessages(m=>[...m,{role:'assistant',text:`Audio uploaded successfully for “${data.project.title}”. The project workspace is ready. You can start transcription in the Transcript panel below.`}])
    }catch(e){setMessages(m=>[...m,{role:'assistant',text:`Upload error: ${e.message}`}])}
    finally{setBusy(false); if(fileRef.current)fileRef.current.value=''}
  }
  async function send(){
    const value=input.trim(); if(!value||busy)return
    setMessages(m=>[...m,{role:'user',text:value}]); setInput(''); setBusy(true)
    try{
      const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:value,project_id:project?.project_id||null})})
      const data=await r.json()
      if(!r.ok) throw new Error(data.detail||'Assistant request failed')
      setMessages(m=>[...m,{role:'assistant',text:data.reply,provider:data.provider}])
    }catch(e){setMessages(m=>[...m,{role:'assistant',text:`Connection error: ${e.message}. Check that the local backend is running.`}])}
    finally{setBusy(false)}
  }
  const currentTitle=project?.title||'Your next episode'
  return <div className="app-shell">
    <aside className={`sidebar ${mobileNav?'open':''}`}>
      <div className="brand"><div className="brand-icon"><Clapperboard size={21}/></div><div><b>Cartoon Studio</b><small>AI production workspace</small></div><button className="icon-btn mobile-close" onClick={()=>setMobileNav(false)}><X/></button></div>
      <button className="new-project" onClick={()=>{setProject(null);setMessages(initialMessages);setMobileNav(false)}}><Plus size={17}/> New episode</button>
      <div className="nav-label">WORKSPACE</div>
      <div className="nav-item active"><Activity size={17}/> Production overview</div>
      <div className="nav-item"><Users size={17}/> Character library <span className="nav-count">0</span></div>
      <div className="nav-item"><FolderOpen size={17}/> Projects</div>
      <div className="nav-label recent-label">RECENT PROJECTS</div>
      {projects.slice(0,5).map(p=><button className="project-link" key={p.project_id} onClick={()=>setProject(p)}><FileAudio size={15}/><span>{p.title}</span></button>)}
      <div className="sidebar-bottom"><div className="connection"><span className={`dot ${apiStatus==='online'?'green':''}`}></span> Backend {apiStatus}</div><div className="user-chip"><div className="avatar">AI</div><div><b>Studio workspace</b><small>Local environment</small></div><Settings2 size={17}/></div></div>
    </aside>
    {mobileNav&&<div className="scrim" onClick={()=>setMobileNav(false)}/>}
    <main className="main-area">
      <header className="topbar"><div className="top-left"><button className="icon-btn menu-btn" onClick={()=>setMobileNav(true)}><Menu/></button><span className="crumb">Workspace</span><ChevronRight size={15}/><b>Production overview</b></div><div className="top-actions"><span className="local-pill"><span className="dot green"></span> Local workspace</span><button className="icon-btn theme-btn" title="Toggle theme" onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</button></div></header>
      <div className="content">
        <section className="welcome-row"><div><div className="eyebrow"><Sparkles size={14}/> YOUR CREATIVE WORKSPACE</div><h1>Make stories <span>come alive.</span></h1><p>Turn narration into expressive 2.5D animated stories, one approved scene at a time.</p></div><div className="format-tags"><span>16:9 YouTube</span><span>9:16 Shorts</span></div></section>
        <section className="upload-card">
          <div className="upload-copy"><div className="section-kicker">START A PRODUCTION</div><h2>{project?'Episode workspace':'Begin with your audio'}</h2><p>{project?`Current project: ${currentTitle}`:'Upload narration and let your AI director plan the episode.'}</p><div className="audio-types"><span>MP3</span><span>WAV</span><span>M4A</span><span>OGG</span></div></div>
          <input ref={fileRef} type="file" accept=".mp3,.wav,.m4a,.ogg,.flac,audio/*" hidden onChange={e=>upload(e.target.files?.[0])}/>
          <button className="upload-button" onClick={()=>fileRef.current?.click()} disabled={busy}><UploadCloud size={20}/><b>{busy?'Working…':'Choose audio file'}</b><small>Up to 500 MB</small></button>
        </section>
        {project&&<TranscriptPanel project={project} onProject={p=>{setProject(p);loadProjects()}}/>}
        {project&&<ScriptPanel project={project} onProject={p=>{setProject(p);loadProjects()}}/>}
        {project&&<CharactersPanel project={project} onProject={p=>{setProject(p);loadProjects()}}/>}
        {project&&<StoryboardPanel project={project} onProject={p=>{setProject(p);loadProjects()}}/>}
        <div className="section-heading"><div><div className="section-kicker">PRODUCTION PIPELINE</div><h2>From voice to animation</h2></div><span className="stage-count">{project?doneCount(project.status):0} / 7 stages complete</span></div>
        <section className="pipeline-grid">{stages.map(([name,desc,Icon],i)=><article className={`stage-card ${project&&stageLabel(i,project.status)?'ready':''}`} key={name}><div className="stage-top"><div className="stage-icon"><Icon size={19}/></div><span className="stage-number">0{i+1}</span></div><h3>{name}</h3><p>{desc}</p><div className="stage-footer">{project&&stageLabel(i,project.status)?<><CheckCircle2 size={14}/> {stageLabel(i,project.status)}</>:<><LockKeyhole size={13}/> Awaiting previous stage</>}</div></article>)}</section>
        <div className="lower-grid">
          <section className="panel"><div className="panel-head"><div><div className="section-kicker">PROJECT SETTINGS</div><h2>Production profile</h2></div><Settings2 size={18}/></div><div className="setting-row"><div className="setting-icon"><Images size={18}/></div><div><b>Visual direction</b><small>Flat vector 2.5D cartoon</small></div><span className="setting-value">2.5D</span></div><div className="setting-row"><div className="setting-icon"><Users size={18}/></div><div><b>Workflow</b><small>Human approval at key stages</small></div><span className="setting-value">Hybrid</span></div><div className="setting-row"><div className="setting-icon"><Film size={18}/></div><div><b>Delivery formats</b><small>Landscape + portrait</small></div><span className="setting-value">Both</span></div></section>
          <section className="panel assistant-panel"><div className="panel-head"><div><div className="section-kicker">YOUR AI DIRECTOR</div><h2><span className="online-pulse"></span> Studio assistant</h2></div><span className="claude-label">CLAUDE READY*</span></div><div className="chat-messages">{messages.map((m,i)=><div className={`message ${m.role}`} key={i}><div className="message-avatar">{m.role==='assistant'?<Bot size={16}/>:<span>You</span>}</div><div className="message-body"><div className="message-role">{m.role==='assistant'?'AI Director':'You'}</div><p>{m.text}</p></div></div>)}{busy&&<div className="typing"><span></span><span></span><span></span> Thinking…</div>}<div ref={chatEnd}/></div><div className="chat-input"><input value={input} onChange={e=>setInput(e.target.value)} onKeyDown={e=>e.key==='Enter'&&!e.shiftKey&&(e.preventDefault(),send())} placeholder="Ask your AI director…" /><button onClick={send} disabled={!input.trim()||busy}><Send size={17}/></button></div><small className="chat-note">*Live Claude responses require an API key in the backend environment.</small></section>
        </div>
        <footer>AI CARTOON PRODUCTION STUDIO <span>•</span> FOUNDATION V1.6 <span>•</span> LOCAL-FIRST</footer>
      </div>
    </main>
  </div>
}
