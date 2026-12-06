import copy
import json

import pytest
from fastapi.testclient import TestClient

import conftest as cf
from app import config, storage, storyboard as sb, storyboard_layout as lay
from app.main import app

client = TestClient(app)
TOKENS = sb.load_tokens()
EXPR = sb.load_expressions()
CAST = {cid: {"name": n, "role": "friend", "age_group": "teen", "avoid": []} for cid, n in cf.CAST.items()}
SEGS = {i: {"id": i, "start": s, "end": e, "text": t} for i, s, e, t in cf.SEGMENTS}


def ch(chapter_id):
    return [s for s in cf.OUTLINE["scenes"] if s["chapter_id"] == chapter_id]


def assemble(raw, chapter_id="CH_01", start=1):
    return sb.assemble_chapter(raw, ch(chapter_id), SEGS, CAST, EXPR, TOKENS, start)


def errors_of(raw, chapter_id="CH_01"):
    with pytest.raises(sb.StoryboardInvalid) as exc:
        assemble(raw, chapter_id)
    return " | ".join(exc.value.errors)


# ------------------------------------------------------------------ frame plans
def test_every_shot_type_and_layout_fits_both_formats():
    count = 0
    for st, (lo, hi, _f, _c) in lay.SHOT_RULES.items():
        for n in range(lo, hi + 1):
            for layout in lay.allowed_layouts(st, n):
                for fmt in ("16:9", "9:16"):
                    plan = lay.frame_plan(st, layout, n, fmt)
                    assert len(plan) == n
                    assert lay.check_plan(plan, fmt, st) == [], (st, layout, n, fmt)
                    count += 1
    assert count == 34


def test_portrait_is_composed_separately_not_cropped():
    land = lay.frame_plan("wide_single_front", "center", 1, "16:9")[0]
    port = lay.frame_plan("wide_single_front", "center", 1, "9:16")[0]
    assert land["scale"] != port["scale"] and land["top"] != port["top"]


@pytest.mark.parametrize("st,layout,n", [("wide_group_front", "triangle", 4), ("medium_two_front", "left", 2),
                                         ("medium_single_front", "balanced", 1), ("wide_group_front", "lineup", 2)])
def test_plan_rejects_undrawable_combinations(st, layout, n):
    with pytest.raises(ValueError):
        lay.frame_plan(st, layout, n, "16:9")


# ------------------------------------------------------------------ assembly (valid)
def test_valid_chapter_is_assembled_with_code_owned_fields():
    shots, warnings = assemble(cf.good_answer("CH_01"))
    assert [s["shot_id"] for s in shots] == ["SHOT_001", "SHOT_002"]
    s = shots[0]
    assert (s["start_seconds"], s["end_seconds"]) == (0.0, 7.0)
    assert s["narration"] == "Meet Maya, Leo and Sam. They are friends who talk a lot."
    assert s["camera"]["angle"] == "eye_level_front" and all(c["pose"] == "standing_front" for c in s["characters"])
    assert set(s["frame"]) == {"16:9", "9:16"} and len(s["frame"]["9:16"]["characters"]) == 3
    assert s["frame"]["16:9"]["characters"][0]["x"] != s["frame"]["9:16"]["characters"][0]["x"]
    assert "x=" in s["composition"]["portrait"]
    assert warnings == []


def test_card_chapter_roles_text_and_background():
    shots, warnings = assemble(cf.good_answer("CH_02"), "CH_02", start=3)
    card, a, b = shots
    assert card["shot_type"] == "card_full" and card["background_id"] == "plain_canvas" and card["on_screen_text"] == ["Listen first"]
    assert card["frame"]["16:9"]["characters"] == [] and card["layout"] is None
    assert [c["role"] for c in a["characters"]] == ["speaking", "listening"]
    assert a["on_screen_text"] == [] and (a["start_seconds"], a["end_seconds"]) == (18.0, 24.0)
    assert any("over 8s" not in w for w in warnings) or warnings == []


def test_long_shot_and_repeats_warn_without_blocking():
    raw = cf.good_answer("CH_02")
    raw["shots"][1:] = [cf.shot("SCENE_004", "SEG_005", "SEG_006", "medium_two_front", "balanced",
                                (("CHAR_001", "neutral"), ("CHAR_002", "neutral")), background_id="cafe")]
    _shots, warnings = assemble(raw, "CH_02")
    assert any("12s" in w for w in warnings)


# ------------------------------------------------------------------ assembly (rejections)
def mutate(chapter, index, **changes):
    raw = copy.deepcopy(cf.good_answer(chapter))
    raw["shots"][index].update(changes)
    return raw


@pytest.mark.parametrize("text", ["Leo turns around and leaves", "side view of Maya", "Maya walks in from the right",
                                  "a three-quarter view of Sam", "Sam is sitting at a table", "over-the-shoulder look",
                                  "the camera orbits the group", "a low-angle shot of Leo"])
def test_unsupported_views_and_poses_are_rejected(text):
    assert "no artwork" in errors_of(mutate("CH_01", 1, action=text))


