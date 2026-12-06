"""Deterministic flat-vector character model sheets (SVG).

The sheet is generated from the approved design parameters only, so the face lock, palette and rig parts
are guaranteed consistent with the style guide: no outlines, flat fills, one soft shade per surface.
Expressions and mouth shapes are fixed presets shared by the whole cast (brows carry the emotion).
Part groups use the ids listed in `rig_parts` so the same artwork can seed an animation rig later.
"""
from html import escape

FONT = "DM Sans, Helvetica, Arial, sans-serif"
MOUTH_SET = ["closed", "A_I", "E", "O", "U", "M_B_P", "F_V", "L_TH"]
EXPRESSIONS = ["neutral", "happy", "sad", "surprised", "angry", "thinking", "listening", "speaking",
               "awkward", "relieved", "anxious", "confident"]

# name: (eye_mode, eye_scale, look(dx,dy), brow_left(raise,tilt,arch), brow_right(raise,tilt,arch), mouth, blush)
# raise: negative = up. tilt: positive = inner end up (sad/anxious), negative = inner end down (angry).
PRESETS = {
    "neutral":   ("open", 1.0, (0, 0), (0, 0, 3), (0, 0, 3), "smile_soft", False),
    "happy":     ("open", 1.0, (0, 0), (-2, 0, 5), (-2, 0, 5), "smile_open", True),
    "sad":       ("open", 0.95, (0, 2), (0, 11, 0), (0, 11, 0), "frown", False),
    "surprised": ("open", 1.35, (0, 0), (-9, 0, 6), (-9, 0, 6), "O", False),
    "angry":     ("open", 0.9, (0, 0), (3, -14, 0), (3, -14, 0), "frown_small", False),
    "thinking":  ("open", 1.0, (6, -5), (-6, 0, 5), (1, -4, 2), "side", False),
    "listening": ("open", 1.05, (0, 0), (-3, 0, 3), (-3, 0, 3), "smile_small", False),
    "speaking":  ("open", 1.0, (0, 0), (-1, 0, 3), (-1, 0, 3), "A_I", False),
    "awkward":   ("open", 1.0, (-5, 2), (-2, 6, 2), (-2, 6, 2), "wobble", True),
    "relieved":  ("arc", 1.0, (0, 0), (-1, 0, 4), (-1, 0, 4), "smile_open_small", False),
    "anxious":   ("open", 1.1, (-3, 0), (-3, 12, 1), (-3, 12, 1), "wobble", False),
    "confident": ("open", 0.95, (0, 0), (-1, -3, 3), (-4, -3, 3), "smirk", False),
}
EYE_X = {"close": 17, "medium": 22, "wide": 27}
BROW_W = {"thin": 3.0, "medium": 4.5, "thick": 6.0}
BODY_W = {"slim": 118, "average": 140, "broad": 166}
HEIGHT = {"short": 0.93, "average": 1.0, "tall": 1.06}


def shade(hex_color: str, factor: float = 0.88) -> str:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, round(c * factor))) for c in (r, g, b)))


def luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


