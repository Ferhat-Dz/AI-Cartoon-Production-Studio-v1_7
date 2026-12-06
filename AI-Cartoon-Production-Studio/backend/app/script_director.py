"""script-director stage: approved transcript -> scene-outline.json + script.json.

Design rules (from skills/script-director/SKILL.md and CLAUDE.md):
- The approved transcript is immutable. Claude only decides WHERE scenes start and end (segment IDs)
  and what they look like. Timing and narration text are copied from the transcript by this code,
  so they can never be invented or reworded.
- Every transcript segment belongs to exactly one scene, in order.
- Output is submitted for human approval before any storyboard work starts.
- If Claude cannot be called, the stage is `script_blocked` and a provider-neutral handoff is written.
"""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import config
from .skills_loader import build_system_prompt
from .storage import get_project, update_manifest, update_project

BEAT_TYPES = ["character", "closeup", "infographic", "title_card", "takeaway_card"]
NON_CHARACTER_BEATS = {"infographic", "title_card", "takeaway_card"}
MAX_ATTEMPTS = 2

DIRECTOR_PROMPT = """You are the script director for an educational cartoon channel about social relationships.
The narration is already recorded and its timing is authoritative. You never rewrite the narration;
you decide how it is split into scenes and what the viewer sees. Follow the loaded style guide and skill."""

OUTLINE_TOOL = {
    "name": "submit_scene_outline",
    "description": "Submit the scene outline for the episode. Scenes must cover every transcript segment exactly once, in order.",
    "input_schema": {
        "type": "object",
        "required": ["episode", "characters", "chapters", "scenes"],
        "properties": {
            "episode": {
                "type": "object",
                "required": ["title", "central_idea", "audience", "tone"],
                "properties": {
                    "title": {"type": "string"},
                    "central_idea": {"type": "string"},
                    "audience": {"type": "string"},
                    "tone": {"type": "string"},
                },
            },
            "characters": {
                "type": "array",
                "description": "Small reusable cast (usually 2-4).",
                "items": {
                    "type": "object",
                    "required": ["name", "role", "age_group"],
                    "properties": {
                        "name": {"type": "string"},
                        "role": {"type": "string"},
                        "age_group": {"type": "string"},
                        "personality": {"type": "string"},
                        "visual_notes": {"type": "string"},
                    },
                },
            },
            "chapters": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["chapter_id", "title", "purpose"],
                    "properties": {
                        "chapter_id": {"type": "string", "description": "CH_01, CH_02, ..."},
                        "title": {"type": "string"},
                        "purpose": {"type": "string"},
                    },
                },
            },
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["chapter_id", "first_segment", "last_segment", "beat_type", "purpose",
                                 "action", "emotion", "visual_metaphor", "transition", "characters", "location"],
                    "properties": {
                        "chapter_id": {"type": "string"},
                        "first_segment": {"type": "string", "description": "Transcript segment ID, e.g. SEG_001"},
                        "last_segment": {"type": "string", "description": "Inclusive; same as first_segment for one segment"},
                        "beat_type": {"type": "string", "enum": BEAT_TYPES},
                        "purpose": {"type": "string", "description": "Hook / purpose of the scene"},
                        "action": {"type": "string", "description": "What happens visually"},
                        "emotion": {"type": "string"},
                        "visual_metaphor": {"type": "string", "description": "Empty string if none"},
                        "transition": {"type": "string"},
                        "characters": {"type": "array", "items": {"type": "string"},
                                       "description": "Names from the characters list; empty for pure infographic scenes"},
                        "location": {"type": "string"},
                        "on_screen_text": {"type": "array", "items": {"type": "string"},
                                           "description": "Short phrases, at most 7 words each"},
                        "notes": {"type": "string"},
                    },
                },
            },
        },
    },
}


class ScriptBlocked(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


class OutlineInvalid(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:3]))
        self.errors = errors


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------- availability
def script_status() -> dict:
    ready = bool(config.ANTHROPIC_API_KEY)
    return {"provider": "claude", "ready": ready, "model": config.CLAUDE_MODEL,
            "reason": None if ready else "claude_api_missing",
            "hint": None if ready else "Set ANTHROPIC_API_KEY in backend/.env and restart the backend."}


