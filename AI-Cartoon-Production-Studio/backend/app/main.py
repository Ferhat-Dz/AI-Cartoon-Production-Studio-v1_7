from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pathlib import Path
import mimetypes, shutil, uuid
from .config import PROJECTS_DIR, MAX_UPLOAD_MB, TRANSCRIPTION_LANGUAGE
from .models import ChatRequest, ChatResponse, ScriptRequest, TranscriptEditRequest
from .storage import create_project, list_projects, get_project, update_project, update_manifest
from .transcription import provider_status, run_transcription, find_audio
from .script_director import script_status, run_script_generation
from .transcript_editor import apply_edits, EditError
from .characters import run_character_generation, approve_characters, render_turnarounds, CharacterBlocked
from .storyboard import run_storyboard_generation, approve_storyboard
from .claude_agent import respond
from .skills_loader import list_skills, active_skill_names
from .config import SKILLS_DIR

app = FastAPI(title="AI Cartoon Production Studio API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

ALLOWED = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "ai-cartoon-production-studio"}

@app.get("/api/skills")
def skills(status: str | None = None):
    found = list_skills()
    return {
        "skills_dir": str(SKILLS_DIR),
        "skills_dir_exists": SKILLS_DIR.exists(),
        "count": len(found),
        "active_for_status": active_skill_names(status),
        "skills": [{"name": s["name"], "description": s["description"]} for s in found],
    }

@app.get("/api/projects")
def projects():
    return list_projects()

@app.get("/api/transcription/status")
def transcription_status():
    return provider_status()

TRANSCRIBE_STARTABLE = {"audio_uploaded", "transcription_blocked", "transcript_ready"}

@app.post("/api/projects/{project_id}/transcribe", status_code=202)
def transcribe(
    project_id: str,
    background: BackgroundTasks,
    language: str | None = Query(default=None, pattern=r"^(auto|[a-z]{2,3}(-[A-Za-z]{2,4})?)$"),
    force: bool = False,
):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    status = project["status"]
    if status == "transcribing":
        raise HTTPException(409, "Transcription is already running for this project")
    if status not in TRANSCRIBE_STARTABLE and not force:
        raise HTTPException(409, f"Cannot transcribe while status is '{status}'. Use force=true to redo it (this resets the transcript approval).")
    if find_audio(project_id) is None:
        raise HTTPException(400, "This project has no narration audio")
    chosen = language or TRANSCRIPTION_LANGUAGE
    chosen = None if chosen in ("", "auto") else chosen
    update_project(project_id, status="transcribing", blocked_reason=None, blocked_detail=None,
                   approvals={"transcript": "pending"})
    background.add_task(run_transcription, project_id, chosen)
    return {"project_id": project_id, "status": "transcribing", "language": chosen or "auto",
            "provider": provider_status()["provider"]}

@app.get("/api/projects/{project_id}/transcript")
def get_transcript(project_id: str):
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    path = PROJECTS_DIR / project_id / "transcript" / "transcript.json"
    if not path.exists():
        raise HTTPException(404, "Transcript is not available yet")
    import json
    return json.loads(path.read_text(encoding="utf-8"))

@app.patch("/api/projects/{project_id}/transcript")
def edit_transcript(project_id: str, payload: TranscriptEditRequest):
    try:
        project, transcript = apply_edits(project_id, payload.edits, payload.note)
    except EditError as exc:
        raise HTTPException(exc.code, exc.message)
    return {"project": project, "transcript": transcript}

@app.get("/api/projects/{project_id}/audio")
def get_audio(project_id: str):
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    path = find_audio(project_id)
    if path is None:
        raise HTTPException(404, "This project has no narration audio")
    return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "application/octet-stream")

@app.post("/api/projects/{project_id}/transcript/approve")
def approve_transcript(project_id: str):
    from datetime import datetime, timezone
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if project["status"] != "transcript_ready":
        raise HTTPException(409, f"Only a ready transcript can be approved (status is '{project['status']}')")
    now = datetime.now(timezone.utc).isoformat()
    updated = update_project(project_id, status="transcript_approved", approvals={"transcript": "approved"})
    def mutate(m):
        for asset in m.get("generated_assets", []):
            if asset.get("type") == "transcript" and asset.get("status") == "draft":
                asset["status"] = "approved"
        m.setdefault("approvals", []).append({"gate": "transcript", "chapter_id": None, "status": "approved",
                                              "by": "user", "at": now, "notes": ""})
        m.setdefault("events", []).append({"at": now, "event": "transcript_approved"})
    update_manifest(project_id, mutate)
    return updated

@app.get("/api/script/status")
def script_provider_status():
    return script_status()

SCRIPT_STARTABLE = {"transcript_approved", "script_blocked", "script_ready"}