# ------------------------------------------------------------------ mouths
def mouth(kind: str, c: dict, ink: str | None = None) -> str:
    ink, teeth, tongue = ink or c["ink"], c["canvas"], c["warm_coral"]
    st = f'fill="none" stroke="{ink}" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"'
    fi = f'fill="{ink}"'
    shapes = {
        "smile_soft": f'<path d="M-14,0 Q0,10 14,0" {st}/>',
        "smile_small": f'<path d="M-9,1 Q0,7 9,1" {st}/>',
        "smile_open": f'<path d="M-18,-2 Q0,26 18,-2 Z" {fi}/><path d="M-15,-1 Q0,6 15,-1 L14,2 Q0,9 -14,2 Z" fill="{teeth}"/>',
        "smile_open_small": f'<path d="M-12,-1 Q0,16 12,-1 Z" {fi}/>',
        "frown": f'<path d="M-13,8 Q0,-2 13,8" {st}/>',
        "frown_small": f'<path d="M-11,6 Q0,-1 11,6" {st}/>',
        "side": f'<path d="M-12,3 L12,-3" {st}/>',
        "wobble": f'<path d="M-15,2 Q-8,-4 0,2 T15,2" {st}/>',
        "smirk": f'<path d="M-14,3 Q3,9 15,-4" {st}/>',
        # lip-sync mouth set
        "closed": f'<path d="M-14,2 L14,2" {st}/>',
        "A_I": f'<ellipse cx="0" cy="4" rx="14" ry="11" {fi}/><ellipse cx="0" cy="10" rx="8" ry="4" fill="{tongue}"/>',
        "E": f'<rect x="-14" y="-3" width="28" height="11" rx="5.5" {fi}/>',
        "O": f'<ellipse cx="0" cy="4" rx="9" ry="11" {fi}/>',
        "U": f'<ellipse cx="0" cy="3" rx="6" ry="8" {fi}/>',
        "M_B_P": f'<path d="M-12,2 L12,2" fill="none" stroke="{ink}" stroke-width="4.6" stroke-linecap="round"/>',
        "F_V": f'<rect x="-10" y="-3" width="20" height="6" rx="2" fill="{teeth}"/><path d="M-12,5 Q0,10 12,5" {st}/>',
        "L_TH": f'<ellipse cx="0" cy="3" rx="12" ry="8" {fi}/><ellipse cx="0" cy="-1" rx="7" ry="3.5" fill="{tongue}"/>',
    }
    return shapes[kind]


# ------------------------------------------------------------------ hair
def hair_back(style: str, color: str, compact: bool = False) -> str:
    if style == "long":
        return f'<rect x="-76" y="-72" width="152" height="{150 if compact else 190}" rx="52" fill="{color}"/>'
    if style == "bun":
        return f'<circle cx="0" cy="-92" r="23" fill="{color}"/>'
    return ""


def hair_front(style: str, color: str) -> str:
    cap = (f'<path d="M-61,-6 C-66,-72 -30,-86 0,-86 C34,-86 66,-70 61,-6 C50,-36 30,-46 0,-46 '
           f'C-30,-46 -50,-36 -61,-6 Z" fill="{color}"/>')
    if style == "short":
        return (f'<path d="M-61,-6 C-68,-70 -26,-92 12,-90 C48,-88 68,-62 61,-6 C52,-34 30,-44 0,-44 '
                f'C-30,-44 -50,-34 -61,-6 Z" fill="{color}"/>')
    if style == "side_part":
        return (f'<path d="M-62,-6 C-68,-74 -20,-90 14,-84 C46,-80 66,-58 61,-6 C52,-36 34,-47 6,-52 '
                f'C-22,-42 -46,-30 -62,-6 Z" fill="{color}"/>')
    if style == "curly":
        puffs = "".join(f'<circle cx="{x}" cy="{y}" r="19" fill="{color}"/>'
                        for x, y in [(-50, -44), (-30, -68), (0, -76), (30, -68), (50, -44)])
        return cap + puffs
    if style in ("long", "bun"):
        return cap
    return ""  # bald


def facial_hair(kind: str, color: str) -> str:
    if kind == "mustache":
        return f'<path d="M-17,25 Q-8,19 0,25 Q8,19 17,25 Q8,31 0,28 Q-8,31 -17,25 Z" fill="{color}"/>'
    if kind == "beard":
        return (f'<path d="M-54,8 C-52,66 -30,86 0,86 C30,86 52,66 54,8 C42,40 28,58 0,58 C-28,58 -42,40 -54,8 Z" fill="{color}"/>'
                f'<path d="M-17,25 Q-8,19 0,25 Q8,19 17,25 Q8,31 0,28 Q-8,31 -17,25 Z" fill="{color}"/>')
    return ""