def test_unsupported_words_are_allowed_inside_adaptation_note():
    shots, _ = assemble(mutate("CH_01", 1, adaptation_note="Replaced 'walks in from the right' with a placed character."))
    assert shots[1]["adaptation_note"].startswith("Replaced")


@pytest.mark.parametrize("changes,expect", [
    ({"shot_type": "side_single"}, "shot_type 'side_single' is invalid"),
    ({"purpose": "chitchat"}, "purpose 'chitchat' is invalid"),
    ({"characters": [{"character_id": "CHAR_009", "expression": "sad"}]}, "not in the cast"),
    ({"characters": [{"character_id": "CHAR_002", "expression": "sad"}]}, "not in SCENE_002"),
    ({"characters": [{"character_id": "CHAR_001", "expression": "furious"}]}, "expression 'furious' for CHAR_001 is invalid"),
    ({"layout": "balanced"}, "layout 'balanced' is not valid"),
    ({"background_id": "moon"}, "background_id 'moon' is invalid"),
    ({"camera_movement": "orbit"}, "camera_movement 'orbit' is invalid"),
    ({"shot_type": "card_full", "layout": "none", "characters": []}, "use a character shot"),
    ({"speaker": "CHAR_003"}, "speaker CHAR_003 is not visible"),
    ({"action": ""}, "action is empty"),
    ({"props": ["a", "b", "c"]}, "at most 2 props"),
    ({"props": ["a very long prop name here"]}, "longer than 4 words"),
    ({"characters": [{"character_id": "CHAR_001", "expression": "sad"}] * 2, "shot_type": "medium_two_front", "layout": "balanced"}, "appears twice"),
])
def test_invalid_shots_are_rejected_with_a_reason(changes, expect):
    assert expect in errors_of(mutate("CH_01", 1, **changes))


def test_character_shot_on_a_card_scene_and_wrong_counts():
    raw = mutate("CH_02", 0, shot_type="medium_single_front", layout="center", characters=[{"character_id": "CHAR_001", "expression": "happy"}])
    assert "use card_full" in errors_of(raw, "CH_02")
    raw = mutate("CH_01", 0, shot_type="wide_group_front", layout="triangle",
                 characters=[{"character_id": "CHAR_001", "expression": "happy"}, {"character_id": "CHAR_002", "expression": "happy"}])
    assert "needs 3-4 character(s) but has 2" in errors_of(raw)


def test_segment_coverage_is_enforced():
    raw = copy.deepcopy(cf.good_answer("CH_01"))
    raw["shots"][0]["last_segment"] = "SEG_001"  # leaves SEG_002 uncovered
    assert "must start at SEG_002" in errors_of(raw)
    raw = copy.deepcopy(cf.good_answer("CH_01"))
    raw["shots"].pop()
    assert "not covered by any shot" in errors_of(raw)
    raw = copy.deepcopy(cf.good_answer("CH_01"))
    raw["shots"][1]["first_segment"] = raw["shots"][1]["last_segment"] = "SEG_004"  # belongs to another chapter
    assert "must both belong to SCENE_002" in errors_of(raw)
    assert "No shots were returned" in errors_of({"shots": []})


# ------------------------------------------------------------------ pipeline
def run(pid, answers, feedback=None, key="test-key"):
    calls = []
    config.ANTHROPIC_API_KEY = key

    def fake(system, user, tool):
        calls.append(user)
        value = answers(len(calls), user)
        if isinstance(value, Exception):
            raise value
        return value
    sb._call_claude, orig = fake, sb._call_claude
    try:
        sb.run_storyboard_generation(pid, feedback)
    finally:
        sb._call_claude = orig
        config.ANTHROPIC_API_KEY = ""
    return calls


def by_chapter(user):
    return cf.good_answer("CH_02" if "Chapter CH_02" in user else "CH_01")


def test_full_run_writes_storyboard_and_manifest(pid):
    calls = run(pid, lambda n, u: by_chapter(u))
    project = storage.get_project(pid)
    assert project["status"] == "storyboard_ready" and project["storyboard_version"] == 1
    assert len(calls) == 2 and "FRONT view" in calls[0] and "SCENE_004" in calls[1]
    board = json.loads((config.PROJECTS_DIR / pid / "storyboard" / "storyboard.json").read_text())
    assert board["view_constraint"] == "front_only" and len(board["shots"]) == 5
    assert [s["shot_id"] for s in board["shots"]] == [f"SHOT_{i:03d}" for i in range(1, 6)]
    assert board["asset_requests"]["backgrounds"] == ["cafe", "school"] and board["asset_requests"]["props"] == ["notebook"]
    assert board["asset_requests"]["cards"][0]["on_screen_text"] == ["Listen first"]
    assert [c["shot_ids"] for c in board["chapters"]] == [["SHOT_001", "SHOT_002"], ["SHOT_003", "SHOT_004", "SHOT_005"]]
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text())
    assert any(a["type"] == "storyboard" and a["status"] == "draft" for a in manifest["generated_assets"])


