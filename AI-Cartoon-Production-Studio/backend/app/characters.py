"""character-bible stage: approved script -> locked character designs + model sheets.

- Claude chooses design parameters (skin tone id, hair, outfit tokens, face lock...) from the style guide's
  fixed vocabulary; it never writes free-form colors for clothing or skin.
- The backend validates the cast against the style guide (palette tokens, six skin tones, distinct silhouettes)
  and renders a deterministic flat-vector model sheet per character (SVG: front view, 12 expressions, 8 mouths).
- The backend also draws procedural turnaround views (three-quarter, side, back) from the same design, so the
  identity cannot drift between views. They are reference views, not hand-drawn art; the pose sheet and the
  separated rig layers are still `required` in each record's asset checklist and are never reported as done.
- The cast must be approved by the user before the storyboard stage starts.
"""
import copy
import json
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from . import config
from . import character_renderer as renderer
from . import turnaround_renderer as turnaround
from .skills_loader import build_system_prompt
from .storage import get_project, update_manifest, update_project

HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
HAIR_STYLES = ["short", "side_part", "curly", "long", "bun", "bald"]
FACIAL_HAIR = ["none", "mustache", "beard"]
GLASSES = ["none", "round", "square"]
BODY_TYPES = ["slim", "average", "broad"]
HEIGHTS = ["short", "average", "tall"]
TOP_STYLES = ["tshirt", "shirt", "vest", "hoodie"]
EYE_SHAPES = ["dot", "oval"]
EYE_SPACING = ["close", "medium", "wide"]
BROWS = ["thin", "medium", "thick"]
NOSES = ["none", "tick", "curve", "dot"]
MAX_ATTEMPTS = 2
CHAR_ASSET_TYPES = ("character_bible", "character_record", "character_sheet", "character_turnaround")
TURNAROUND_ASSETS = {"side reference": "view_side", "three-quarter reference": "view_three_quarter", "back reference": "view_back"}
TURNAROUND_REFS = {"side": "view_side", "three_quarter": "view_three_quarter", "back": "view_back"}

DESIGNER_PROMPT = """You are the character designer for an educational cartoon channel about social relationships.
Design each character of the approved cast using only the style guide's vocabulary: skin tone ids, palette tokens,
and the parametric face and outfit options in the tool. Your designs will be rendered exactly as specified and then
locked after the user approves them. Follow the loaded style guide and skill."""


class CharacterBlocked(Exception):
    def __init__(self, reason: str, detail: str = ""):
        super().__init__(detail or reason)
        self.reason = reason
        self.detail = detail


class DesignInvalid(Exception):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors[:3]))
        self.errors = errors


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_tokens() -> dict:
    return json.loads((config.TEMPLATES_DIR / "style-tokens.json").read_text(encoding="utf-8"))


def design_tool(tokens: dict) -> dict:
    tone_ids = [t["id"] for t in tokens["skin_tones"]]
    palette = list(tokens["palette"].keys())
    return {
        "name": "submit_character_designs",
        "description": "Submit one design per cast member. Use exactly the character_ids provided.",
        "input_schema": {
            "type": "object", "required": ["characters"],
            "properties": {"characters": {"type": "array", "items": {
                "type": "object",
                "required": ["character_id", "skin_tone_id", "hair_style", "hair_color", "facial_hair", "glasses", "body_type",
                             "height", "top_style", "top_token", "detail_token", "bottom_token", "eye_shape", "eye_spacing",
                             "brow_thickness", "nose_mark", "outfit_description", "personality_traits",
                             "posture_and_gestures", "signature_poses", "expression_notes", "design_rationale", "avoid"],
                "properties": {
                    "character_id": {"type": "string", "description": "CHAR_001 etc., exactly as given"},
                    "skin_tone_id": {"type": "string", "enum": tone_ids},
                    "hair_style": {"type": "string", "enum": HAIR_STYLES},
                    "hair_color": {"type": "string", "description": "Natural hair color as #RRGGBB (dark brown, black, auburn, blonde, gray...)"},
                    "facial_hair": {"type": "string", "enum": FACIAL_HAIR},
                    "glasses": {"type": "string", "enum": GLASSES},
                    "body_type": {"type": "string", "enum": BODY_TYPES},
                    "height": {"type": "string", "enum": HEIGHTS},
                    "top_style": {"type": "string", "enum": TOP_STYLES,
                                  "description": "tshirt, shirt (collar), vest (vest over shirt), hoodie"},
                    "top_token": {"type": "string", "enum": palette, "description": "Main color of top and sleeves"},
                    "detail_token": {"type": "string", "enum": palette, "description": "Collar / vest / hood / neckline color"},
                    "bottom_token": {"type": "string", "enum": palette, "description": "Trousers or skirt color"},
                    "eye_shape": {"type": "string", "enum": EYE_SHAPES},
                    "eye_spacing": {"type": "string", "enum": EYE_SPACING},
                    "brow_thickness": {"type": "string", "enum": BROWS},
                    "nose_mark": {"type": "string", "enum": NOSES},
                    "outfit_description": {"type": "string"},
                    "personality_traits": {"type": "array", "items": {"type": "string"}, "description": "2-4 traits"},
                    "posture_and_gestures": {"type": "string"},
                    "signature_poses": {"type": "array", "items": {"type": "string"}, "description": "3-6 short pose descriptions"},
                    "expression_notes": {"type": "string", "description": "How this character shows emotion"},
                    "design_rationale": {"type": "string"},
                    "avoid": {"type": "array", "items": {"type": "string"}, "description": "Features that must never drift"},
                },
            }}},
        },
    }


