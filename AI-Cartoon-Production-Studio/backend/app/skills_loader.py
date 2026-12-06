"""Loads the Claude skills from the skills/ folder and builds the assistant's system prompt.

Progressive loading keeps the prompt focused:
- always: operating rules (CLAUDE.md) + style-guide
- by project status: the skills needed for the current production stage
- always: a short index (name + description) of every other skill
"""
from pathlib import Path
from .config import SKILLS_DIR

CORE_SKILLS = ("style-guide",)

# project status -> skills whose full instructions are loaded
STAGE_SKILLS = {
    "draft": ["topic-and-narration-writer", "audio-analyzer"],  # no audio yet: topic + narration text first
    "audio_uploaded": ["audio-analyzer"],
    "transcribing": ["audio-analyzer"],
    "transcription_blocked": ["audio-analyzer"],
    "transcript_ready": ["audio-analyzer"],  # awaiting the user's review of the transcript
    "transcript_approved": ["script-director"],
    "script_generating": ["script-director"],
    "script_blocked": ["script-director"],
    "script_ready": ["script-director"],  # awaiting the user's review of the script
    "script_approved": ["character-bible"],
    "characters_generating": ["character-bible"],
    "characters_blocked": ["character-bible"],
    "characters_ready": ["character-bible"],  # awaiting the user's review of the cast
    "characters_approved": ["storyboard-builder"],
    "storyboard_generating": ["storyboard-builder"],
    "storyboard_blocked": ["storyboard-builder"],
    "storyboard_ready": ["storyboard-builder"],  # awaiting the user's review of the storyboard
    "storyboard_approved": ["cartoon-image-generator", "visual-consistency-guard"],
    "assets_approved": ["animation-director"],
    "animation_approved": ["scene-compositor"],
    "composed": ["dual-format-exporter", "production-quality-check"],
    "exported": ["production-quality-check"],
}


def _parse(path: Path) -> dict | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    meta, body = {}, text
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) == 3:
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    key, value = line.split(":", 1)
                    meta[key.strip()] = value.strip()
            body = parts[2].strip()
    name = meta.get("name") or path.parent.name
    return {"name": name, "description": meta.get("description", ""), "body": body, "path": str(path)}


def list_skills() -> list[dict]:
    """Return every skill found under skills/<name>/SKILL.md (files are re-read on each call)."""
    if not SKILLS_DIR.exists():
        return []
    skills = []
    for path in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        parsed = _parse(path)
        if parsed:
            skills.append(parsed)
    return skills


def _operating_rules() -> str:
    path = SKILLS_DIR / "CLAUDE.md"
    return path.read_text(encoding="utf-8") if path.exists() else ""


def active_skill_names(status: str | None) -> list[str]:
    return list(CORE_SKILLS) + [s for s in STAGE_SKILLS.get(status or "draft", []) if s not in CORE_SKILLS]


def build_system_prompt(base_prompt: str, status: str | None = None) -> str:
    skills = {s["name"]: s for s in list_skills()}
    if not skills:
        return base_prompt  # skills folder missing: fall back to the base prompt only
    active = [n for n in active_skill_names(status) if n in skills]
    sections = [base_prompt.strip()]
    rules = _operating_rules()
    if rules:
        sections.append("# Operating rules\n" + rules.strip())
    for name in active:
        sections.append(f"# Skill: {name}\n" + skills[name]["body"])
    others = [s for n, s in skills.items() if n not in active]
    if others:
        index = "\n".join(f"- {s['name']}: {s['description']}" for s in others)
        sections.append(
            "# Other available skills (not loaded for this stage)\n"
            "Follow the workflow order; do not skip approval gates.\n" + index
        )
    return "\n\n".join(sections)