# ------------------------------------------------------------------ head
def face_parts(spec: dict, expr: str, pal: dict, ids: bool = False) -> dict:
    """The face features of one expression, in head coordinates (front view).

    Returned separately so the turnaround views can reuse the exact same features (face lock) and only
    move / squeeze them for three-quarter turns.
    """
    skin, hair, face = spec["skin_hex"], spec["hair_color"], spec["face"]
    mode, scale, (lx, ly), bl, br, mk, blush = PRESETS[expr]
    gid = lambda name: f' id="{name}"' if ids else ""
    ex = EYE_X[face["eye_spacing"]]
    dark = luminance(skin) < 0.3
    mouth_ink = shade(skin, 0.3) if dark else pal["ink"]
    parts = {"blush": ""}
    if blush:
        parts["blush"] = (f'<ellipse cx="-34" cy="20" rx="11" ry="7" fill="{pal["warm_coral"]}" opacity="0.32"/>'
                          f'<ellipse cx="34" cy="20" rx="11" ry="7" fill="{pal["warm_coral"]}" opacity="0.32"/>')
    eyes = []
    for sx in (-1, 1):
        cx, cy = sx * ex + lx, -6 + ly
        if mode == "arc":
            eyes.append(f'<path d="M{cx - 7},{cy + 2} Q{cx},{cy - 7} {cx + 7},{cy + 2}" fill="none" stroke="{pal["ink"]}" stroke-width="3.4" stroke-linecap="round"/>')
        elif face["eye_shape"] == "oval":
            if dark:
                eyes.append(f'<ellipse cx="{cx}" cy="{cy}" rx="8" ry="{10 * scale:.1f}" fill="{pal["canvas"]}"/>')
            eyes.append(f'<ellipse cx="{cx + lx * 0.2}" cy="{cy}" rx="5" ry="{7 * scale:.1f}" fill="{pal["ink"]}"/>')
        else:
            if dark:
                eyes.append(f'<ellipse cx="{cx}" cy="{cy}" rx="8.5" ry="{9 * scale:.1f}" fill="{pal["canvas"]}"/>')
            eyes.append(f'<circle cx="{cx + lx * 0.2}" cy="{cy}" r="{5.2 * scale:.1f}" fill="{pal["ink"]}"/>')
    parts["eyes"] = f'<g{gid("eyes")}>{"".join(eyes)}</g>'
    w = BROW_W[face["brow_thickness"]]
    brows = []
    for sx, (raise_, tilt, arch) in ((-1, bl), (1, br)):
        inner_x, outer_x = sx * (ex - 9), sx * (ex + 11)
        y = -27 + raise_
        yi, yo = y - tilt * 0.5, y + tilt * 0.5       # inner end up when tilt > 0
        brows.append(f'<path d="M{inner_x},{yi:.1f} Q{(inner_x + outer_x) / 2:.1f},{(yi + yo) / 2 - arch:.1f} {outer_x},{yo:.1f}" '
                     f'fill="none" stroke="{hair if spec["hair_style"] != "bald" else pal["ink"]}" stroke-width="{w}" stroke-linecap="round"/>')
    parts["brows"] = f'<g{gid("brows")}>{"".join(brows)}</g>'
    parts["nose"] = {"tick": f'<path d="M2,6 Q8,12 1,16" fill="none" stroke="{shade(skin, .8)}" stroke-width="3" stroke-linecap="round"/>',
                     "curve": f'<path d="M-4,13 Q0,17 5,12" fill="none" stroke="{shade(skin, .8)}" stroke-width="3" stroke-linecap="round"/>',
                     "dot": f'<circle cx="1" cy="12" r="2.6" fill="{shade(skin, .8)}"/>', "none": ""}[face["nose_mark"]]
    parts["facial_hair"] = facial_hair(spec["facial_hair"], hair)
    my = 34 if spec["facial_hair"] != "beard" else 39
    parts["mouth"] = f'<g{gid("mouth_set")} transform="translate(0,{my})">{mouth(mk, pal, mouth_ink)}</g>'
    parts["glasses"] = ""
    if spec["glasses"] != "none":
        g = f'fill="none" stroke="{pal["ink"]}" stroke-width="3"'
        if spec["glasses"] == "round":
            lens = "".join(f'<circle cx="{sx * ex + lx}" cy="{-6 + ly}" r="17" {g}/>' for sx in (-1, 1))
        else:
            lens = "".join(f'<rect x="{sx * ex + lx - 17}" y="{-6 + ly - 13}" width="34" height="26" rx="7" {g}/>' for sx in (-1, 1))
        parts["glasses"] = lens + f'<path d="M{-ex + 17 + lx},{-6 + ly} L{ex - 17 + lx},{-6 + ly}" {g}/>'
    return parts