# ---------------------------------------------------------------- prompt
def load_transcript(project_id: str) -> dict:
    path = config.PROJECTS_DIR / project_id / "transcript" / "transcript.json"
    if not path.exists():
        raise ScriptBlocked("transcript_missing", "No transcript.json was found for this project.")
    return json.loads(path.read_text(encoding="utf-8"))


def format_transcript(doc: dict) -> str:
    low = set(doc.get("uncertain_segments") or [])
    lines = []
    for s in doc["segments"]:
        flag = "  [low confidence]" if s["id"] in low else ""
        lines.append(f"{s['id']} | {s['start']:.1f}-{s['end']:.1f}s | {s['text']}{flag}")
    return "\n".join(lines)


def build_user_prompt(project: dict, doc: dict, feedback: str | None, previous: dict | None) -> str:
    duration = doc.get("duration_seconds") or doc["segments"][-1]["end"]
    parts = [
        f"Episode working title: {project['title']}",
        f"Narration language: {doc.get('language')}. Duration: {duration:.0f}s. Segments: {len(doc['segments'])}.",
        "",
        "Task: plan the episode from the approved transcript below by calling `submit_scene_outline`.",
        "",
        "Rules:",
        "- Scene boundaries are transcript segment IDs. `first_segment` and `last_segment` are inclusive.",
        "- Every segment must belong to exactly one scene, in order, with no gaps and no overlaps.",
        "- Never rewrite, summarize, reorder, or correct the narration. You only direct the visuals.",
        "- Build scenes around meaningful actions or idea changes, typically 5-20 seconds, never more than 30 seconds.",
        "- Group scenes into chapters of roughly 60-90 seconds. Use ids CH_01, CH_02, ... in order.",
        "- Follow the style guide pacing: a visual change at least every 5-8 seconds (use separate scenes or a new action),",
        "  and an infographic, title_card, or takeaway_card beat about every 20-30 seconds.",
        "- Use a small reusable cast (2-4 characters). Reference characters by the exact names you list.",
        "- Respect the topic-sensitivity rules: respectful, age-appropriate, no stereotypes, nothing suggestive.",
        "- Essential information must not live only in tiny background details. on_screen_text phrases: at most 7 words.",
        "- Segments marked [low confidence] may contain recognition errors: do not base a visual on a doubtful word;",
        "  mention the doubt in `notes`.",
    ]
    if previous is not None and feedback:
        compact = {k: previous.get(k) for k in ("episode", "characters", "chapters")}
        compact["scenes"] = [
            {"chapter_id": s["chapter_id"], "segments": [s["transcript_segment_ids"][0], s["transcript_segment_ids"][-1]],
             "beat_type": s["beat_type"], "purpose": s["purpose"], "action": s["action"]}
            for s in previous.get("scenes", [])
        ]
        parts += ["", "This is a REVISION. The user reviewed the previous outline and asked for these changes:",
                  feedback.strip(), "", "Previous outline (for reference; keep what the user did not ask to change):",
                  json.dumps(compact, ensure_ascii=False, separators=(",", ":"))]
    elif feedback:
        parts += ["", "Extra direction from the user:", feedback.strip()]
    parts += ["", "Approved transcript (ID | time | text):", format_transcript(doc)]
    return "\n".join(parts)


# ---------------------------------------------------------------- Claude call
def _make_client():
    import anthropic
    return anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY, max_retries=2)


def _call_claude(system: str, user: str) -> dict:
    """One streamed request that forces the structured tool call; returns the tool input."""
    client = _make_client()
    with client.messages.stream(
        model=config.CLAUDE_MODEL,
        max_tokens=config.SCRIPT_MAX_OUTPUT_TOKENS,
        system=system,
        messages=[{"role": "user", "content": user}],
        tools=[OUTLINE_TOOL],
        tool_choice={"type": "tool", "name": OUTLINE_TOOL["name"]},
    ) as stream:
        message = stream.get_final_message()
    if message.stop_reason == "max_tokens":
        raise ScriptBlocked("output_truncated", "Claude's answer was cut off. Try a shorter episode or raise SCRIPT_MAX_OUTPUT_TOKENS.")
    for block in message.content:
        if block.type == "tool_use":
            return block.input
    raise ScriptBlocked("no_structured_output", "Claude did not return a scene outline.")


