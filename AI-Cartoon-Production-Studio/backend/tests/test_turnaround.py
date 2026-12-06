import hashlib
import itertools
import json
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

import conftest as cf
from app import character_renderer as cr, characters as ch, config, storage, turnaround_renderer as ta
from app.main import app

client = TestClient(app)
TOKENS = ch.load_tokens()
PAL = TOKENS["palette"]
TONES = {t["id"]: t["hex"] for t in TOKENS["skin_tones"]}


def make_spec(name="Maya", skin="tone_3", hair_style="short", hair="#3A2A20", facial="none", glasses="none", body="average",
              height="average", top_style="tshirt", top="calm_blue", detail="soft_gold", bottom="deep_indigo",
              eye_shape="dot", spacing="medium", brow="medium", nose="tick"):
    return {"name": name, "role": "friend", "age_group": "teen", "style_version": "1.0", "skin_hex": TONES[skin], "hair_color": hair,
            "hair_style": hair_style, "facial_hair": facial, "glasses": glasses, "body_type": body, "height": height,
            "top_style": top_style, "clothing_hex": {"top": PAL[top], "detail": PAL[detail], "bottom": PAL[bottom]},
            "face": {"eye_shape": eye_shape, "eye_spacing": spacing, "brow_thickness": brow, "nose_mark": nose}}


SAMPLE = [
    make_spec("Maya", "tone_2", "long", "#2B2438", glasses="round", top_style="hoodie", top="warm_coral", detail="canvas", body="slim", nose="curve"),
    make_spec("Leo", "tone_5", "curly", "#1E1A22", facial="beard", top_style="vest", top="deep_indigo", detail="calm_blue", body="broad", height="tall",
              eye_shape="oval", spacing="wide", brow="thick", nose="dot"),
    make_spec("Sam", "tone_1", "side_part", "#A8642F", glasses="square", top_style="shirt", top="soft_gold", detail="canvas", bottom="ink",
              height="short", spacing="close", brow="thin", nose="none"),
    make_spec("Nia", "tone_6", "bun", "#1A1418", top_style="tshirt", top="calm_blue", detail="warm_coral"),
    make_spec("Bo", "tone_4", "bald", "#2B2438", facial="mustache", top_style="shirt", top="warm_coral", detail="soft_gold", body="broad"),
]

# sha256 of the v1.6 front-view model sheet for SAMPLE: the turnaround work must not change the approved front artwork
FRONT_SHEET_HASHES = {
    "Maya": "c133d2171eb6dd7f938838e2ae2eaf58c9940f050221859ed97277587c38530f",
    "Leo": "f309f9fcc7b453576b0baeccdec3c4cea9e0c1b5590987f2f99767c6749c8a6e",
    "Sam": "cf90d6f58c862c0d72b8c585fd236c34576668c891274fe0c716ab6cb2ed9d76",
    "Nia": "6f4c20d3571dee08c48d57663cb5f82c40d5a3d5cc241aecfd7a9a39ca3c1311",
    "Bo": "9b09bf9d4a737ee0b17fafe31273b3b861b5d38c6a75b0aa4082b660dfa81e65",
}


# ------------------------------------------------------------------ renderer
@pytest.mark.parametrize("spec", SAMPLE, ids=[s["name"] for s in SAMPLE])
def test_front_model_sheet_is_unchanged(spec):
    assert hashlib.sha256(cr.model_sheet(spec, PAL).encode()).hexdigest() == FRONT_SHEET_HASHES[spec["name"]]


COMBOS = list(itertools.product(["short", "side_part", "curly", "long", "bun", "bald"],
                                ["tshirt", "shirt", "vest", "hoodie"], ["slim", "average", "broad"]))