def head(spec: dict, expr: str, pal: dict, ids: bool = False, compact: bool = False) -> str:
    skin, hair = spec["skin_hex"], spec["hair_color"]
    gid = lambda name: f' id="{name}"' if ids else ""
    f = face_parts(spec, expr, pal, ids)
    out = [hair_back(spec["hair_style"], hair, compact)]
    out.append(f'<g{gid("head")}><ellipse cx="-58" cy="6" rx="11" ry="14" fill="{skin}"/><ellipse cx="58" cy="6" rx="11" ry="14" fill="{skin}"/>'
               f'<ellipse cx="0" cy="0" rx="58" ry="66" fill="{skin}"/></g>')
    out.append(f["blush"])
    out.append(f'<g{gid("hair")}>{hair_front(spec["hair_style"], hair)}</g>')
    out += [f["eyes"], f["brows"], f["nose"], f["facial_hair"], f["mouth"], f["glasses"]]
    return "".join(out)


# ------------------------------------------------------------------ body
def body(spec: dict, pal: dict) -> str:
    skin, c = spec["skin_hex"], spec["clothing_hex"]
    w = BODY_W[spec["body_type"]]
    top, detail, bottom = c["top"], c["detail"], c["bottom"]
    style = spec["top_style"]
    arm_x = w / 2 + 12
    parts = []
    # legs + shoes
    parts.append(f'<g id="legs"><rect x="-58" y="292" width="54" height="336" rx="16" fill="{bottom}"/><rect x="4" y="292" width="54" height="336" rx="16" fill="{bottom}"/>'
                 f'<ellipse cx="-31" cy="636" rx="38" ry="14" fill="{pal["ink"]}"/><ellipse cx="31" cy="636" rx="38" ry="14" fill="{pal["ink"]}"/></g>')
    # neck
    parts.append(f'<rect x="-17" y="52" width="34" height="38" rx="10" fill="{shade(skin, .92)}"/>')
    if style == "hoodie":
        parts.append(f'<path d="M-{w / 2 - 6},96 Q0,62 {w / 2 - 6},96 L{w / 2 - 6},112 L-{w / 2 - 6},112 Z" fill="{detail}"/>')
    # arms (upper = sleeve, lower = skin, hand)
    for side, sx in (("l", -1), ("r", 1)):
        x = sx * arm_x
        parts.append(f'<rect id="upper_arm_{side}" x="{x - 18}" y="92" width="36" height="104" rx="18" fill="{top}"/>'
                     f'<rect id="lower_arm_{side}" x="{x - 14}" y="176" width="28" height="94" rx="14" fill="{skin}"/>'
                     f'<circle id="hand_{side}" cx="{x}" cy="278" r="18" fill="{skin}"/>')
    # torso
    parts.append(f'<g id="torso"><rect x="{-w / 2}" y="84" width="{w}" height="226" rx="34" fill="{top}"/>')
    if style == "shirt":
        parts.append(f'<path d="M-24,86 L0,118 L24,86 Z" fill="{detail}"/>')
    elif style == "vest":
        parts.append(f'<path d="M{-w / 2 + 10},92 L-14,92 L0,138 L14,92 L{w / 2 - 10},92 L{w / 2 - 10},300 L{-w / 2 + 10},300 Z" fill="{detail}"/>'
                     f'<path d="M-22,86 L0,112 L22,86 Z" fill="{top}"/>')
    elif style == "hoodie":
        parts.append(f'<rect x="-34" y="190" width="68" height="46" rx="14" fill="{shade(top, .9)}"/>')
    else:  # tshirt
        parts.append(f'<path d="M-20,86 Q0,104 20,86 L20,92 Q0,110 -20,92 Z" fill="{detail}"/>')
    parts.append('</g>')
    return "".join(parts)


