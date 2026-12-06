"""storyboard-builder stage: approved script + locked cast -> timed, front-view-only storyboard shots.

Design rules (from skills/storyboard-builder/SKILL.md and CLAUDE.md):
- Only the FRONT view of each character exists, so every shot must be drawable from front-facing assets.
  Claude chooses from closed vocabularies (shot type, layout word, expression, background, camera move, lighting);
  the backend rejects anything outside them and any text that asks for a side / three-quarter / back view.
- Timing and narration are copied from the approved transcript by this code. Claude only picks which transcript
  segments each shot covers; shots must cover every segment of a chapter exactly once, in order.
- 16:9 and 9:16 are composed separately: `storyboard_layout.frame_plan` turns the layout word into numbers per format.
- Shots go to the user for approval before any image generation.
- If Claude cannot be called, the stage is `storyboard_blocked` and a provider-neutral handoff is written.
"""
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import config
from . import storyboard_layout as lay
from .skills_loader import build_system_prompt
from .storage import get_project, update_manifest, update_project

SHOT_TYPES = list(lay.SHOT_RULES) + [lay.CARD_SHOT]
PURPOSES = ["setup", "reaction", "dialogue", "emphasis", "reveal", "transition"]
BACKGROUNDS = ["home", "cafe", "office", "school", "park", "phone_screen", "plain_canvas"]  # style guide location library
CAMERA_MOVES = ["static", "slow_push_in", "slow_pull_out", "slow_pan_left", "slow_pan_right"]
LIGHTING = ["warm_soft", "cool_soft", "neutral_soft"]
ENV_MOTION = ["none", "parallax_drift", "light_shift", "drifting_particles"]
LIGHTING_ACCENTS = {"warm_soft": ["warm_coral", "soft_gold"], "cool_soft": ["calm_blue", "deep_indigo"],
                    "neutral_soft": ["calm_blue", "warm_coral"]}
POSE = "standing_front"            # the only pose that exists in v1 (front reference, arms down)
CAMERA_ANGLE = "eye_level_front"   # the only angle that exists in v1
NON_CHARACTER_BEATS = {"infographic", "title_card", "takeaway_card"}
MAX_ATTEMPTS = 2
MAX_PROPS = 2
LONG_SHOT_SECONDS = 8.0            # style guide: a visual change at least every 5-8 seconds

# Views and poses that have no artwork in v1. Matched against `action` and `props` only (never adaptation_note).
UNSUPPORTED = re.compile(
    r"\b(side[- ]?view|in profile|profile view|three[- ]quarter|3/4|back[- ]?view|from behind|behind (?:him|her|them)|"
    r"over[- ]the[- ]shoulder|top[- ]down|bird'?s[- ]eye|worm'?s[- ]eye|low[- ]angle|high[- ]angle|dutch angle|"
    r"orbit\w*|rotat\w+|turns? (?:around|away)|turns? (?:his|her|their) back|back (?:is )?turned|"
    r"walk(?:s|ing)?|run(?:s|ning)?|sit(?:s|ting)?|seated)\b", re.I)

DIRECTOR_PROMPT = """You are the storyboard artist for an educational cartoon channel about social relationships.
The narration is already recorded and its timing is authoritative; you never rewrite it. You turn each scene into
a few clear shots using only the artwork that exists: FRONT-FACING characters. Follow the loaded style guide and skill."""


class StoryboardBlocked(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


class StoryboardInvalid(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:3]))
        self.errors = errors


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_tokens() -> dict:
    return json.loads((config.TEMPLATES_DIR / "style-tokens.json").read_text(encoding="utf-8"))


def load_expressions() -> list[str]:
    try:
        return json.loads((config.TEMPLATES_DIR / "character-template.json").read_text(encoding="utf-8"))["expressions"]
    except (OSError, ValueError, KeyError):
        return ["neutral", "happy", "sad", "surprised", "angry", "thinking", "listening", "speaking",
                "awkward", "relieved", "anxious", "confident"]


def allowed_types(scene: dict) -> list[str]:
    """Card beats and scenes without characters can only be cards; every other scene needs a character shot."""
    if scene["beat_type"] in NON_CHARACTER_BEATS or not scene["characters"]:
        return [lay.CARD_SHOT]
    return list(lay.SHOT_RULES)


