import json
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="studio-test-")
os.environ["STUDIO_STORAGE"] = _tmp
os.environ["ANTHROPIC_API_KEY"] = ""
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from app import config, storage  # noqa: E402

SEGMENTS = [
    ("SEG_001", 0.0, 3.5, "Meet Maya, Leo and Sam."), ("SEG_002", 3.5, 7.0, "They are friends who talk a lot."),
    ("SEG_003", 7.0, 12.0, "Sometimes Maya feels unheard."), ("SEG_004", 12.0, 18.0, "Remember: listen first."),
    ("SEG_005", 18.0, 24.0, "Leo asks a question."), ("SEG_006", 24.0, 30.0, "Maya answers calmly."),
]
CAST = {"CHAR_001": "Maya", "CHAR_002": "Leo", "CHAR_003": "Sam"}


def _scene(n, chapter, beat, chars, segs, **kw):
    first, last = SEGMENTS[segs[0] - 1], SEGMENTS[segs[-1] - 1]
    return {"scene_id": f"SCENE_{n:03d}", "chapter_id": chapter, "start_seconds": first[1], "end_seconds": last[2],
            "timing": "from_transcript", "pause_after_seconds": 0, "beat_type": beat, "characters": chars,
            "transcript_segment_ids": [SEGMENTS[i - 1][0] for i in range(segs[0], segs[-1] + 1)],
            "purpose": kw.get("purpose", "p"), "action": kw.get("action", "they talk"), "emotion": "calm",
            "visual_metaphor": "", "transition": "cut", "on_screen_text": kw.get("text", []),
            "environment": {"location": kw.get("location", "school hallway")}, "notes": "", "approval_status": "approved"}


OUTLINE = {
    "version": 1, "style_version": "1.0", "episode": {"title": "Listening", "central_idea": "listen", "audience": "teens", "tone": "warm"},
    "characters": [{"character_id": k, "name": v, "role": "friend", "age_group": "teen", "personality": "calm", "visual_notes": ""}
                   for k, v in CAST.items()],
    "chapters": [{"chapter_id": "CH_01", "title": "Meet", "purpose": "intro"}, {"chapter_id": "CH_02", "title": "Listen", "purpose": "tip"}],
    "scenes": [
        _scene(1, "CH_01", "character", ["CHAR_001", "CHAR_002", "CHAR_003"], (1, 2)),
        _scene(2, "CH_01", "closeup", ["CHAR_001"], (3, 3)),
        _scene(3, "CH_02", "infographic", [], (4, 4), text=["Listen first"]),
        _scene(4, "CH_02", "character", ["CHAR_001", "CHAR_002"], (5, 6), location="cafe"),
    ],
}


def write_project(approved_cast=True, approved_script=True):
    p = storage.create_project("Test episode", "a.mp3")
    pid = p["project_id"]
    root = config.PROJECTS_DIR / pid
    (root / "script").mkdir(exist_ok=True)
    (root / "script" / "scene-outline.json").write_text(json.dumps(OUTLINE))
    (root / "transcript" / "transcript.json").write_text(json.dumps({
        "language": "en", "duration_seconds": 30,
        "segments": [{"id": i, "start": s, "end": e, "text": t} for i, s, e, t in SEGMENTS]}))
    status = "script_approved"
    approvals = {"script": "approved" if approved_script else "pending"}
    if approved_cast:
        status = "characters_approved"
        approvals["characters"] = "approved"
        (root / "characters").mkdir(exist_ok=True)
        rows = []
        for cid, name in CAST.items():
            rec = {"character_id": cid, "name": name, "role": "friend", "age_group": "teen", "approval_status": "approved",
                   "negative_constraints": ["no outline strokes", "never remove glasses"]}
            (root / "characters" / f"{cid}.json").write_text(json.dumps(rec))
            rows.append({"character_id": cid, "name": name})
        (root / "characters" / "character-bible.json").write_text(json.dumps(
            {"version": 1, "characters": rows, "approval_status": "approved"}))
    storage.update_project(pid, status=status, approvals=approvals, script_version=1, characters_version=1)
    return pid


@pytest.fixture
def pid():
    return write_project()


# a valid answer for each chapter -----------------------------------------------------
def shot(scene, first, last, st="medium_single_front", layout="center", chars=(("CHAR_001", "neutral"),), **kw):
    d = {"scene_id": scene, "first_segment": first, "last_segment": last, "shot_type": st, "purpose": "setup",
         "layout": layout, "characters": [{"character_id": c, "expression": e} for c, e in chars],
         "background_id": "school", "camera_movement": "static", "lighting": "neutral_soft",
         "environment_motion": "none", "action": "Maya looks at the viewer with a calm face."}
    d.update(kw)
    return d


def good_answer(chapter):
    if chapter == "CH_01":
        return {"shots": [
            shot("SCENE_001", "SEG_001", "SEG_002", "wide_group_front", "triangle",
                 (("CHAR_001", "happy"), ("CHAR_002", "neutral"), ("CHAR_003", "confident"))),
            shot("SCENE_002", "SEG_003", "SEG_003", "close_single_front", "center", (("CHAR_001", "sad"),), purpose="emphasis"),
        ]}
    return {"shots": [
        shot("SCENE_003", "SEG_004", "SEG_004", "card_full", "none", (), background_id="plain_canvas"),
        shot("SCENE_004", "SEG_005", "SEG_005", "medium_two_front", "balanced", (("CHAR_002", "speaking"), ("CHAR_001", "listening")),
             speaker="CHAR_002", props=["notebook"], background_id="cafe"),
        shot("SCENE_004", "SEG_006", "SEG_006", "medium_two_front", "offset_right", (("CHAR_001", "confident"), ("CHAR_002", "relieved")),
             speaker="CHAR_001", background_id="cafe", lighting="warm_soft"),
    ]}