@pytest.mark.parametrize("hair_style,top_style,body", COMBOS)
def test_every_option_combination_draws_valid_svg_in_every_view(hair_style, top_style, body):
    i = COMBOS.index((hair_style, top_style, body))
    spec = make_spec(hair_style=hair_style, top_style=top_style, body=body, skin=f"tone_{i % 6 + 1}",
                     facial=["none", "mustache", "beard"][i % 3], glasses=["none", "round", "square"][i % 3],
                     height=["short", "average", "tall"][i % 3], nose=["none", "tick", "curve", "dot"][i % 4],
                     eye_shape=["dot", "oval"][i % 2])
    for view in ta.VIEWS:
        ET.fromstring(f"<svg xmlns='http://www.w3.org/2000/svg'>{ta.figure_view(view, spec, PAL)}</svg>")
    sheet = ta.turnaround_sheet(spec, PAL)
    root = ET.fromstring(sheet)
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    assert {f"view_{v}" for v in ta.VIEWS} <= ids


@pytest.mark.parametrize("expr", cr.EXPRESSIONS)
def test_side_and_three_quarter_heads_draw_every_expression(expr):
    for spec in SAMPLE:
        for fn in (ta.head_side, ta.head_three_quarter):
            ET.fromstring(f"<svg xmlns='http://www.w3.org/2000/svg'>{fn(spec, PAL, expr)}</svg>")


@pytest.mark.parametrize("spec", SAMPLE, ids=[s["name"] for s in SAMPLE])
def test_identity_colors_are_the_same_in_all_views(spec):
    for view in ta.VIEWS:
        art = ta.figure_view(view, spec, PAL).upper()
        assert spec["skin_hex"].upper() in art, (view, "skin")
        assert spec["clothing_hex"]["top"].upper() in art, (view, "top")
        assert spec["clothing_hex"]["bottom"].upper() in art, (view, "bottom")
        if spec["hair_style"] != "bald":
            assert spec["hair_color"].upper() in art, (view, "hair")


@pytest.mark.parametrize("spec", SAMPLE, ids=[s["name"] for s in SAMPLE])
def test_front_view_is_the_locked_front_artwork_and_the_others_differ(spec):
    front = ta.figure_view("front", spec, PAL)
    assert cr.head(spec, "neutral", PAL) in front and cr.body(spec, PAL) in front
    drawings = {v: ta.figure_view(v, spec, PAL) for v in ta.VIEWS}
    assert len(set(drawings.values())) == 4


def test_glasses_beard_and_hair_stay_with_the_character_in_every_view():
    leo, sam = SAMPLE[1], SAMPLE[2]
    assert "<circle" in ta.head_side(SAMPLE[0], PAL)          # round glasses lens in profile
    assert "<rect" in ta.head_side(sam, PAL) and "<rect" in ta.head_three_quarter(sam, PAL)   # square lenses
    assert leo["hair_color"] in ta.head_back(leo, PAL)
    for fn in (ta.head_side, ta.head_three_quarter):
        assert leo["hair_color"] in fn(leo, PAL)               # beard keeps the hair color
    for spec in SAMPLE:                                        # nothing facial (strokes: glasses, brows, mouth) from behind
        assert "stroke" not in ta.head_back(spec, PAL)


def test_turnaround_uses_no_gradients_or_filters_and_is_deterministic():
    for spec in SAMPLE:
        a, b = ta.turnaround_sheet(spec, PAL), ta.turnaround_sheet(spec, PAL)
        assert a == b
        assert not any(w in a for w in ("Gradient", "<filter", "<image"))


def test_turnaround_sheet_scales_with_character_height():
    short, tall = make_spec(height="short"), make_spec(height="tall")
    assert ta.turnaround_sheet(short, PAL) != ta.turnaround_sheet(tall, PAL)


# ------------------------------------------------------------------ pipeline
def design(cid, **kw):
    d = {"character_id": cid, "skin_tone_id": "tone_2", "hair_style": "short", "hair_color": "#3A2A20", "facial_hair": "none",
         "glasses": "none", "body_type": "average", "height": "average", "top_style": "tshirt", "top_token": "calm_blue",
         "detail_token": "soft_gold", "bottom_token": "deep_indigo", "eye_shape": "dot", "eye_spacing": "medium",
         "brow_thickness": "medium", "nose_mark": "tick", "outfit_description": "everyday outfit", "personality_traits": ["calm"],
         "posture_and_gestures": "upright", "signature_poses": ["a", "b", "c"], "expression_notes": "brows",
         "design_rationale": "r", "avoid": []}
    d.update(kw)
    return d