# ---------------------------------------------------------------- tool schema
def storyboard_tool(cast_ids: list[str], expressions: list[str]) -> dict:
    all_layouts = sorted({w for words in lay.LAYOUTS.values() for w in words}) + ["none"]
    return {
        "name": "submit_storyboard",
        "description": "Submit the shots for this chapter. Shots must cover every transcript segment of the chapter once, in order.",
        "input_schema": {
            "type": "object", "required": ["shots"],
            "properties": {"shots": {"type": "array", "items": {
                "type": "object",
                "required": ["scene_id", "first_segment", "last_segment", "shot_type", "purpose", "layout", "characters",
                             "background_id", "camera_movement", "lighting", "environment_motion", "action"],
                "properties": {
                    "scene_id": {"type": "string", "description": "SCENE_001 etc., exactly as given"},
                    "first_segment": {"type": "string", "description": "First transcript segment of the shot, e.g. SEG_004"},
                    "last_segment": {"type": "string", "description": "Inclusive; same as first_segment for one segment"},
                    "shot_type": {"type": "string", "enum": SHOT_TYPES},
                    "purpose": {"type": "string", "enum": PURPOSES},
                    "layout": {"type": "string", "enum": all_layouts, "description": "Screen layout word valid for the shot type; 'none' for card_full"},
                    "characters": {"type": "array", "description": "Left-to-right screen order; empty for card_full", "items": {
                        "type": "object", "required": ["character_id", "expression"],
                        "properties": {"character_id": {"type": "string", "enum": cast_ids},
                                       "expression": {"type": "string", "enum": expressions}}}},
                    "speaker": {"type": "string", "description": "character_id who speaks in this shot; empty string for voice-over only"},
                    "background_id": {"type": "string", "enum": BACKGROUNDS, "description": "plain_canvas for card_full"},
                    "props": {"type": "array", "items": {"type": "string"}, "description": f"At most {MAX_PROPS} simple props, up to 4 words each"},
                    "camera_movement": {"type": "string", "enum": CAMERA_MOVES},
                    "lighting": {"type": "string", "enum": LIGHTING},
                    "environment_motion": {"type": "string", "enum": ENV_MOTION},
                    "action": {"type": "string", "description": "What the viewer sees, in terms of front-facing figures and expressions"},
                    "adaptation_note": {"type": "string", "description": "If the scene asked for something undrawable and you replaced it, say what and with what; else empty"},
                },
            }}},
        },
    }


# ---------------------------------------------------------------- prompt
def _vocab_text() -> str:
    lines = []
    for st, (lo, hi, family, _crop) in lay.SHOT_RULES.items():
        count = str(lo) if lo == hi else f"{lo}-{hi}"
        words = " | ".join(lay.LAYOUTS[family])
        extra = " (triangle only with exactly 3)" if family == "group" else ""
        lines.append(f"- {st}: {count} character(s); layout: {words}{extra}")
    lines.append("- card_full: 0 characters; layout: none; only for infographic / title_card / takeaway_card scenes and scenes with no characters")
    return "\n".join(lines)


