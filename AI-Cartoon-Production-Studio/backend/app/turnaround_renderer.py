"""Deterministic flat-vector turnaround views: front, three-quarter, side and back (SVG).

Every view is generated from the same `render_spec` as the front model sheet, so the locked identity (skin,
hair, outfit colors, glasses, face lock) cannot drift between views. The three-quarter, side and back drawings
are *procedural reference views* built from simple shapes in the same style (no outlines, flat fills, at most
one soft shade per surface); they are a consistent starting point for staging, not hand-drawn art. The
three-quarter view is an approximation made by moving and squeezing the front-view face features.

All views face to the right of the screen (the character's left). Standing pose, neutral arms, neutral face.
"""
from html import escape

from .character_renderer import (BODY_W, BROW_W, FONT, HEIGHT, PRESETS, _text, body, face_parts, hair_back,
                                 hair_front, head, luminance, mouth, shade)

VIEWS = ["front", "three_quarter", "side", "back"]
VIEW_LABELS = {"front": "front", "three_quarter": "three-quarter", "side": "side", "back": "back"}

NOSE_REACH = {"tick": 20, "curve": 22, "dot": 16, "none": 12}   # how far the profile nose sticks out

# --- three-quarter turn: the face features move toward the facing side and are narrowed a little
Q_FEATURES = "translate(15,0) scale(0.9,1)"
Q_BEARD = "translate(10,0) scale(0.85,1)"


# ------------------------------------------------------------------ small helpers
def _ear(x: float, y: float, skin: str) -> str:
    return (f'<ellipse cx="{x}" cy="{y}" rx="10" ry="14" fill="{skin}"/>'
            f'<ellipse cx="{x}" cy="{y + 1}" rx="5" ry="8" fill="{shade(skin, 0.88)}"/>')


def _brow_color(spec: dict, pal: dict) -> str:
    return pal["ink"] if spec["hair_style"] == "bald" else spec["hair_color"]


def _puffs(color: str, points, r: int = 18) -> str:
    return "".join(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}"/>' for x, y in points)


# ------------------------------------------------------------------ side view: head
SIDE_CAP = ("M50,-14 C58,-64 28,-88 -4,-88 C-44,-88 -66,-52 -56,0 C-54,14 -50,24 -44,30 "
            "L-22,22 L-16,-4 C0,-52 30,-52 50,-14 Z")
SIDE_PART = ("M51,-6 C60,-64 28,-90 -4,-90 C-44,-90 -66,-52 -56,0 C-54,14 -50,24 -44,30 "
             "L-22,22 L-16,-4 C0,-56 28,-58 38,-32 C44,-24 48,-16 51,-6 Z")


def _side_hair_back(style: str, color: str) -> str:
    if style == "long":
        return f'<rect x="-70" y="-72" width="98" height="188" rx="44" fill="{color}"/>'
    if style == "bun":
        return f'<circle cx="-38" cy="-82" r="23" fill="{color}"/>'
    return ""


def _side_hair_front(style: str, color: str) -> str:
    if style == "bald":
        return ""
    if style == "side_part":
        return f'<path d="{SIDE_PART}" fill="{color}"/>'
    if style == "curly":
        return (f'<path d="{SIDE_CAP}" fill="{color}"/>'
                + _puffs(color, [(-52, -30), (-40, -60), (-10, -76), (22, -70), (46, -46), (-60, -2)]))
    return f'<path d="{SIDE_CAP}" fill="{color}"/>'