# ---------------------------------------------------------------- prompt
def build_user_prompt(outline: dict, tokens: dict, feedback: str | None, previous: list | None) -> str:
    scenes_by_char: dict[str, list[str]] = {}
    for s in outline["scenes"]:
        for cid in s["characters"]:
            scenes_by_char.setdefault(cid, []).append(s["purpose"])
    parts = [
        f"Episode: {outline.get('episode', {}).get('title', '')}. Central idea: {outline.get('episode', {}).get('central_idea', '')}",
        f"Audience: {outline.get('episode', {}).get('audience', '')}. Tone: {outline.get('episode', {}).get('tone', '')}",
        "",
        "Task: design every character below by calling `submit_character_designs`.",
        "",
        "Rules:",
        "- Return exactly one design per character_id listed, using those ids; do not add or remove characters.",
        "- Respect the cast brief (name, role, age group, personality, visual notes). Do not rename anyone.",
        "- Skin: choose a skin_tone_id from the fixed set; the cast must show a range of tones, never one tone for everyone.",
        "- Clothing colors are palette tokens only. Hair color is a natural #RRGGBB tone with clear contrast against the skin tone.",
        "- Each character must be recognizable by silhouette alone: no two characters may share both hair_style and top_token.",
        "- Face lock (eye shape/spacing, brow thickness, nose mark) must differ enough to tell characters apart at a glance.",
        "- Vary body_type and height naturally; respect the age group (do not make adults look like children or the reverse).",
        "- No stereotypes by gender, culture, or role. Outfits are everyday, modest, and age-appropriate.",
        "- `avoid` lists features that must not drift between scenes (for example: 'never remove the round glasses').",
        "",
        f"Skin tones: " + "; ".join(f"{t['id']} {t['name']} {t['hex']}" for t in tokens["skin_tones"]),
        f"Palette tokens: " + "; ".join(f"{k} {v}" for k, v in tokens["palette"].items()),
        "",
        "Cast brief (id | name | role | age group | personality | visual notes):",
    ]
    for c in outline["characters"]:
        parts.append(f"{c['character_id']} | {c['name']} | {c['role']} | {c['age_group']} | {c.get('personality', '')} | {c.get('visual_notes', '')}")
        for purpose in scenes_by_char.get(c["character_id"], [])[:3]:
            parts.append(f"    appears in: {purpose}")
    if feedback and previous:
        parts += ["", "This is a REVISION. The user reviewed the previous designs and asked for these changes:",
                  feedback.strip(), "", "Previous designs (keep what the user did not ask to change):",
                  json.dumps(previous, ensure_ascii=False, separators=(",", ":"))]
    elif feedback:
        parts += ["", "Extra direction from the user:", feedback.strip()]
    return "\n".join(parts)