def build_user_prompt(chapter: dict, scenes: list[dict], cast: dict, seg_by_id: dict, expressions: list[str],
                      feedback: str | None, previous: list | None) -> str:
    parts = [
        f"Chapter {chapter['chapter_id']}: {chapter.get('title', '')}. Purpose: {chapter.get('purpose', '')}",
        "",
        "Task: storyboard every scene of this chapter by calling `submit_storyboard`.",
        "",
        "HARD CONSTRAINT: only the FRONT view of each character exists. Every shot must be drawable with front-facing,",
        "standing characters whose expression changes. Never use or describe: side view, profile, three-quarter view,",
        "back view or someone turning away, over-the-shoulder, top-down or dramatic angles, camera orbit, rotation,",
        "walking, running, or sitting poses. If the scene action needs one of these, replace it with a front-facing",
        "equivalent and say so in `adaptation_note`. Examples: 'looks behind him' -> front-facing surprised reaction;",
        "'walks in from the right' -> the character is already placed on the right; 'turns his back and leaves' ->",
        "front-facing sad or withdrawn expression; over-the-shoulder dialogue -> medium_two_front.",
        "",
        "Rules:",
        "- Shots of a scene cover that scene's transcript segments exactly once, in order. `first_segment` and `last_segment`",
        "  are inclusive and must belong to the shot's scene. A shot never spans two scenes.",
        f"- Use as few shots as clarity needs. Split a scene only at a segment boundary, when the idea changes or a shot would last over {LONG_SHOT_SECONDS:.0f}s.",
        "- Shot types and their layouts (characters are listed left to right in screen order):",
        _vocab_text(),
        "- Use close_single_front only for emotional emphasis, medium shots for most dialogue and reactions, a group shot only to show relationships.",
        "- Characters in a shot must come from that scene's character list. Expression must be one of: " + ", ".join(expressions) + ".",
        "  Choose the expression from the scene emotion and what the narration says; arm gestures are not drawn, so do not rely on them.",
        "- `speaker` is a character_id only if one visible character is clearly the one talking; otherwise leave it empty (voice-over).",
        "- background_id comes from the location library: " + ", ".join(BACKGROUNDS) + ". Map the scene's location to the nearest one; "
        "mention a poor match in adaptation_note. Use plain_canvas for card_full.",
        "- Props: at most 2 simple props per shot, up to 4 words each; they will be generated later as separate artwork.",
        "- lighting: warm_soft for encouragement and connection, cool_soft for conflict, boundaries and reflection, neutral_soft otherwise.",
        "- Camera moves are slow parallax pushes or pans only; use static when nothing needs emphasis.",
        "- Respect the topic-sensitivity rules: respectful, age-appropriate, no stereotypes, nothing suggestive, no humiliation.",
        "- Do not write narration or on-screen text; the backend copies both from the approved script.",
        "",
        "Cast (character_id | name | role | age group | must never change):",
    ]
    for cid, c in cast.items():
        parts.append(f"{cid} | {c['name']} | {c['role']} | {c['age_group']} | {'; '.join(c['avoid'][:3])}")
    parts += ["", "Scenes:"]
    for s in scenes:
        names = ", ".join(f"{cid} ({cast[cid]['name']})" for cid in s["characters"]) or "none"
        parts += [
            f"{s['scene_id']} | {s['beat_type']} | {s['start_seconds']:.1f}-{s['end_seconds']:.1f}s | characters: {names}",
            f"  purpose: {s.get('purpose', '')} | emotion: {s.get('emotion', '')} | location: {s.get('environment', {}).get('location', '')}",
            f"  action: {s.get('action', '')}",
        ]
        if s.get("visual_metaphor"):
            parts.append(f"  visual metaphor: {s['visual_metaphor']}")
        if s.get("transition"):
            parts.append(f"  transition: {s['transition']}")
        if s.get("on_screen_text"):
            parts.append(f"  on-screen text (copied by the backend): {' / '.join(s['on_screen_text'])}")
        if s.get("notes"):
            parts.append(f"  notes: {s['notes']}")
        for sid in s["transcript_segment_ids"]:
            seg = seg_by_id[sid]
            parts.append(f"  {sid} | {seg['start']:.1f}-{seg['end']:.1f}s | {seg['text']}")
    if feedback and previous:
        parts += ["", "This is a REVISION. The user reviewed the previous storyboard and asked for these changes:",
                  feedback.strip(), "", "Previous shots for this chapter (keep what the user did not ask to change):",
                  json.dumps(previous, ensure_ascii=False, separators=(",", ":"))]
    elif feedback:
        parts += ["", "Extra direction from the user:", feedback.strip()]
    return "\n".join(parts)


def _call_claude(system: str, user: str, tool: dict) -> dict:
    from . import script_director as sd  # shares the client factory
    client = sd._make_client()
    with client.messages.stream(
        model=config.CLAUDE_MODEL, max_tokens=config.STORYBOARD_MAX_OUTPUT_TOKENS, system=system,
        messages=[{"role": "user", "content": user}], tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
    ) as stream:
        message = stream.get_final_message()
    if message.stop_reason == "max_tokens":
        raise StoryboardBlocked("output_truncated", "Claude's answer was cut off. Raise STORYBOARD_MAX_OUTPUT_TOKENS.")
    for block in message.content:
        if block.type == "tool_use":
            return block.input
    raise StoryboardBlocked("no_structured_output", "Claude did not return a storyboard.")


# ---------------------------------------------------------------- validation + assembly
def _words(text: str) -> int:
    return len(text.split())