def head_side(spec: dict, pal: dict, expr: str = "neutral") -> str:
    skin, hair, face, style = spec["skin_hex"], spec["hair_color"], spec["face"], spec["hair_style"]
    mode, scale, (lx, ly), bl, _br, mk, blush = PRESETS[expr]
    dark = luminance(skin) < 0.3
    mouth_ink = shade(skin, 0.3) if dark else pal["ink"]
    reach = NOSE_REACH[face["nose_mark"]]
    out = [_side_hair_back(style, hair),
           f'<ellipse cx="0" cy="0" rx="50" ry="66" fill="{skin}"/>',
           f'<path d="M48,-2 Q{48 + reach},8 47,{8 + round(reach * 0.9)} Z" fill="{skin}"/>',
           _ear(-8, 8, skin)]
    if blush:
        out.append(f'<ellipse cx="20" cy="20" rx="9" ry="6" fill="{pal["warm_coral"]}" opacity="0.32"/>')
    out.append(_side_hair_front(style, hair))
    # the one visible eye
    cx, cy = 28 + lx * 0.6, -6 + ly
    if mode == "arc":
        out.append(f'<path d="M{cx - 7},{cy + 2} Q{cx},{cy - 7} {cx + 7},{cy + 2}" fill="none" stroke="{pal["ink"]}" stroke-width="3.4" stroke-linecap="round"/>')
    elif face["eye_shape"] == "oval":
        if dark:
            out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="8" ry="{10 * scale:.1f}" fill="{pal["canvas"]}"/>')
        out.append(f'<ellipse cx="{cx + lx * 0.2}" cy="{cy}" rx="5" ry="{7 * scale:.1f}" fill="{pal["ink"]}"/>')
    else:
        if dark:
            out.append(f'<ellipse cx="{cx}" cy="{cy}" rx="8.5" ry="{9 * scale:.1f}" fill="{pal["canvas"]}"/>')
        out.append(f'<circle cx="{cx + lx * 0.2}" cy="{cy}" r="{5.2 * scale:.1f}" fill="{pal["ink"]}"/>')
    # the near brow: inner end points to the nose (screen right)
    raise_, tilt, arch = bl
    y = -27 + raise_
    yi, yo = y - tilt * 0.5, y + tilt * 0.5
    out.append(f'<path d="M42,{yi:.1f} Q29,{(yi + yo) / 2 - arch:.1f} 16,{yo:.1f}" fill="none" stroke="{_brow_color(spec, pal)}" '
               f'stroke-width="{BROW_W[face["brow_thickness"]]}" stroke-linecap="round"/>')
    # facial hair
    if spec["facial_hair"] == "beard":
        out.append(f'<path d="M-24,14 C-26,62 0,86 26,82 C42,78 48,56 46,34 C38,50 26,58 6,58 C-14,58 -22,42 -24,14 Z" fill="{hair}"/>')
    if spec["facial_hair"] in ("mustache", "beard"):
        out.append(f'<path d="M30,24 Q42,20 47,26 Q40,31 30,29 Z" fill="{hair}"/>')
    my = 39 if spec["facial_hair"] == "beard" else 34
    out.append(f'<g transform="translate(28,{my}) scale(0.6,1)">{mouth(mk, pal, mouth_ink)}</g>')
    if spec["glasses"] != "none":
        g = f'fill="none" stroke="{pal["ink"]}" stroke-width="3"'
        if spec["glasses"] == "round":
            out.append(f'<circle cx="{cx}" cy="{cy}" r="15" {g}/>')
        else:
            out.append(f'<rect x="{cx - 15}" y="{cy - 12}" width="30" height="24" rx="6" {g}/>')
        out.append(f'<path d="M{cx - 15},{cy} L-8,-4" {g}/>')
    return "".join(out)


# ------------------------------------------------------------------ three-quarter view: head
def head_three_quarter(spec: dict, pal: dict, expr: str = "neutral") -> str:
    skin, hair, style = spec["skin_hex"], spec["hair_color"], spec["hair_style"]
    f = face_parts(spec, expr, pal)
    out = [hair_back(style, hair),
           _ear(-58, 6, skin),
           f'<ellipse cx="0" cy="0" rx="58" ry="66" fill="{skin}"/>',
           f'<g transform="{Q_FEATURES}">{f["blush"]}</g>']
    # the hairline moves with the turn; the far ear stays hidden
    out.append(f'<g transform="translate(6,0)">{hair_front(style, hair)}</g>')
    out.append(f'<g transform="{Q_FEATURES}">{f["eyes"]}{f["brows"]}{f["nose"]}</g>')
    out.append(f'<g transform="{Q_BEARD}">{f["facial_hair"]}</g>')
    out.append(f'<g transform="{Q_FEATURES}">{f["mouth"]}{f["glasses"]}</g>')
    return "".join(out)


# ------------------------------------------------------------------ back view: head
def head_back(spec: dict, pal: dict) -> str:
    skin, hair, style = spec["skin_hex"], spec["hair_color"], spec["hair_style"]
    out = [hair_back(style, hair)]
    show_ears = style not in ("long", "curly")
    if show_ears:
        out.append(_ear(-58, 6, skin) + _ear(58, 6, skin))
    out.append(f'<ellipse cx="0" cy="0" rx="58" ry="66" fill="{skin}"/>')
    soft = shade(hair, 0.86) if luminance(hair) > 0.25 else shade(hair, 1.6)
    if style in ("short", "side_part", "bun"):
        out.append(f'<ellipse cx="0" cy="-10" rx="61" ry="64" fill="{hair}"/>')
        if style != "bun":
            out.append(f'<ellipse cx="10" cy="-50" rx="18" ry="10" fill="{soft}"/>')
    elif style == "curly":
        out.append(f'<ellipse cx="0" cy="-10" rx="58" ry="62" fill="{hair}"/>')
        out.append(_puffs(hair, [(-50, -44), (-30, -68), (0, -76), (30, -68), (50, -44), (-58, -8), (58, -8),
                                 (-50, 26), (50, 26), (-26, 48), (26, 48), (0, 56)]))
    elif style == "long":
        out.append(f'<ellipse cx="0" cy="-6" rx="62" ry="76" fill="{hair}"/>')
        out.append(f'<rect x="-4" y="-56" width="8" height="150" rx="4" fill="{soft}"/>')
    return "".join(out)