def _call_claude(system: str, user: str, tool: dict) -> dict:
    from . import script_director as sd  # shares the client factory
    client = sd._make_client()
    with client.messages.stream(
        model=config.CLAUDE_MODEL, max_tokens=config.CHARACTER_MAX_OUTPUT_TOKENS, system=system,
        messages=[{"role": "user", "content": user}], tools=[tool],
        tool_choice={"type": "tool", "name": tool["name"]},
    ) as stream:
        message = stream.get_final_message()
    if message.stop_reason == "max_tokens":
        raise CharacterBlocked("output_truncated", "Claude's answer was cut off. Raise CHARACTER_MAX_OUTPUT_TOKENS.")
    for block in message.content:
        if block.type == "tool_use":
            return block.input
    raise CharacterBlocked("no_structured_output", "Claude did not return character designs.")


# ---------------------------------------------------------------- turnaround helpers
def turnaround_path(cid: str) -> str:
    return f"characters/{cid}.turnaround.svg"


def mark_turnaround(rec: dict) -> None:
    """Record the procedural side / three-quarter / back views in the references and the asset checklist."""
    path = turnaround_path(rec["character_id"])
    refs = rec.setdefault("references", {})
    for key, anchor in TURNAROUND_REFS.items():
        refs[key] = f"{path}#{anchor}"
    for item in rec.get("asset_checklist", []):
        if item["asset"] in TURNAROUND_ASSETS:
            item.update({"status": "generated", "path": f"{path}#{TURNAROUND_ASSETS[item['asset']]}", "kind": "procedural_svg"})


def render_turnaround_svg(rec: dict, palette: dict) -> str:
    svg = turnaround.turnaround_sheet(rec["render_spec"], palette)
    try:
        ET.fromstring(svg)
    except ET.ParseError as exc:
        raise CharacterBlocked("render_failed", f"{rec['character_id']}: the turnaround sheet is not valid SVG ({exc}).")
    return svg


# ---------------------------------------------------------------- validation + assembly
def _enum(errors, cid, field, value, allowed):
    if value not in allowed:
        errors.append(f"{cid}: {field} '{value}' is invalid (use one of {', '.join(allowed)}).")
        return False
    return True