def _check_shot(label: str, s: dict, scene: dict, cast: dict, expressions: list[str], errors: list[str]) -> dict | None:
    """Validate one raw shot against the vocabularies. Returns normalized fields, or None when it has errors."""
    before = len(errors)
    st = s.get("shot_type")
    if st not in SHOT_TYPES:
        errors.append(f"{label}: shot_type '{st}' is invalid (use one of {', '.join(SHOT_TYPES)}).")
    elif st not in allowed_types(scene):
        if st == lay.CARD_SHOT:
            errors.append(f"{label}: {scene['scene_id']} is a {scene['beat_type']} scene with characters; use a character shot, not card_full.")
        else:
            errors.append(f"{label}: {scene['scene_id']} is a {scene['beat_type']} scene"
                          f"{' without characters' if not scene['characters'] else ''}; use card_full, not {st}.")
    purpose = s.get("purpose")
    if purpose not in PURPOSES:
        errors.append(f"{label}: purpose '{purpose}' is invalid (use one of {', '.join(PURPOSES)}).")

    chars, seen = [], set()
    for c in s.get("characters") or []:
        cid, expr = c.get("character_id"), c.get("expression")
        if cid not in cast:
            errors.append(f"{label}: character '{cid}' is not in the cast.")
        elif cid not in scene["characters"]:
            errors.append(f"{label}: {cid} is not in {scene['scene_id']}'s character list.")
        elif cid in seen:
            errors.append(f"{label}: {cid} appears twice in the same shot.")
        seen.add(cid)
        if expr not in expressions:
            errors.append(f"{label}: expression '{expr}' for {cid} is invalid (use one of {', '.join(expressions)}).")
        chars.append({"character_id": cid, "expression": expr})

    layout = s.get("layout")
    if st == lay.CARD_SHOT:
        if chars:
            errors.append(f"{label}: card_full has no characters.")
        if layout not in ("none", "", None):
            errors.append(f"{label}: card_full has no layout (use 'none').")
        layout = None
    elif st in lay.SHOT_RULES:
        lo, hi, _family, _crop = lay.SHOT_RULES[st]
        if not lo <= len(chars) <= hi:
            errors.append(f"{label}: {st} needs {lo if lo == hi else f'{lo}-{hi}'} character(s) but has {len(chars)}.")
        elif layout not in lay.allowed_layouts(st, len(chars)):
            errors.append(f"{label}: layout '{layout}' is not valid for {st} with {len(chars)} character(s) "
                          f"(use {', '.join(lay.allowed_layouts(st, len(chars)))}).")

    speaker = (s.get("speaker") or "").strip() or None
    if speaker and speaker not in seen:
        errors.append(f"{label}: speaker {speaker} is not visible in the shot.")

    background = s.get("background_id")
    if st == lay.CARD_SHOT:
        background = "plain_canvas"
    elif background not in BACKGROUNDS:
        errors.append(f"{label}: background_id '{background}' is invalid (use one of {', '.join(BACKGROUNDS)}).")

    extras = {}
    for field, allowed, default in (("camera_movement", CAMERA_MOVES, "static"), ("lighting", LIGHTING, "neutral_soft"),
                                    ("environment_motion", ENV_MOTION, "none")):
        value = s.get(field) or default
        if value not in allowed:
            errors.append(f"{label}: {field} '{value}' is invalid (use one of {', '.join(allowed)}).")
        extras[field] = value

    action = (s.get("action") or "").strip()
    if not action:
        errors.append(f"{label}: action is empty.")
    elif len(action) > 240:
        errors.append(f"{label}: action is longer than 240 characters.")
    elif (m := UNSUPPORTED.search(action)):
        errors.append(f"{label}: action mentions '{m.group(0)}', which needs a view or pose that has no artwork "
                      "(only front-facing standing figures exist). Describe it as a front-facing expression change and explain the replacement in adaptation_note.")

    props = [str(p).strip() for p in (s.get("props") or []) if str(p).strip()] if st != lay.CARD_SHOT else []
    if len(props) > MAX_PROPS:
        errors.append(f"{label}: at most {MAX_PROPS} props per shot.")
    for p in props:
        if _words(p) > 4:
            errors.append(f"{label}: prop '{p}' is longer than 4 words.")
        elif (m := UNSUPPORTED.search(p)):
            errors.append(f"{label}: prop '{p}' mentions '{m.group(0)}', which has no artwork in v1.")

    if len(errors) > before:
        return None
    return {"shot_type": st, "purpose": purpose, "layout": layout, "characters": chars, "speaker": speaker,
            "background_id": background, "props": props, "action": action,
            "adaptation_note": (s.get("adaptation_note") or "").strip() or None, **extras}