@app.post("/api/projects/{project_id}/script/generate", status_code=202)
def generate_script(project_id: str, background: BackgroundTasks, payload: ScriptRequest | None = None, force: bool = False):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    status = project["status"]
    if status == "script_generating":
        raise HTTPException(409, "Script generation is already running for this project")
    if status not in SCRIPT_STARTABLE and not force:
        if status in ("audio_uploaded", "transcribing", "transcription_blocked", "transcript_ready"):
            raise HTTPException(409, "Approve the transcript before generating the script")
        raise HTTPException(409, f"Cannot generate the script while status is '{status}'. Use force=true to redo it (this resets the script approval).")
    if status in ("audio_uploaded", "transcribing", "transcription_blocked", "transcript_ready"):
        raise HTTPException(409, "Approve the transcript before generating the script")
    feedback = (payload.feedback.strip() if payload and payload.feedback else None) or None
    update_project(project_id, status="script_generating", blocked_reason=None, blocked_detail=None,
                   approvals={"script": "pending"})
    background.add_task(run_script_generation, project_id, feedback)
    return {"project_id": project_id, "status": "script_generating", "revision": bool(feedback)}

@app.get("/api/projects/{project_id}/script")
def get_script(project_id: str):
    import json
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    folder = PROJECTS_DIR / project_id / "script"
    outline, script = folder / "scene-outline.json", folder / "script.json"
    if not outline.exists() or not script.exists():
        raise HTTPException(404, "Script is not available yet")
    return {"outline": json.loads(outline.read_text(encoding="utf-8")),
            "script": json.loads(script.read_text(encoding="utf-8"))}

@app.post("/api/projects/{project_id}/script/approve")
def approve_script(project_id: str):
    from datetime import datetime, timezone
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if project["status"] != "script_ready":
        raise HTTPException(409, f"Only a ready script can be approved (status is '{project['status']}')")
    now = datetime.now(timezone.utc).isoformat()
    updated = update_project(project_id, status="script_approved", approvals={"script": "approved"})
    def mutate(m):
        for asset in m.get("generated_assets", []):
            if asset.get("type") in ("script", "scene_outline") and asset.get("status") == "draft":
                asset["status"] = "approved"
        m.setdefault("approvals", []).append({"gate": "script", "chapter_id": None, "status": "approved",
                                              "by": "user", "at": now, "notes": ""})
        m.setdefault("events", []).append({"at": now, "event": "script_approved"})
    update_manifest(project_id, mutate)
    return updated

CHAR_STARTABLE = {"script_approved", "characters_blocked", "characters_ready"}

@app.post("/api/projects/{project_id}/characters/generate", status_code=202)
def generate_characters(project_id: str, background: BackgroundTasks, payload: ScriptRequest | None = None, force: bool = False):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    status = project["status"]
    if status == "characters_generating":
        raise HTTPException(409, "Character design is already running for this project")
    if not (PROJECTS_DIR / project_id / "script" / "scene-outline.json").exists() or \
            project.get("approvals", {}).get("script") != "approved":
        raise HTTPException(409, "Approve the script before designing the characters")
    if status not in CHAR_STARTABLE and not force:
        raise HTTPException(409, f"Cannot design characters while status is '{status}'. Use force=true to redo it (this resets the character approval).")
    feedback = (payload.feedback.strip() if payload and payload.feedback else None) or None
    update_project(project_id, status="characters_generating", blocked_reason=None, blocked_detail=None,
                   approvals={"characters": "pending"})
    background.add_task(run_character_generation, project_id, feedback)
    return {"project_id": project_id, "status": "characters_generating", "revision": bool(feedback)}

@app.get("/api/projects/{project_id}/characters")
def get_characters(project_id: str):
    import json
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    folder = PROJECTS_DIR / project_id / "characters"
    bible = folder / "character-bible.json"
    if not bible.exists():
        raise HTTPException(404, "Characters are not available yet")
    data = json.loads(bible.read_text(encoding="utf-8"))
    records = [json.loads((folder / f"{c['character_id']}.json").read_text(encoding="utf-8")) for c in data["characters"]]
    return {"bible": data, "characters": records}

@app.get("/api/projects/{project_id}/characters/{character_id}/sheet.svg")
def get_character_sheet(project_id: str, character_id: str):
    import re
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    if not re.fullmatch(r"CHAR_\d{3,}", character_id):
        raise HTTPException(404, "Character not found")
    path = PROJECTS_DIR / project_id / "characters" / f"{character_id}.svg"
    if not path.exists():
        raise HTTPException(404, "Character sheet not found")
    return FileResponse(path, media_type="image/svg+xml")

@app.get("/api/projects/{project_id}/characters/{character_id}/turnaround.svg")
def get_character_turnaround(project_id: str, character_id: str):
    import re
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    if not re.fullmatch(r"CHAR_\d{3,}", character_id):
        raise HTTPException(404, "Character not found")
    path = PROJECTS_DIR / project_id / "characters" / f"{character_id}.turnaround.svg"
    if not path.exists():
        raise HTTPException(404, "Turnaround views have not been drawn for this character")
    return FileResponse(path, media_type="image/svg+xml")