# ------------------------------------------------------------------ bodies
def _legs(bottom: str, ink: str, specs) -> str:
    """specs: list of (x, width, shoe_cx, shoe_rx, fill); drawn in the order given (far first)."""
    out = []
    for x, w, scx, srx, fill in specs:
        out.append(f'<rect x="{x}" y="292" width="{w}" height="336" rx="16" fill="{fill}"/>'
                   f'<ellipse cx="{scx}" cy="636" rx="{srx}" ry="14" fill="{ink}"/>')
    return "".join(out)


def _arm(x: float, top: str, skin: str, r: int = 18, dim: float = 1.0) -> str:
    t, s = (shade(top, dim), shade(skin, dim)) if dim != 1.0 else (top, skin)
    return (f'<rect x="{x - 18}" y="92" width="36" height="104" rx="18" fill="{t}"/>'
            f'<rect x="{x - 14}" y="176" width="28" height="94" rx="14" fill="{s}"/>'
            f'<circle cx="{x}" cy="278" r="{r}" fill="{s}"/>')


def body_back(spec: dict, pal: dict) -> str:
    skin, c = spec["skin_hex"], spec["clothing_hex"]
    w = BODY_W[spec["body_type"]]
    top, detail, bottom, style = c["top"], c["detail"], c["bottom"], spec["top_style"]
    arm_x = w / 2 + 12
    parts = [_legs(bottom, pal["ink"], [(-58, 54, -31, 34, bottom), (4, 54, 31, 34, bottom)]),
             f'<rect x="-17" y="52" width="34" height="38" rx="10" fill="{shade(skin, .92)}"/>',
             _arm(-arm_x, top, skin), _arm(arm_x, top, skin),
             f'<rect x="{-w / 2}" y="84" width="{w}" height="226" rx="34" fill="{top}"/>']
    if style == "shirt":
        parts.append(f'<path d="M-24,86 Q0,100 24,86 L24,95 Q0,109 -24,95 Z" fill="{detail}"/>')
    elif style == "vest":
        parts.append(f'<rect x="{-w / 2 + 10}" y="92" width="{w - 20}" height="208" rx="24" fill="{detail}"/>'
                     f'<path d="M-22,86 Q0,98 22,86 L22,92 Q0,104 -22,92 Z" fill="{top}"/>')
    elif style == "hoodie":
        parts.append(f'<path d="M-40,86 Q-46,152 0,160 Q46,152 40,86 Q0,104 -40,86 Z" fill="{detail}"/>')
    else:  # tshirt
        parts.append(f'<path d="M-20,86 Q0,96 20,86 L20,90 Q0,100 -20,90 Z" fill="{detail}"/>')
    return "".join(parts)


def body_side(spec: dict, pal: dict) -> str:
    skin, c = spec["skin_hex"], spec["clothing_hex"]
    ws = round(BODY_W[spec["body_type"]] * 0.62)
    hw = ws / 2
    top, detail, bottom, style = c["top"], c["detail"], c["bottom"], spec["top_style"]
    parts = [_legs(bottom, pal["ink"], [(-22, 52, 20, 40, shade(bottom, .88)), (-32, 54, 12, 42, bottom)]),
             f'<rect x="-14" y="52" width="28" height="38" rx="10" fill="{shade(skin, .92)}"/>',
             _arm(6, top, skin, r=17, dim=0.88),
             f'<rect x="{-hw}" y="84" width="{ws}" height="226" rx="34" fill="{top}"/>']
    if style == "tshirt":
        parts.append(f'<path d="M-12,86 Q8,104 22,88 L22,94 Q8,112 -12,92 Z" fill="{detail}"/>')
    elif style == "shirt":
        parts.append(f'<path d="M-14,86 L12,112 L26,88 Z" fill="{detail}"/>')
    elif style == "vest":
        parts.append(f'<rect x="{-hw + 6}" y="92" width="{ws - 12}" height="208" rx="24" fill="{detail}"/>')
    elif style == "hoodie":
        parts.append(f'<ellipse cx="-14" cy="100" rx="30" ry="18" fill="{detail}"/>')
    parts.append(_arm(-2, top, skin, r=17))
    return "".join(parts)