def _composition_text(fmt: str, st: str, layout: str | None, chars: list[dict], plan: list[dict]) -> str:
    if st == lay.CARD_SHOT:
        return ("Full-frame card composed for this format; keep text inside the safe area."
                if fmt == "16:9" else "Full-frame card composed for portrait; keep text between 10% and 80% of the height.")
    where = "; ".join(f"{c['name']} x={p['x']:.0%} top={p['top']:.0%} ({p['crop'].replace('_', ' ')})" for c, p in zip(chars, plan))
    note = "" if fmt == "16:9" else " Composed separately for 9:16: faces stay inside the safe area (top 10% and bottom 20% clear)."
    return f"{st}, layout {layout}: {where}.{note}"


def assemble_chapter(raw: dict, scenes: list[dict], seg_by_id: dict, cast: dict, expressions: list[str],
                     tokens: dict, first_number: int) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    scene_by_id = {s["scene_id"]: s for s in scenes}
    flat = [(s["scene_id"], sid) for s in scenes for sid in s["transcript_segment_ids"]]
    flat_index = {pair: i for i, pair in enumerate(flat)}
    raw_shots = raw.get("shots") or []
    if not raw_shots:
        errors.append("No shots were returned.")

    shots, pointer, referenced = [], 0, set()
    for n, s in enumerate(raw_shots, 1):
        label = f"Shot {n}"
        sid = s.get("scene_id")
        scene = scene_by_id.get(sid)
        if scene is None:
            errors.append(f"{label}: scene_id '{sid}' is not in this chapter ({', '.join(scene_by_id)}).")
            continue
        referenced.add(sid)
        first, last = s.get("first_segment"), s.get("last_segment")
        ids = scene["transcript_segment_ids"]
        if first not in ids or last not in ids:
            errors.append(f"{label}: segments {first} .. {last} must both belong to {sid} ({ids[0]} .. {ids[-1]}).")
            continue
        a, b = ids.index(first), ids.index(last)
        if a > b:
            errors.append(f"{label}: first_segment {first} comes after last_segment {last}.")
            continue
        start = flat_index[(sid, first)]
        if start != pointer:
            want = flat[pointer][1] if pointer < len(flat) else "the end"
            errors.append(f"{label} starts at {first} but must start at {want}: shots must cover every segment exactly once, in order.")
        pointer = start + (b - a + 1)

        fields = _check_shot(label, s, scene, cast, expressions, errors)
        if fields is None:
            continue
        seg_range = ids[a:b + 1]
        shots.append((scene, seg_range, fields))
    if pointer < len(flat):
        errors.append(f"Segments from {flat[pointer][1]} onward are not covered by any shot.")
    for sc in scenes:
        if sc["scene_id"] not in referenced:
            errors.append(f"{sc['scene_id']} has no shot.")
    if errors:
        raise StoryboardInvalid(errors)

    out, warnings, first_in_scene = [], [], set()
    for i, (scene, seg_range, f) in enumerate(shots):
        start, end = seg_by_id[seg_range[0]]["start"], seg_by_id[seg_range[-1]]["end"]
        names = [{"character_id": c["character_id"], "name": cast[c["character_id"]]["name"]} for c in f["characters"]]
        frames, texts = {}, {}
        for fmt in ("16:9", "9:16"):
            plan = lay.frame_plan(f["shot_type"], f["layout"], len(f["characters"]), fmt) if f["layout"] else []
            frames[fmt] = {"canvas": list(lay.CANVAS[fmt]), "characters": [
                {"character_id": c["character_id"], **p} for c, p in zip(f["characters"], plan)]}
            texts[fmt] = _composition_text(fmt, f["shot_type"], f["layout"], names, plan)
        characters = [{
            "character_id": c["character_id"], "name": cast[c["character_id"]]["name"], "expression": c["expression"],
            "pose": POSE, "role": ("speaking" if c["character_id"] == f["speaker"]
                                   else "listening" if f["speaker"] else "present")} for c in f["characters"]]
        first = scene["scene_id"] not in first_in_scene
        first_in_scene.add(scene["scene_id"])
        out.append({
            "shot_id": f"SHOT_{first_number + i:03d}", "scene_id": scene["scene_id"], "chapter_id": scene["chapter_id"],
            "beat_type": scene["beat_type"], "start_seconds": start, "end_seconds": end,
            "transcript_segment_ids": seg_range,
            "narration": " ".join(seg_by_id[x]["text"] for x in seg_range),
            "shot_type": f["shot_type"], "purpose": f["purpose"], "layout": f["layout"],
            "camera": {"angle": CAMERA_ANGLE, "movement": f["camera_movement"], "parallax": tokens["parallax"]},
            "characters": characters, "speaker": f["speaker"],
            "background_id": f["background_id"], "source_location": scene.get("environment", {}).get("location", ""),
            "props": f["props"], "lighting": f["lighting"], "environment_motion": f["environment_motion"],
            "palette_accent_tokens": LIGHTING_ACCENTS[f["lighting"]],
            "action": f["action"], "adaptation_note": f["adaptation_note"],
            "on_screen_text": list(scene.get("on_screen_text") or []) if first else [],
            "frame": frames, "composition": {"landscape": texts["16:9"], "portrait": texts["9:16"]},
            "safe_areas": {"16:9": {"canvas": [1920, 1080], "subtitle_band": [0.78, 0.94]},
                           "9:16": {"canvas": [1080, 1920], "top_clear": lay.PORTRAIT_TOP_CLEAR,
                                    "bottom_clear": lay.PORTRAIT_BOTTOM_CLEAR, "subtitle_band": [0.62, 0.78]}},
            "style_version": tokens["style_version"], "approval_status": "pending",
        })

    # non-blocking advice
    for shot in out:
        d = shot["end_seconds"] - shot["start_seconds"]
        if d > LONG_SHOT_SECONDS:
            warnings.append(f"{shot['shot_id']} lasts {d:.0f}s (over {LONG_SHOT_SECONDS:.0f}s); consider a visual change inside it.")
    for a, b, c in zip(out, out[1:], out[2:]):
        key = lambda x: (x["shot_type"], x["layout"], tuple(ch["character_id"] for ch in x["characters"]), x["background_id"])
        if key(a) == key(b) == key(c):
            warnings.append(f"{a['shot_id']} to {c['shot_id']} repeat the same composition three times in a row.")
    for sc in scenes:
        if sc["beat_type"] == "closeup" and not any(s["scene_id"] == sc["scene_id"] and s["shot_type"] == "close_single_front" for s in out):
            warnings.append(f"{sc['scene_id']} is a closeup beat but has no close_single_front shot.")
    return out, warnings