CAST_DESIGNS = {"characters": [
    design("CHAR_001", skin_tone_id="tone_2", hair_style="long", hair_color="#2B2438", top_style="hoodie", top_token="warm_coral", glasses="round"),
    design("CHAR_002", skin_tone_id="tone_5", hair_style="curly", hair_color="#1E1A22", top_style="vest", top_token="deep_indigo", facial_hair="beard"),
    design("CHAR_003", skin_tone_id="tone_1", hair_style="side_part", hair_color="#A8642F", top_style="shirt", top_token="soft_gold", glasses="square"),
]}


def generate(pid, feedback=None):
    config.ANTHROPIC_API_KEY = "test-key"
    orig = ch._call_claude
    ch._call_claude = lambda system, user, tool: CAST_DESIGNS
    try:
        ch.run_character_generation(pid, feedback)
    finally:
        ch._call_claude = orig
        config.ANTHROPIC_API_KEY = ""


def folder_of(pid):
    return config.PROJECTS_DIR / pid / "characters"


def read_rec(pid, cid="CHAR_001"):
    return json.loads((folder_of(pid) / f"{cid}.json").read_text(encoding="utf-8"))


@pytest.fixture
def designed():
    pid = cf.write_project(approved_cast=False)
    generate(pid)
    assert storage.get_project(pid)["status"] == "characters_ready"
    return pid


def test_assemble_marks_the_views_generated_and_keeps_the_rest_required():
    template = json.loads((config.TEMPLATES_DIR / "character-template.json").read_text(encoding="utf-8"))
    records, bible = ch.assemble(CAST_DESIGNS, cf.OUTLINE, TOKENS, 1, template)
    for rec in records:
        cid = rec["character_id"]
        status = {a["asset"]: a for a in rec["asset_checklist"]}
        for name in ("side reference", "three-quarter reference", "back reference"):
            assert status[name]["status"] == "generated" and status[name]["kind"] == "procedural_svg"
            assert status[name]["path"].startswith(f"characters/{cid}.turnaround.svg#view_")
        assert status["pose sheet"]["status"] == "required"
        assert status["separated rig layers for animation"]["status"] == "required"
        assert rec["references"]["side"].endswith("#view_side") and rec["references"]["back"].endswith("#view_back")
        assert rec["references"]["three_quarter"].endswith("#view_three_quarter")
    assert all(c["turnaround"] == f"characters/{c['character_id']}.turnaround.svg" for c in bible["characters"])


def test_generation_writes_turnaround_files_and_manifest_assets(designed):
    pid = designed
    for cid in cf.CAST:
        svg = (folder_of(pid) / f"{cid}.turnaround.svg").read_text(encoding="utf-8")
        ET.fromstring(svg)
        assert all(f'id="view_{v}"' in svg for v in ta.VIEWS)
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text(encoding="utf-8"))
    turns = [a for a in manifest["generated_assets"] if a["type"] == "character_turnaround"]
    assert len(turns) == 3 and all(a["status"] == "draft" and a["provider"] == "svg-renderer" for a in turns)


def test_approval_covers_the_turnaround_assets(designed):
    pid = designed
    assert client.post(f"/api/projects/{pid}/characters/approve").status_code == 200
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text(encoding="utf-8"))
    turns = [a for a in manifest["generated_assets"] if a["type"] == "character_turnaround"]
    assert turns and all(a["status"] == "approved" for a in turns)


def test_revision_moves_the_old_turnaround_to_history(designed):
    pid = designed
    old_version = json.loads((folder_of(pid) / "character-bible.json").read_text(encoding="utf-8"))["version"]
    generate(pid, feedback="make Leo taller")
    assert (folder_of(pid) / "_history" / f"v{old_version}" / "CHAR_001.turnaround.svg").exists()
    assert (folder_of(pid) / "CHAR_001.turnaround.svg").exists()
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text(encoding="utf-8"))
    states = [a["status"] for a in manifest["generated_assets"] if a["type"] == "character_turnaround"]
    assert states.count("superseded") == 3 and states.count("draft") == 3