def figure(spec: dict, pal: dict) -> str:
    return (f'<g id="figure"><g>{body(spec, pal)}</g><g transform="translate(0,0)">{head(spec, "neutral", pal, ids=True)}</g></g>')


# ------------------------------------------------------------------ sheet
def _text(x, y, s, size=14, weight=500, anchor="start", opacity=1.0, fill=None, pal=None):
    return (f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" '
            f'text-anchor="{anchor}" fill="{fill or pal["ink"]}" opacity="{opacity}">{escape(str(s))}</text>')


def model_sheet(spec: dict, pal: dict) -> str:
    """Front view, 12 expressions, 8 lip-sync mouths and the color chips on one flat-vector sheet."""
    h = HEIGHT[spec["height"]]
    base_y, cx = 742, 240
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800" role="img" '
           f'aria-label="Model sheet: {escape(spec["name"])}">',
           f'<rect width="1200" height="800" fill="{pal["canvas"]}"/>',
           f'<rect x="28" y="28" width="424" height="744" rx="26" fill="{pal["deep_indigo"]}" opacity="0.1"/>',
           _text(54, 66, spec["name"], 26, 700, pal=pal),
           _text(54, 90, f'{spec["role"]} · {spec["age_group"]}', 13, 500, opacity=.65, pal=pal)]
    fig = figure(spec, pal)
    out.append(f'<g id="front_view" transform="translate({cx},{base_y}) scale({0.88 * h:.3f}) translate(0,-640)">{fig}</g>')
    out.append(_text(470, 66, "Expressions", 15, 700, pal=pal))
    for i, name in enumerate(EXPRESSIONS):
        col, row = i % 4, i // 4
        fx, fy = 470 + col * 178 + 80, 100 + row * 158
        out.append(f'<g transform="translate({fx},{fy + 62}) scale(0.62)">{head(spec, name, pal, compact=True)}</g>')
        out.append(_text(fx, fy + 132, name, 12, 500, "middle", .7, pal=pal))
    out.append(_text(470, 590, "Lip-sync mouths", 15, 700, pal=pal))
    for i, name in enumerate(MOUTH_SET):
        mx = 470 + i * 88 + 36
        chip_ink = shade(spec["skin_hex"], 0.3) if luminance(spec["skin_hex"]) < 0.3 else pal["ink"]
        out.append(f'<circle cx="{mx}" cy="634" r="31" fill="{spec["skin_hex"]}"/>'
                   f'<g transform="translate({mx},{626}) scale(0.95)">{mouth(name, pal, chip_ink)}</g>')
        out.append(_text(mx, 686, name, 11, 500, "middle", .7, pal=pal))
    chips = [("skin", spec["skin_hex"]), ("hair", spec["hair_color"]), ("top", spec["clothing_hex"]["top"]),
             ("detail", spec["clothing_hex"]["detail"]), ("bottom", spec["clothing_hex"]["bottom"])]
    for i, (label, hx) in enumerate(chips):
        x = 470 + i * 140
        out.append(f'<rect x="{x}" y="712" width="34" height="34" rx="10" fill="{hx}" stroke="{pal["ink"]}" stroke-opacity="0.18"/>')
        out.append(_text(x + 44, 727, label, 12, 600, pal=pal) + _text(x + 44, 743, hx.upper(), 10, 500, opacity=.6, pal=pal))
    out.append(_text(1150, 784, f'Flat Vector 2.5D · style v{spec["style_version"]} · identity locked once approved', 10, 500, "end", .45, pal=pal))
    out.append("</svg>")
    return "".join(out)