# ---------------------------------------------------------------- pipeline
def _write(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_cast(root: Path) -> dict:
    """Locked cast from the approved character bible: character_id -> brief."""
    folder = root / "characters"
    bible_path = folder / "character-bible.json"
    if not bible_path.exists():
        raise StoryboardBlocked("characters_missing", "The character bible was not found.")
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    if bible.get("approval_status") != "approved":
        raise StoryboardBlocked("characters_not_approved", "Approve and lock the cast before building the storyboard.")
    cast = {}
    for c in bible["characters"]:
        rec = json.loads((folder / f"{c['character_id']}.json").read_text(encoding="utf-8"))
        if rec.get("approval_status") != "approved":
            raise StoryboardBlocked("characters_not_approved", f"{c['character_id']} is not approved.")
        cast[c["character_id"]] = {"name": rec["name"], "role": rec.get("role", ""), "age_group": rec.get("age_group", ""),
                                   "avoid": rec.get("negative_constraints") or []}
    return cast


def _compact(shots: list[dict]) -> list[dict]:
    return [{"scene_id": s["scene_id"], "segments": [s["transcript_segment_ids"][0], s["transcript_segment_ids"][-1]],
             "shot_type": s["shot_type"], "layout": s["layout"],
             "characters": [{"character_id": c["character_id"], "expression": c["expression"]} for c in s["characters"]],
             "background_id": s["background_id"], "camera_movement": s["camera"]["movement"], "lighting": s["lighting"],
             "action": s["action"]} for s in shots]


def run_storyboard_generation(project_id: str, feedback: str | None = None) -> None:
    """Background job. Always ends in `storyboard_ready` or `storyboard_blocked`."""
    try:
        update_project(project_id, status="storyboard_generating", blocked_reason=None, blocked_detail=None,
                       approvals={"storyboard": "pending"}, storyboard_progress=None)
        project = get_project(project_id)
        root = config.PROJECTS_DIR / project_id
        outline_path = root / "script" / "scene-outline.json"
        transcript_path = root / "transcript" / "transcript.json"
        if not outline_path.exists():
            raise StoryboardBlocked("outline_missing", "The approved scene outline was not found.")
        if not transcript_path.exists():
            raise StoryboardBlocked("transcript_missing", "The approved transcript was not found.")
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
        if not outline.get("scenes"):
            raise StoryboardBlocked("no_scenes", "The approved outline has no scenes.")
        seg_by_id = {s["id"]: s for s in json.loads(transcript_path.read_text(encoding="utf-8"))["segments"]}
        cast = load_cast(root)
        for s in outline["scenes"]:
            for cid in s["characters"]:
                if cid not in cast:
                    raise StoryboardBlocked("characters_missing", f"{s['scene_id']} uses {cid}, which is not in the approved cast.")
        tokens, expressions = load_tokens(), load_expressions()
        tool = storyboard_tool(list(cast), expressions)
        system = build_system_prompt(DIRECTOR_PROMPT, "characters_approved")

        folder = root / "storyboard"
        folder.mkdir(parents=True, exist_ok=True)
        prev_shots: dict[str, list] = {}
        if feedback and (folder / "storyboard.json").exists():
            old = json.loads((folder / "storyboard.json").read_text(encoding="utf-8"))
            for s in old.get("shots", []):
                prev_shots.setdefault(s["chapter_id"], []).append(s)
        chapters = outline["chapters"]
        scenes_of = {c["chapter_id"]: [s for s in outline["scenes"] if s["chapter_id"] == c["chapter_id"]] for c in chapters}
        users = {c["chapter_id"]: build_user_prompt(
            c, scenes_of[c["chapter_id"]], cast, seg_by_id, expressions, feedback,
            _compact(prev_shots[c["chapter_id"]]) if prev_shots.get(c["chapter_id"]) else None) for c in chapters}

        if not config.ANTHROPIC_API_KEY:
            _write(folder / "handoff.json", {
                "purpose": "Provider-neutral handoff: run each chapter prompt with any capable LLM that supports tool/JSON output.",
                "system_prompt": system, "output_schema": tool["input_schema"],
                "chapters": [{"chapter_id": cid, "user_prompt": u} for cid, u in users.items()]})
            raise StoryboardBlocked("claude_api_missing", "Set ANTHROPIC_API_KEY in backend/.env. A provider-neutral prompt package was saved to storyboard/handoff.json.")

        version = project.get("storyboard_version", 0) + 1
        all_shots, warnings = [], []
        for i, ch in enumerate(chapters):
            update_project(project_id, storyboard_progress={"done": i, "total": len(chapters)})
            cid, errors, result = ch["chapter_id"], [], None
            for attempt in range(MAX_ATTEMPTS):
                prompt = users[cid] if attempt == 0 else (
                    users[cid] + "\n\nYour previous answer was rejected for these problems. Return the full corrected storyboard for this chapter:\n- "
                    + "\n- ".join(errors[:12]))
                raw = _call_claude(system, prompt, tool)
                try:
                    result = assemble_chapter(raw, scenes_of[cid], seg_by_id, cast, expressions, tokens, len(all_shots) + 1)
                    break
                except StoryboardInvalid as exc:
                    errors = exc.errors
            if result is None:
                raise StoryboardBlocked("invalid_storyboard", f"{cid}: " + " | ".join(errors[:6]))
            all_shots += result[0]
            warnings += result[1]

        generated_at = _now()
        chapter_rows = []
        for ch in chapters:
            own = [s for s in all_shots if s["chapter_id"] == ch["chapter_id"]]
            chapter_rows.append({"chapter_id": ch["chapter_id"], "title": ch.get("title", ""), "shot_ids": [s["shot_id"] for s in own],
                                 "start_seconds": own[0]["start_seconds"], "end_seconds": own[-1]["end_seconds"], "approval_status": "pending"})
        card_shots = [s for s in all_shots if s["shot_type"] == lay.CARD_SHOT]
        prop_names = sorted({p for s in all_shots for p in s["props"]})
        board = {
            "version": version, "style_version": tokens["style_version"], "generated_at": generated_at, "model": config.CLAUDE_MODEL,
            "view_constraint": "front_only",
            "source_script_version": project.get("script_version"), "source_characters_version": project.get("characters_version"),
            "chapters": chapter_rows,
            "scenes": [{"scene_id": s["scene_id"], "chapter_id": s["chapter_id"], "beat_type": s["beat_type"],
                        "shot_ids": [x["shot_id"] for x in all_shots if x["scene_id"] == s["scene_id"]]} for s in outline["scenes"]],
            "shots": all_shots,
            "asset_requests": {
                "backgrounds": sorted({s["background_id"] for s in all_shots if s["shot_type"] != lay.CARD_SHOT}),
                "props": prop_names,
                "cards": [{"shot_id": s["shot_id"], "scene_id": s["scene_id"], "beat_type": s["beat_type"],
                           "on_screen_text": s["on_screen_text"]} for s in card_shots],
                "character_views": "front only: no side, three-quarter or back reference is required by this storyboard",
            },
            "warnings": warnings, "approval_status": "pending",
        }

        backup = None
        target = folder / "storyboard.json"
        if target.exists():
            backup_path = folder / f"storyboard.v{version - 1}.json"
            shutil.copy2(target, backup_path)
            backup = f"storyboard/{backup_path.name}"
        _write(target, board)
        (folder / "handoff.json").unlink(missing_ok=True)  # stale once a real storyboard exists
        update_project(project_id, status="storyboard_ready", approvals={"storyboard": "pending"},
                       storyboard_version=version, storyboard_progress=None)

        def mutate(m):
            for a in m.setdefault("generated_assets", []):
                if a.get("type") == "storyboard" and a.get("status") in ("draft", "approved"):
                    a["status"] = "superseded"
            m["generated_assets"].append({
                "asset_id": f"STORYBOARD_{version:03d}", "type": "storyboard", "path": "storyboard/storyboard.json",
                "version": version, "status": "draft", "created_by_skill": "storyboard-builder", "provider": "claude",
                "model": config.CLAUDE_MODEL, "style_version": tokens["style_version"], "previous_version_path": backup,
                "created_at": generated_at})
            m.setdefault("tool_provenance", []).append({"tool": "claude", "version": config.CLAUDE_MODEL,
                                                        "invoked_by_skill": "storyboard-builder", "at": generated_at, "result": "success"})
            m.setdefault("events", []).append({"at": generated_at, "event": "storyboard_created", "version": version,
                                               "revision": bool(feedback), "shots": len(all_shots)})
        update_manifest(project_id, mutate)
    except StoryboardBlocked as exc:
        _block(project_id, exc.reason, exc.detail)
    except Exception as exc:  # network/auth/rate limit etc.: report it, never pretend success
        name = type(exc).__name__
        _block(project_id, "claude_api_key_invalid" if name == "AuthenticationError" else "provider_error", f"{name}: {str(exc)[:300]}")


def _block(project_id: str, reason: str, detail: str) -> None:
    update_project(project_id, status="storyboard_blocked", blocked_reason=reason, blocked_detail=detail or None,
                   storyboard_progress=None)

    def mutate(m):
        m.setdefault("tool_provenance", []).append({"tool": "claude", "version": config.CLAUDE_MODEL, "invoked_by_skill": "storyboard-builder",
                                                    "at": _now(), "result": "blocked", "reason": reason})
        m.setdefault("events", []).append({"at": _now(), "event": "storyboard_blocked", "reason": reason})
    update_manifest(project_id, mutate)


def approve_storyboard(project_id: str) -> dict:
    """Approve the storyboard: every chapter and shot is marked approved, which unlocks image generation."""
    now = _now()
    path = config.PROJECTS_DIR / project_id / "storyboard" / "storyboard.json"
    board = json.loads(path.read_text(encoding="utf-8"))
    for s in board["shots"]:
        s["approval_status"] = "approved"
    for c in board["chapters"]:
        c["approval_status"] = "approved"
    board["approval_status"], board["approved_at"] = "approved", now
    _write(path, board)
    updated = update_project(project_id, status="storyboard_approved", approvals={"storyboard": "approved"})

    def mutate(m):
        for a in m.get("generated_assets", []):
            if a.get("type") == "storyboard" and a.get("status") == "draft":
                a["status"] = "approved"
        m.setdefault("approvals", []).append({"gate": "storyboard", "chapter_id": None, "status": "approved", "by": "user", "at": now, "notes": ""})
        m.setdefault("events", []).append({"at": now, "event": "storyboard_approved"})
    update_manifest(project_id, mutate)
    return updated