def assemble(raw: dict, outline: dict, tokens: dict, version: int, template: dict) -> tuple[list[dict], dict]:
    errors, warnings = [], []
    cast = {c["character_id"]: c for c in outline["characters"]}
    tones = {t["id"]: t["hex"] for t in tokens["skin_tones"]}
    palette = tokens["palette"]
    designs = {}
    for d in raw.get("characters") or []:
        cid = d.get("character_id")
        if cid in designs:
            errors.append(f"{cid} appears more than once.")
        designs[cid] = d
    for cid in cast:
        if cid not in designs:
            errors.append(f"{cid} ({cast[cid]['name']}) has no design.")
    for cid in designs:
        if cid not in cast:
            errors.append(f"{cid} is not in the cast; return only the listed character ids.")

    records = []
    for cid, c in cast.items():
        d = designs.get(cid)
        if d is None:
            continue
        before = len(errors)
        _enum(errors, cid, "skin_tone_id", d.get("skin_tone_id"), list(tones))
        for field, allowed in (("hair_style", HAIR_STYLES), ("facial_hair", FACIAL_HAIR), ("glasses", GLASSES),
                               ("body_type", BODY_TYPES), ("height", HEIGHTS), ("top_style", TOP_STYLES),
                               ("eye_shape", EYE_SHAPES), ("eye_spacing", EYE_SPACING), ("brow_thickness", BROWS),
                               ("nose_mark", NOSES)):
            _enum(errors, cid, field, d.get(field), allowed)
        for field in ("top_token", "detail_token", "bottom_token"):
            _enum(errors, cid, field, d.get(field), list(palette))
        if not HEX.match(str(d.get("hair_color", ""))):
            errors.append(f"{cid}: hair_color '{d.get('hair_color')}' must look like #RRGGBB.")
        poses = [p for p in (d.get("signature_poses") or []) if str(p).strip()]
        if len(poses) < 3:
            errors.append(f"{cid}: give at least 3 signature_poses.")
        traits = [x for x in (d.get("personality_traits") or []) if str(x).strip()]
        if not traits:
            errors.append(f"{cid}: give at least one personality trait.")
        if len(errors) > before:
            continue

        skin = tones[d["skin_tone_id"]]
        hair = d["hair_color"].upper()
        if d["hair_style"] != "bald" and abs(renderer.luminance(hair) - renderer.luminance(skin)) < 0.12:
            warnings.append(f"{cid}: hair and skin colors are very close; the hair shape may not read clearly.")
        if d["top_token"] == d["bottom_token"]:
            warnings.append(f"{cid}: top and bottom use the same palette color.")
        clothing_hex = {"top": palette[d["top_token"]], "detail": palette[d["detail_token"]], "bottom": palette[d["bottom_token"]]}
        spec = {
            "name": c["name"], "role": c["role"], "age_group": c["age_group"], "style_version": tokens["style_version"],
            "skin_hex": skin, "hair_color": hair, "hair_style": d["hair_style"], "facial_hair": d["facial_hair"],
            "glasses": d["glasses"], "body_type": d["body_type"], "height": d["height"], "top_style": d["top_style"],
            "clothing_hex": clothing_hex,
            "face": {"eye_shape": d["eye_shape"], "eye_spacing": d["eye_spacing"], "brow_thickness": d["brow_thickness"],
                     "nose_mark": d["nose_mark"]},
        }
        records.append({"cid": cid, "design": d, "spec": spec, "traits": traits, "poses": poses})

    # cast-level rules from the style guide
    if len(records) == len(cast) and len(records) >= 2:
        if len({r["design"]["skin_tone_id"] for r in records}) == 1:
            errors.append("All characters share one skin tone; the cast must show a range of tones.")
        seen = {}
        for r in records:
            key = (r["design"]["hair_style"], r["design"]["top_token"])
            if key in seen:
                errors.append(f"{seen[key]} and {r['cid']} share hair_style '{key[0]}' and top color '{key[1]}'; "
                              "each character must be recognizable by silhouette alone.")
            seen[key] = r["cid"]
    if errors:
        raise DesignInvalid(errors)

    appearances = {}
    for s in outline["scenes"]:
        for cid in s["characters"]:
            a = appearances.setdefault(cid, {"scene_ids": [], "seconds": 0.0})
            a["scene_ids"].append(s["scene_id"])
            a["seconds"] += s["end_seconds"] - s["start_seconds"]

    out = []
    for r in records:
        d, spec, cid = r["design"], r["spec"], r["cid"]
        rec = copy.deepcopy(template)
        rec.update({
            "character_id": cid, "name": spec["name"], "role": spec["role"], "age_group": spec["age_group"],
            "style_version": tokens["style_version"], "version": version, "generated_at": _now(),
            "personality_traits": r["traits"], "posture_and_gestures": d["posture_and_gestures"],
            "design_rationale": d["design_rationale"], "expression_notes": d["expression_notes"],
            "signature_poses": r["poses"],
        })
        rec["design"].update({
            "silhouette": f"{d['hair_style'].replace('_', ' ')} hair, {d['top_style']} in {d['top_token']}, {d['body_type']} build, {d['height']}",
            "face_geometry": f"{d['eye_shape']} eyes, {d['eye_spacing']} set, {d['brow_thickness']} brows, nose mark: {d['nose_mark']}",
            "hair": f"{d['hair_style']}, {spec['hair_color']}",
            "palette": sorted({spec["skin_hex"], spec["hair_color"], *spec["clothing_hex"].values()}),
            "outfit": d["outfit_description"],
            "accessories": [] if d["glasses"] == "none" else [f"{d['glasses']} glasses"],
            "skin_tone": d["skin_tone_id"], "body_type": d["body_type"], "age_group": spec["age_group"],
        })
        rec["design"]["face_lock"] = {"eye_shape": d["eye_shape"], "eye_spacing": d["eye_spacing"],
                                      "brow_thickness": d["brow_thickness"], "nose_mark": d["nose_mark"]}
        rec["render_spec"] = spec
        rec["references"]["front"] = f"characters/{cid}.svg"
        rec["negative_constraints"] = list(dict.fromkeys(d.get("avoid") or [])) + [
            "no outline strokes", "no gradients on skin", "do not change hair, outfit colors, glasses or face lock between scenes"]
        rec["asset_checklist"] = [
            {"asset": "front reference + expression sheet + mouth set", "status": "generated", "path": f"characters/{cid}.svg"},
            {"asset": "side reference", "status": "required"}, {"asset": "three-quarter reference", "status": "required"},
            {"asset": "back reference", "status": "required"}, {"asset": "pose sheet", "status": "required"},
            {"asset": "separated rig layers for animation", "status": "required"},
        ]
        mark_turnaround(rec)
        rec["generation_prompt"] = (
            f"Flat vector 2.5D educational cartoon character, front view, no outlines, flat fills, one soft shade per surface. "
            f"{spec['name']}, {spec['role']}, {spec['age_group']}. {rec['design']['silhouette']}. {rec['design']['face_geometry']}. "
            f"Skin {spec['skin_hex']}, hair {spec['hair_color']}, outfit: {d['outfit_description']}. "
            f"Clean plain background. Must not change: {'; '.join(rec['negative_constraints'])}.")
        a = appearances.get(cid, {"scene_ids": [], "seconds": 0.0})
        rec["appearances"] = {"scene_ids": a["scene_ids"], "seconds": round(a["seconds"], 3)}
        rec["identity_lock"] = True
        rec["approval_status"] = "pending"
        out.append(rec)

    bible = {
        "version": version, "style_version": tokens["style_version"], "generated_at": _now(), "model": config.CLAUDE_MODEL,
        "characters": [{"character_id": r["character_id"], "name": r["name"], "role": r["role"], "skin_tone": r["design"]["skin_tone"],
                        "silhouette": r["design"]["silhouette"], "sheet": r["references"]["front"], "turnaround": turnaround_path(r["character_id"]),
                        "record": f"characters/{r['character_id']}.json",
                        "approval_status": "pending"} for r in out],
        "palette_used": sorted({h for r in out for h in r["design"]["palette"]}),
        "warnings": warnings, "approval_status": "pending",
    }
    return out, bible