def body_three_quarter(spec: dict, pal: dict) -> str:
    skin, c = spec["skin_hex"], spec["clothing_hex"]
    hw = round(BODY_W[spec["body_type"]] * 0.8 / 2)
    top, detail, bottom, style = c["top"], c["detail"], c["bottom"], spec["top_style"]
    parts = [_legs(bottom, pal["ink"], [(-6, 46, 20, 34, shade(bottom, .9)), (-50, 50, -18, 38, bottom)]),
             f'<rect x="-15" y="52" width="32" height="38" rx="10" fill="{shade(skin, .92)}"/>',
             _arm(hw - 6, top, skin, dim=0.9),
             f'<rect x="{-hw}" y="84" width="{2 * hw}" height="226" rx="34" fill="{top}"/>']
    if style == "tshirt":
        parts.append(f'<path d="M-10,86 Q10,104 30,88 L30,94 Q10,112 -10,92 Z" fill="{detail}"/>')
    elif style == "shirt":
        parts.append(f'<path d="M-10,86 L10,116 L30,86 Z" fill="{detail}"/>')
    elif style == "vest":
        parts.append(f'<path d="M{-hw + 8},92 L-4,92 L10,138 L24,92 L{hw - 8},92 L{hw - 8},300 L{-hw + 8},300 Z" fill="{detail}"/>'
                     f'<path d="M-8,86 L10,110 L28,86 Z" fill="{top}"/>')
    elif style == "hoodie":
        parts.append(f'<path d="M{-hw + 4},96 Q0,70 {hw - 4},96 L{hw - 4},112 L{-hw + 4},112 Z" fill="{detail}"/>'
                     f'<rect x="-18" y="190" width="56" height="46" rx="14" fill="{shade(top, .9)}"/>')
    parts.append(_arm(-(hw + 12), top, skin))
    return "".join(parts)


# ------------------------------------------------------------------ whole figures
def figure_view(view: str, spec: dict, pal: dict, expr: str = "neutral") -> str:
    """One standing figure in the given view, origin at the head center (same frame as the front figure)."""
    if view == "front":
        return f'<g>{body(spec, pal)}</g><g>{head(spec, expr, pal)}</g>'
    if view == "three_quarter":
        return f'<g>{body_three_quarter(spec, pal)}</g><g>{head_three_quarter(spec, pal, expr)}</g>'
    if view == "side":
        return f'<g>{body_side(spec, pal)}</g><g>{head_side(spec, pal, expr)}</g>'
    if view == "back":
        return f'<g>{body_back(spec, pal)}</g><g>{head_back(spec, pal)}</g>'
    raise ValueError(f"unknown view '{view}'")


def turnaround_sheet(spec: dict, pal: dict) -> str:
    """Front, three-quarter, side and back on one sheet, same scale and baseline, with guide lines."""
    h = HEIGHT[spec["height"]]
    s = 0.78 * h
    base_y = 742
    cols = [172, 457, 742, 1027]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800" role="img" '
           f'aria-label="Turnaround sheet: {escape(spec["name"])}">',
           f'<rect width="1200" height="800" fill="{pal["canvas"]}"/>',
           _text(30, 50, spec["name"], 26, 700, pal=pal),
           _text(30, 74, f'{spec["role"]} · {spec["age_group"]} · turnaround (neutral face, standing)', 13, 500, opacity=.65, pal=pal)]
    # guide lines: top of head, chin, shoulders, waist, floor (in figure units, mapped to the sheet)
    for label, fy in (("head top", -70), ("chin", 66), ("shoulder", 92), ("waist", 300), ("floor", 650)):
        y = base_y + (fy - 640) * s
        out.append(f'<line x1="24" y1="{y:.1f}" x2="1176" y2="{y:.1f}" stroke="{pal["deep_indigo"]}" stroke-opacity="0.16" '
                   f'stroke-dasharray="6 6"/>')
        out.append(_text(1176, y - 4, label, 9, 500, "end", .38, pal=pal))
    for cx, view in zip(cols, VIEWS):
        out.append(f'<g id="view_{view}" transform="translate({cx},{base_y}) scale({s:.3f}) translate(0,-640)">'
                   f'{figure_view(view, spec, pal)}</g>')
        out.append(_text(cx, 774, VIEW_LABELS[view], 13, 600, "middle", .75, pal=pal))
    out.append(_text(30, 790, f'Flat Vector 2.5D · style v{spec["style_version"]} · procedural reference views drawn from the locked front design', 10, 500, opacity=.45, pal=pal))
    out.append("</svg>")
    return "".join(out)