# ---------------------------------------------------------------- validation + assembly
def assemble(raw: dict, doc: dict, project: dict, version: int, model: str) -> tuple[dict, dict]:
    segs = doc["segments"]
    index = {s["id"]: i for i, s in enumerate(segs)}
    errors: list[str] = []

    characters, name_to_id = [], {}
    for i, c in enumerate(raw.get("characters") or [], 1):
        name = (c.get("name") or "").strip()
        if not name:
            errors.append(f"Character {i} has no name.")
            continue
        cid = f"CHAR_{i:03d}"
        name_to_id[name.lower()] = cid
        characters.append({"character_id": cid, "name": name, "role": c.get("role", ""), "age_group": c.get("age_group", ""),
                           "personality": c.get("personality", ""), "visual_notes": c.get("visual_notes", ""),
                           "approval_status": "pending"})

    chapters_raw = raw.get("chapters") or []
    chapter_ids = [c.get("chapter_id") for c in chapters_raw]
    if len(set(chapter_ids)) != len(chapter_ids):
        errors.append("Chapter ids must be unique.")

    raw_scenes = raw.get("scenes") or []
    if not raw_scenes:
        errors.append("No scenes were returned.")

    scenes, expected = [], 0
    finished_chapters, current_chapter = set(), None
    for n, s in enumerate(raw_scenes, 1):
        first, last = s.get("first_segment"), s.get("last_segment")
        a, b = index.get(first), index.get(last)
        if a is None or b is None:
            errors.append(f"Scene {n}: unknown segment id ({first} .. {last}). Use only ids from the transcript.")
            continue
        if a > b:
            errors.append(f"Scene {n}: first_segment {first} comes after last_segment {last}.")
            continue
        if a != expected:
            want = segs[expected]["id"] if expected < len(segs) else "the end"
            errors.append(f"Scene {n} starts at {first} but must start at {want}: scenes must cover every segment exactly once, in order.")
        expected = b + 1

        chapter = s.get("chapter_id")
        if chapter not in chapter_ids:
            errors.append(f"Scene {n}: chapter {chapter} is not in the chapters list.")
        elif chapter != current_chapter:
            if chapter in finished_chapters:
                errors.append(f"Scene {n}: chapter {chapter} reappears after another chapter; chapters must be contiguous.")
            if current_chapter is not None:
                finished_chapters.add(current_chapter)
            current_chapter = chapter

        beat = s.get("beat_type")
        if beat not in BEAT_TYPES:
            errors.append(f"Scene {n}: beat_type '{beat}' is invalid (use one of {', '.join(BEAT_TYPES)}).")

        char_ids = []
        for name in s.get("characters") or []:
            cid = name_to_id.get(str(name).strip().lower())
            if cid is None:
                errors.append(f"Scene {n}: character '{name}' is not in the characters list.")
            elif cid not in char_ids:
                char_ids.append(cid)

        start, end = segs[a]["start"], segs[b]["end"]
        pause = round(segs[b + 1]["start"] - end, 3) if b + 1 < len(segs) else 0.0
        scenes.append({
            "scene_id": f"SCENE_{len(scenes) + 1:03d}",
            "chapter_id": chapter,
            "start_seconds": start, "end_seconds": end,
            "timing": "from_transcript",
            "pause_after_seconds": max(pause, 0.0),
            "transcript_segment_ids": [x["id"] for x in segs[a:b + 1]],
            "characters": char_ids,
            "beat_type": beat,
            "purpose": s.get("purpose", ""), "action": s.get("action", ""), "emotion": s.get("emotion", ""),
            "visual_metaphor": s.get("visual_metaphor", ""), "transition": s.get("transition", ""),
            "on_screen_text": s.get("on_screen_text") or [],
            "environment": {"location": s.get("location", "")},
            "notes": s.get("notes", ""),
            "approval_status": "pending",
        })
    if expected < len(segs):
        errors.append(f"Segments from {segs[expected]['id']} to {segs[-1]['id']} are not covered by any scene.")
    for cid in chapter_ids:
        if cid not in {sc["chapter_id"] for sc in scenes}:
            errors.append(f"Chapter {cid} has no scenes.")
    if errors:
        raise OutlineInvalid(errors)

    chapters = []
    for c in chapters_raw:
        own = [s for s in scenes if s["chapter_id"] == c["chapter_id"]]
        chapters.append({"chapter_id": c["chapter_id"], "title": c.get("title", ""), "purpose": c.get("purpose", ""),
                         "scene_ids": [s["scene_id"] for s in own],
                         "start_seconds": own[0]["start_seconds"], "end_seconds": own[-1]["end_seconds"],
                         "approval_status": "pending"})

    # non-blocking advice
    warnings = []
    total = (doc.get("duration_seconds") or segs[-1]["end"])
    for s in scenes:
        if s["end_seconds"] - s["start_seconds"] > config.SCENE_MAX_SECONDS:
            warnings.append(f"{s['scene_id']} lasts {s['end_seconds'] - s['start_seconds']:.0f}s (over {config.SCENE_MAX_SECONDS:.0f}s); consider splitting it.")
    if total > 150:
        for c in chapters:
            d = c["end_seconds"] - c["start_seconds"]
            if d < 30 or d > 120:
                warnings.append(f"{c['chapter_id']} lasts {d:.0f}s (target 60-90s).")
    if total > 90:
        run_start = scenes[0]["start_seconds"]
        for s in scenes:
            if s["beat_type"] in NON_CHARACTER_BEATS:
                run_start = s["end_seconds"]
            elif s["end_seconds"] - run_start > 45:
                warnings.append(f"No infographic/title/takeaway beat between {run_start:.0f}s and {s['end_seconds']:.0f}s.")
                run_start = s["end_seconds"]

    transcript_version = project.get("transcript_version", 1)
    generated_at = _now()
    outline = {
        "version": version, "style_version": "1.0", "language": doc.get("language"), "generated_at": generated_at,
        "model": model, "source_transcript_version": transcript_version,
        "episode": raw.get("episode", {}), "characters": characters, "chapters": chapters, "scenes": scenes,
        "warnings": warnings,
    }
    script = {
        "version": version, "language": doc.get("language"), "generated_at": generated_at,
        "episode_title": (raw.get("episode") or {}).get("title") or project["title"],
        "source": "transcript/transcript.json", "source_transcript_version": transcript_version,
        "narration_is_verbatim": True,
        "scenes": [{
            "scene_id": s["scene_id"], "chapter_id": s["chapter_id"],
            "start_seconds": s["start_seconds"], "end_seconds": s["end_seconds"], "timing": "from_transcript",
            "narration": " ".join(x["text"] for x in segs if x["id"] in set(s["transcript_segment_ids"])),
            "segments": [{"id": x["id"], "start": x["start"], "end": x["end"], "text": x["text"]}
                         for x in segs if x["id"] in set(s["transcript_segment_ids"])],
        } for s in scenes],
    }
    return outline, script