# ---------------------------------------------------------------- pipeline
def _write(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data if isinstance(data, str) else json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _rotate(folder: Path, version: int) -> None:
    """Move the previous cast into characters/_history/v<N-1>/ before writing the new one."""
    current = [p for p in folder.iterdir()
               if p.is_file() and (p.name == "character-bible.json" or re.fullmatch(r"CHAR_\d{3,}(\.turnaround)?\.(json|svg)", p.name))] if folder.exists() else []
    if not current:
        return
    hist = folder / "_history" / f"v{version - 1}"
    hist.mkdir(parents=True, exist_ok=True)
    for p in current:
        shutil.move(str(p), str(hist / p.name))


def run_character_generation(project_id: str, feedback: str | None = None) -> None:
    """Background job. Always ends in `characters_ready` or `characters_blocked`."""
    try:
        update_project(project_id, status="characters_generating", blocked_reason=None, blocked_detail=None,
                       approvals={"characters": "pending"})
        project = get_project(project_id)
        root = config.PROJECTS_DIR / project_id
        outline_path = root / "script" / "scene-outline.json"
        if not outline_path.exists():
            raise CharacterBlocked("script_missing", "The approved scene outline was not found.")
        outline = json.loads(outline_path.read_text(encoding="utf-8"))
        if not outline.get("characters"):
            raise CharacterBlocked("no_characters", "The approved script defines no characters.")
        tokens = load_tokens()
        if len(tokens.get("skin_tones", [])) < 6:
            raise CharacterBlocked("style_tokens_incomplete", "templates/style-tokens.json must define the six skin tones.")
        template = json.loads((config.TEMPLATES_DIR / "character-template.json").read_text(encoding="utf-8"))

        folder = root / "characters"
        previous = None
        if feedback and (folder / "character-bible.json").exists():
            previous = [json.loads((folder / f"{c['character_id']}.json").read_text(encoding="utf-8")).get("render_spec")
                        | {"character_id": c["character_id"]} for c in json.loads((folder / "character-bible.json").read_text(encoding="utf-8"))["characters"]]
        tool = design_tool(tokens)
        system = build_system_prompt(DESIGNER_PROMPT, "script_approved")
        user = build_user_prompt(outline, tokens, feedback, previous)

        if not config.ANTHROPIC_API_KEY:
            folder.mkdir(parents=True, exist_ok=True)
            _write(folder / "handoff.json", {
                "purpose": "Provider-neutral handoff: run with any capable LLM that supports tool/JSON output.",
                "system_prompt": system, "user_prompt": user, "output_schema": tool["input_schema"]})
            raise CharacterBlocked("claude_api_missing", "Set ANTHROPIC_API_KEY in backend/.env. A provider-neutral prompt package was saved to characters/handoff.json.")

        version = project.get("characters_version", 0) + 1
        errors, records, bible = [], None, None
        for attempt in range(MAX_ATTEMPTS):
            prompt = user if attempt == 0 else (
                user + "\n\nYour previous answer was rejected for these problems. Return the full corrected set of designs:\n- "
                + "\n- ".join(errors[:12]))
            raw = _call_claude(system, prompt, tool)
            try:
                records, bible = assemble(raw, outline, tokens, version, template)
                break
            except DesignInvalid as exc:
                errors = exc.errors
        if records is None:
            raise CharacterBlocked("invalid_designs", " | ".join(errors[:6]))

        sheets, turnarounds = {}, {}
        for rec in records:
            svg = renderer.model_sheet(rec["render_spec"], tokens["palette"])
            try:
                ET.fromstring(svg)
            except ET.ParseError as exc:
                raise CharacterBlocked("render_failed", f"{rec['character_id']}: the model sheet is not valid SVG ({exc}).")
            sheets[rec["character_id"]] = svg
            turnarounds[rec["character_id"]] = render_turnaround_svg(rec, tokens["palette"])

        folder.mkdir(parents=True, exist_ok=True)
        _rotate(folder, version)
        for rec in records:
            _write(folder / f"{rec['character_id']}.json", rec)
            _write(folder / f"{rec['character_id']}.svg", sheets[rec["character_id"]])
            _write(folder / f"{rec['character_id']}.turnaround.svg", turnarounds[rec["character_id"]])
        _write(folder / "character-bible.json", bible)
        (folder / "handoff.json").unlink(missing_ok=True)  # stale once a real design exists
        update_project(project_id, status="characters_ready", approvals={"characters": "pending"}, characters_version=version)

        def mutate(m):
            for a in m.setdefault("generated_assets", []):
                if a.get("type") in CHAR_ASSET_TYPES and a.get("status") in ("draft", "approved"):
                    a["status"] = "superseded"
            base = {"version": version, "status": "draft", "created_by_skill": "character-bible", "style_version": tokens["style_version"],
                    "created_at": bible["generated_at"]}
            m["generated_assets"].append({**base, "asset_id": f"CHARBIBLE_{version:03d}", "type": "character_bible",
                                          "path": "characters/character-bible.json", "provider": "claude", "model": config.CLAUDE_MODEL})
            for rec in records:
                cid = rec["character_id"]
                m["generated_assets"].append({**base, "asset_id": f"{cid}_SHEET_{version:03d}", "type": "character_sheet",
                                              "path": f"characters/{cid}.svg", "provider": "svg-renderer", "format": None})
                m["generated_assets"].append({**base, "asset_id": f"{cid}_TURN_{version:03d}", "type": "character_turnaround",
                                              "path": turnaround_path(cid), "provider": "svg-renderer", "format": "svg",
                                              "note": "procedural three-quarter, side and back reference views"})
                m["generated_assets"].append({**base, "asset_id": f"{cid}_REC_{version:03d}", "type": "character_record",
                                              "path": f"characters/{cid}.json", "provider": "claude", "model": config.CLAUDE_MODEL})
            m.setdefault("tool_provenance", []).append({"tool": "claude", "version": config.CLAUDE_MODEL, "invoked_by_skill": "character-bible",
                                                        "at": bible["generated_at"], "result": "success"})
            m["tool_provenance"].append({"tool": "svg-renderer", "version": "1.0", "invoked_by_skill": "character-bible",
                                         "at": bible["generated_at"], "result": "success"})
            m.setdefault("events", []).append({"at": bible["generated_at"], "event": "characters_created", "version": version,
                                               "revision": bool(feedback)})
        update_manifest(project_id, mutate)
    except CharacterBlocked as exc:
        _block(project_id, exc.reason, exc.detail)
    except Exception as exc:
        name = type(exc).__name__
        _block(project_id, "claude_api_key_invalid" if name == "AuthenticationError" else "provider_error", f"{name}: {str(exc)[:300]}")


def _block(project_id: str, reason: str, detail: str) -> None:
    update_project(project_id, status="characters_blocked", blocked_reason=reason, blocked_detail=detail or None)

    def mutate(m):
        m.setdefault("tool_provenance", []).append({"tool": "claude", "version": config.CLAUDE_MODEL, "invoked_by_skill": "character-bible",
                                                    "at": _now(), "result": "blocked", "reason": reason})
        m.setdefault("events", []).append({"at": _now(), "event": "characters_blocked", "reason": reason})
    update_manifest(project_id, mutate)


def approve_characters(project_id: str) -> dict:
    """Lock the approved designs: records, bible and manifest assets are marked approved."""
    now = _now()
    folder = config.PROJECTS_DIR / project_id / "characters"
    bible_path = folder / "character-bible.json"
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    for c in bible["characters"]:
        rec_path = folder / f"{c['character_id']}.json"
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
        rec["approval_status"], rec["approved_at"] = "approved", now
        _write(rec_path, rec)
        c["approval_status"] = "approved"
    bible["approval_status"], bible["approved_at"] = "approved", now
    _write(bible_path, bible)
    updated = update_project(project_id, status="characters_approved", approvals={"characters": "approved"})

    def mutate(m):
        for a in m.get("generated_assets", []):
            if a.get("type") in CHAR_ASSET_TYPES and a.get("status") == "draft":
                a["status"] = "approved"
        m.setdefault("approvals", []).append({"gate": "characters", "chapter_id": None, "status": "approved", "by": "user", "at": now, "notes": ""})
        m.setdefault("events", []).append({"at": now, "event": "characters_approved"})
    update_manifest(project_id, mutate)
    return updated


def render_turnarounds(project_id: str) -> dict:
    """Draw the turnaround views for an existing cast (for example one made before v1.7).

    Only reads the stored `render_spec`; names, designs, colors and the approval of the cast do not change.
    The new views are recorded as drafts in the manifest because nobody has looked at them yet.
    """
    folder = config.PROJECTS_DIR / project_id / "characters"
    bible_path = folder / "character-bible.json"
    if not bible_path.exists():
        raise CharacterBlocked("characters_missing", "There is no character bible yet.")
    palette = load_tokens()["palette"]
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    records, sheets = {}, {}
    for c in bible["characters"]:
        cid = c["character_id"]
        rec = json.loads((folder / f"{cid}.json").read_text(encoding="utf-8"))
        if not rec.get("render_spec"):
            raise CharacterBlocked("render_spec_missing", f"{cid} has no render_spec, so its views cannot be drawn.")
        records[cid] = rec
        sheets[cid] = render_turnaround_svg(rec, palette)   # render everything before writing anything
    version = bible.get("version", 1)
    now = _now()
    for c in bible["characters"]:
        cid = c["character_id"]
        _write(folder / f"{cid}.turnaround.svg", sheets[cid])
        mark_turnaround(records[cid])
        _write(folder / f"{cid}.json", records[cid])
        c["turnaround"] = turnaround_path(cid)
    _write(bible_path, bible)

    def mutate(m):
        assets = m.setdefault("generated_assets", [])
        for cid in records:
            for a in assets:
                if a.get("type") == "character_turnaround" and a.get("path") == turnaround_path(cid) and a.get("status") in ("draft", "approved"):
                    a["status"] = "superseded"
            assets.append({"asset_id": f"{cid}_TURN_{version:03d}", "type": "character_turnaround", "version": version, "status": "draft",
                           "created_by_skill": "character-bible", "style_version": bible.get("style_version"), "created_at": now,
                           "path": turnaround_path(cid), "provider": "svg-renderer", "format": "svg",
                           "note": "procedural three-quarter, side and back reference views; added after the cast was designed"})
        m.setdefault("tool_provenance", []).append({"tool": "svg-renderer", "version": "1.1", "invoked_by_skill": "character-bible",
                                                    "at": now, "result": "success"})
        m.setdefault("events", []).append({"at": now, "event": "turnarounds_rendered", "characters": list(records)})
    update_manifest(project_id, mutate)
    return {"project_id": project_id, "characters": list(records), "turnaround": {cid: turnaround_path(cid) for cid in records}}