@app.post("/api/projects/{project_id}/characters/turnaround")
def draw_turnarounds(project_id: str):
    """Draw (or redraw) the side / three-quarter / back views of an existing cast. Designs and approvals do not change."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if project["status"] in ("characters_generating", "storyboard_generating"):
        raise HTTPException(409, f"Wait for the running job to finish (status is '{project['status']}')")
    if not (PROJECTS_DIR / project_id / "characters" / "character-bible.json").exists():
        raise HTTPException(409, "Design the characters first")
    try:
        return render_turnarounds(project_id)
    except CharacterBlocked as exc:
        raise HTTPException(409, exc.detail or exc.reason)

@app.post("/api/projects/{project_id}/characters/approve")
def approve_cast(project_id: str):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if project["status"] != "characters_ready":
        raise HTTPException(409, f"Only a ready cast can be approved (status is '{project['status']}')")
    return approve_characters(project_id)

STORYBOARD_STARTABLE = {"characters_approved", "storyboard_blocked", "storyboard_ready"}

@app.post("/api/projects/{project_id}/storyboard/generate", status_code=202)
def generate_storyboard(project_id: str, background: BackgroundTasks, payload: ScriptRequest | None = None, force: bool = False):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    status = project["status"]
    if status == "storyboard_generating":
        raise HTTPException(409, "Storyboard building is already running for this project")
    if project.get("approvals", {}).get("characters") != "approved" or \
            not (PROJECTS_DIR / project_id / "characters" / "character-bible.json").exists():
        raise HTTPException(409, "Approve and lock the cast before building the storyboard")
    if status not in STORYBOARD_STARTABLE and not force:
        raise HTTPException(409, f"Cannot build the storyboard while status is '{status}'. Use force=true to redo it (this resets the storyboard approval).")
    feedback = (payload.feedback.strip() if payload and payload.feedback else None) or None
    update_project(project_id, status="storyboard_generating", blocked_reason=None, blocked_detail=None,
                   approvals={"storyboard": "pending"})
    background.add_task(run_storyboard_generation, project_id, feedback)
    return {"project_id": project_id, "status": "storyboard_generating", "revision": bool(feedback)}

@app.get("/api/projects/{project_id}/storyboard")
def get_storyboard(project_id: str):
    import json
    if not get_project(project_id):
        raise HTTPException(404, "Project not found")
    path = PROJECTS_DIR / project_id / "storyboard" / "storyboard.json"
    if not path.exists():
        raise HTTPException(404, "The storyboard is not available yet")
    return json.loads(path.read_text(encoding="utf-8"))

@app.post("/api/projects/{project_id}/storyboard/approve")
def approve_board(project_id: str):
    project = get_project(project_id)
    if not project:
        raise HTTPException(404, "Project not found")
    if project["status"] != "storyboard_ready":
        raise HTTPException(409, f"Only a ready storyboard can be approved (status is '{project['status']}')")
    return approve_storyboard(project_id)

@app.get("/api/projects/{project_id}")
def project_detail(project_id: str):
    data = get_project(project_id)
    if not data:
        raise HTTPException(404, "Project not found")
    return data

@app.post("/api/audio/upload")
async def upload_audio(file: UploadFile = File(...)):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(400, "Supported audio formats: MP3, WAV, M4A, OGG, FLAC")
    project = create_project(Path(file.filename).stem or "Untitled Episode", file.filename)
    folder = PROJECTS_DIR / project["project_id"] / "audio"
    safe_name = f"narration{suffix}"
    destination = folder / safe_name
    size = 0
    try:
        with destination.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD_MB * 1024 * 1024:
                    out.close()
                    destination.unlink(missing_ok=True)
                    shutil.rmtree(PROJECTS_DIR / project["project_id"], ignore_errors=True)
                    raise HTTPException(413, f"Audio exceeds {MAX_UPLOAD_MB} MB limit")
                out.write(chunk)
    finally:
        await file.close()
    project["audio_size_bytes"] = size
    import json
    (PROJECTS_DIR / project["project_id"] / "project.json").write_text(json.dumps(project, indent=2), encoding="utf-8")
    manifest_path = PROJECTS_DIR / project["project_id"] / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["source_assets"].append({
            "asset_id": "AUDIO_001", "type": "audio", "path": f"audio/{safe_name}",
            "original_filename": file.filename, "size_bytes": size,
            "added_at": project["created_at"],
        })
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except (OSError, ValueError, KeyError):
        pass  # manifest update must never block a successful upload
    return {"project": project, "message": "Audio uploaded. Start transcription with POST /api/projects/{project_id}/transcribe."}

@app.post("/api/chat", response_model=ChatResponse)
async def chat(payload: ChatRequest):
    context = ""
    status = None
    if payload.project_id:
        project = get_project(payload.project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        status = project["status"]
        context = f"Title: {project['title']}; status: {project['status']}; audio: {project.get('audio_filename')}"
    reply, provider, configured = await respond(payload.message, context, status)
    return ChatResponse(reply=reply, provider=provider, configured=configured)