# ------------------------------------------------------------------ API
def test_turnaround_svg_endpoint(designed):
    pid = designed
    r = client.get(f"/api/projects/{pid}/characters/CHAR_001/turnaround.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert client.get(f"/api/projects/{pid}/characters/CHAR_9/turnaround.svg").status_code == 404
    assert client.get(f"/api/projects/{pid}/characters/CHAR_099/turnaround.svg").status_code == 404
    assert client.get("/api/projects/ep-nope/characters/CHAR_001/turnaround.svg").status_code == 404


def strip_to_v15(pid):
    """Make the cast look like one designed before the turnaround existed."""
    folder = folder_of(pid)
    bible_path = folder / "character-bible.json"
    bible = json.loads(bible_path.read_text(encoding="utf-8"))
    for c in bible["characters"]:
        (folder / f"{c['character_id']}.turnaround.svg").unlink()
        c.pop("turnaround")
        rec = read_rec(pid, c["character_id"])
        rec["references"].update({"side": None, "three_quarter": None, "back": None})
        for a in rec["asset_checklist"]:
            if a["asset"] in ch.TURNAROUND_ASSETS:
                a.clear(); a.update({"asset": "x", "status": "required"})
        (folder / f"{c['character_id']}.json").write_text(json.dumps(rec))
    bible_path.write_text(json.dumps(bible))


def test_backfill_draws_views_for_an_existing_locked_cast_without_touching_approvals(designed):
    pid = designed
    client.post(f"/api/projects/{pid}/characters/approve")
    strip_to_v15(pid)
    before = storage.get_project(pid)
    design_before = {cid: read_rec(pid, cid)["design"] for cid in cf.CAST}
    r = client.post(f"/api/projects/{pid}/characters/turnaround")
    assert r.status_code == 200 and sorted(r.json()["characters"]) == sorted(cf.CAST)
    after = storage.get_project(pid)
    assert after["status"] == before["status"] == "characters_approved"
    assert after["approvals"] == before["approvals"]
    for cid in cf.CAST:
        rec = read_rec(pid, cid)
        assert rec["design"] == design_before[cid] and rec["approval_status"] == "approved"
        assert rec["references"]["side"].endswith("#view_side")
        assert (folder_of(pid) / f"{cid}.turnaround.svg").exists()
    manifest = json.loads((config.PROJECTS_DIR / pid / "manifest.json").read_text(encoding="utf-8"))
    assert any(e["event"] == "turnarounds_rendered" for e in manifest["events"])
    # new views are drafts: nobody has looked at them yet
    newest = [a for a in manifest["generated_assets"] if a["type"] == "character_turnaround" and a["status"] == "draft"]
    assert len(newest) == 3


def test_backfill_is_all_or_nothing_when_a_record_has_no_render_spec(designed):
    pid = designed
    rec = read_rec(pid, "CHAR_003")
    rec.pop("render_spec")
    (folder_of(pid) / "CHAR_003.json").write_text(json.dumps(rec))
    for cid in cf.CAST:
        (folder_of(pid) / f"{cid}.turnaround.svg").unlink()
    r = client.post(f"/api/projects/{pid}/characters/turnaround")
    assert r.status_code == 409 and "CHAR_003" in r.json()["detail"]
    assert not list(folder_of(pid).glob("*.turnaround.svg"))


def test_backfill_guards():
    assert client.post("/api/projects/ep-nope/characters/turnaround").status_code == 404
    pid = cf.write_project(approved_cast=False)
    assert client.post(f"/api/projects/{pid}/characters/turnaround").status_code == 409     # no cast yet
    busy = cf.write_project()
    storage.update_project(busy, status="storyboard_generating")
    assert client.post(f"/api/projects/{busy}/characters/turnaround").status_code == 409


def test_character_bible_skill_describes_the_views():
    text = (config.SKILLS_DIR / "character-bible" / "SKILL.md").read_text(encoding="utf-8")
    assert "turnaround" in text.lower()