def test_one_repair_attempt_then_success(pid):
    def answers(n, user):
        if n == 1:
            return mutate("CH_01", 1, action="Maya walks away")
        if n == 2:
            assert "rejected for these problems" in user and "no artwork" in user
        return by_chapter(user)
    calls = run(pid, answers)
    assert storage.get_project(pid)["status"] == "storyboard_ready" and len(calls) == 3


def test_blocked_after_two_invalid_answers_names_the_chapter(pid):
    run(pid, lambda n, u: mutate("CH_01", 1, action="side view of Maya"))
    p = storage.get_project(pid)
    assert p["status"] == "storyboard_blocked" and p["blocked_reason"] == "invalid_storyboard" and p["blocked_detail"].startswith("CH_01:")
    assert not (config.PROJECTS_DIR / pid / "storyboard" / "storyboard.json").exists()


def test_no_api_key_writes_handoff_for_every_chapter(pid):
    run(pid, lambda n, u: None, key="")
    p = storage.get_project(pid)
    assert p["status"] == "storyboard_blocked" and p["blocked_reason"] == "claude_api_missing"
    hand = json.loads((config.PROJECTS_DIR / pid / "storyboard" / "handoff.json").read_text())
    assert [c["chapter_id"] for c in hand["chapters"]] == ["CH_01", "CH_02"] and "FRONT view" in hand["chapters"][0]["user_prompt"]


def test_provider_errors_block_instead_of_pretending(pid):
    run(pid, lambda n, u: RuntimeError("network down"))
    p = storage.get_project(pid)
    assert p["status"] == "storyboard_blocked" and p["blocked_reason"] == "provider_error"


def test_unapproved_cast_blocks(pid):
    bible = config.PROJECTS_DIR / pid / "characters" / "character-bible.json"
    data = json.loads(bible.read_text()); data["approval_status"] = "pending"; bible.write_text(json.dumps(data))
    run(pid, lambda n, u: by_chapter(u))
    assert storage.get_project(pid)["blocked_reason"] == "characters_not_approved"


def test_revision_keeps_the_previous_version_and_sends_it_back(pid):
    run(pid, lambda n, u: by_chapter(u))
    calls = run(pid, lambda n, u: by_chapter(u), feedback="More close-ups of Maya.")
    assert "REVISION" in calls[0] and "More close-ups of Maya." in calls[0] and '"shot_type"' in calls[0]
    folder = config.PROJECTS_DIR / pid / "storyboard"
    assert (folder / "storyboard.v1.json").exists() and storage.get_project(pid)["storyboard_version"] == 2
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text())
    assert [a["status"] for a in manifest["generated_assets"] if a["type"] == "storyboard"] == ["superseded", "draft"]


def test_approve_locks_shots_and_unlocks_next_stage(pid):
    run(pid, lambda n, u: by_chapter(u))
    r = client.post(f"/api/projects/{pid}/storyboard/approve")
    assert r.status_code == 200 and r.json()["status"] == "storyboard_approved" and r.json()["approvals"]["storyboard"] == "approved"
    board = client.get(f"/api/projects/{pid}/storyboard").json()
    assert board["approval_status"] == "approved" and {s["approval_status"] for s in board["shots"]} == {"approved"}
    assert client.post(f"/api/projects/{pid}/storyboard/approve").status_code == 409


# ------------------------------------------------------------------ API guards
def test_generate_requires_a_locked_cast():
    pid = cf.write_project(approved_cast=False)
    r = client.post(f"/api/projects/{pid}/storyboard/generate")
    assert r.status_code == 409 and "cast" in r.json()["detail"]


def test_generate_endpoint_starts_background_job(pid):
    r = client.post(f"/api/projects/{pid}/storyboard/generate", json={"feedback": None})
    assert r.status_code == 202
    # no API key in the test environment: the job must end blocked, never stuck in 'generating'
    p = storage.get_project(pid)
    assert p["status"] == "storyboard_blocked" and p["blocked_reason"] == "claude_api_missing"
    assert client.post(f"/api/projects/{pid}/storyboard/approve").status_code == 409
    assert client.get("/api/projects/ep-nope/storyboard").status_code == 404
    assert client.get(f"/api/projects/{pid}/storyboard").status_code == 404


def test_an_invalid_shot_does_not_also_report_its_scene_as_missing():
    msg = errors_of(mutate("CH_01", 1, action="side view of Maya"))
    assert "has no shot" not in msg


def test_storyboard_skill_is_loaded_for_the_stage_statuses():
    from app.skills_loader import build_system_prompt
    for status in ("characters_approved", "storyboard_generating", "storyboard_blocked", "storyboard_ready"):
        text = build_system_prompt("base", status)
        assert "Front-view-only constraint" in text and "# Skill: style-guide" in text, status
    assert "Front-view-only constraint" not in build_system_prompt("base", "storyboard_approved")


def test_prompt_states_the_hard_constraint_and_lists_the_chapter_only():
    prompt = sb.build_user_prompt(cf.OUTLINE["chapters"][1], ch("CH_02"), CAST, SEGS, EXPR, None, None)
    assert "only the FRONT view" in prompt and "SCENE_003" in prompt and "SCENE_001" not in prompt
    assert "card_full" in prompt and "triangle only with exactly 3" in prompt