# ---------------------------------------------------------------- pipeline
def _handoff(project_id: str, system: str, user: str) -> str:
    folder = config.PROJECTS_DIR / project_id / "script"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "handoff.json"
    path.write_text(json.dumps({
        "purpose": "Provider-neutral handoff: run this with any capable LLM that supports tool/JSON output, "
                   "then save the returned object as the input to the scene-outline assembler.",
        "system_prompt": system, "user_prompt": user, "output_schema": OUTLINE_TOOL["input_schema"],
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    return "script/handoff.json"


def _rotate(folder: Path, name: str, version: int) -> str | None:
    """Keep the previous file as <stem>.v<version-1>.json before it is overwritten."""
    target = folder / name
    if not target.exists():
        return None
    stem = name[:-5]
    backup = folder / f"{stem}.v{version - 1}.json"
    shutil.copy2(target, backup)
    return f"script/{backup.name}"


def _write(path: Path, data: dict) -> None:
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def run_script_generation(project_id: str, feedback: str | None = None) -> None:
    """Runs in a background thread. Always ends in `script_ready` or `script_blocked`."""
    try:
        update_project(project_id, status="script_generating", blocked_reason=None, blocked_detail=None,
                       approvals={"script": "pending"})
        project = get_project(project_id)
        doc = load_transcript(project_id)
        words = sum(len(s["text"].split()) for s in doc["segments"])
        if not doc["segments"]:
            raise ScriptBlocked("transcript_empty", "The transcript has no segments.")
        if words > config.SCRIPT_MAX_WORDS:
            raise ScriptBlocked("transcript_too_long", f"{words} words exceeds the single-pass limit of {config.SCRIPT_MAX_WORDS}.")

        folder = config.PROJECTS_DIR / project_id / "script"
        folder.mkdir(parents=True, exist_ok=True)
        previous = None
        if feedback and (folder / "scene-outline.json").exists():
            previous = json.loads((folder / "scene-outline.json").read_text(encoding="utf-8"))
        system = build_system_prompt(DIRECTOR_PROMPT, "transcript_approved")
        user = build_user_prompt(project, doc, feedback, previous)

        if not config.ANTHROPIC_API_KEY:
            path = _handoff(project_id, system, user)
            raise ScriptBlocked("claude_api_missing", f"Set ANTHROPIC_API_KEY in backend/.env. A provider-neutral prompt package was saved to {path}.")

        version = project.get("script_version", 0) + 1
        errors, outline, script = [], None, None
        for attempt in range(MAX_ATTEMPTS):
            prompt = user if attempt == 0 else (
                user + "\n\nYour previous answer was rejected for these problems. Return the full corrected outline:\n- "
                + "\n- ".join(errors[:12]))
            raw = _call_claude(system, prompt)
            try:
                outline, script = assemble(raw, doc, project, version, config.CLAUDE_MODEL)
                break
            except OutlineInvalid as exc:
                errors = exc.errors
        if outline is None:
            raise ScriptBlocked("invalid_outline", " | ".join(errors[:6]))

        backups = [_rotate(folder, "scene-outline.json", version), _rotate(folder, "script.json", version)]
        _write(folder / "scene-outline.json", outline)
        _write(folder / "script.json", script)
        update_project(project_id, status="script_ready", approvals={"script": "pending"}, script_version=version)

        def mutate(m):
            for a in m.setdefault("generated_assets", []):
                if a.get("type") in ("script", "scene_outline") and a.get("status") in ("draft", "approved"):
                    a["status"] = "superseded"
            for asset_id, kind, path, prev in (
                (f"SCRIPT_{version:03d}", "script", "script/script.json", backups[1]),
                (f"OUTLINE_{version:03d}", "scene_outline", "script/scene-outline.json", backups[0]),
            ):
                m["generated_assets"].append({
                    "asset_id": asset_id, "type": kind, "path": path, "version": version, "status": "draft",
                    "created_by_skill": "script-director", "provider": "claude", "model": config.CLAUDE_MODEL,
                    "style_version": "1.0", "previous_version_path": prev, "created_at": outline["generated_at"]})
            m.setdefault("tool_provenance", []).append({
                "tool": "claude", "version": config.CLAUDE_MODEL, "invoked_by_skill": "script-director",
                "at": outline["generated_at"], "result": "success"})
            m.setdefault("events", []).append({"at": outline["generated_at"], "event": "script_created",
                                               "version": version, "revision": bool(feedback)})
        update_manifest(project_id, mutate)
    except ScriptBlocked as exc:
        _block(project_id, exc.reason, exc.detail)
    except Exception as exc:  # network/auth/rate limit etc.: report it, never pretend success
        name = type(exc).__name__
        reason = "claude_api_key_invalid" if name == "AuthenticationError" else "provider_error"
        _block(project_id, reason, f"{name}: {str(exc)[:300]}")


def _block(project_id: str, reason: str, detail: str) -> None:
    update_project(project_id, status="script_blocked", blocked_reason=reason, blocked_detail=detail or None)

    def mutate(m):
        m.setdefault("tool_provenance", []).append({
            "tool": "claude", "version": config.CLAUDE_MODEL, "invoked_by_skill": "script-director",
            "at": _now(), "result": "blocked", "reason": reason})
        m.setdefault("events", []).append({"at": _now(), "event": "script_blocked", "reason": reason})
    update_manifest(project_id, mutate)
