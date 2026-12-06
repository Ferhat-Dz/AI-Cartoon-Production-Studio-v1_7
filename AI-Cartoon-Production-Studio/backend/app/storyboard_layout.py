"""Deterministic frame plans for the storyboard stage (front-view only).

Claude chooses a shot type and a layout word; this module turns them into numbers, separately for 16:9 and 9:16,
so the two formats are composed independently (never one crop of the other) and always respect the safe areas.

Coordinates are fractions of the frame:
- x      horizontal centre of the figure
- top    y of the top of the head
- scale  figure height as a multiple of the frame height (can exceed 1: the figure is cropped by the frame)
- z      draw order (higher is in front)
"""

FIG_W_RATIO = 0.40      # figure width (arms included) / figure height, deliberately generous
HEAD_RATIO = 1 / 5.5    # head height / figure height (style guide: 5-6 heads tall)
ASPECT = {"16:9": 16 / 9, "9:16": 9 / 16}
CANVAS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
PORTRAIT_TOP_CLEAR, PORTRAIT_BOTTOM_CLEAR = 0.10, 0.20

LAYOUTS = {
    "single": ["left", "center", "right"],
    "two": ["balanced", "offset_left", "offset_right"],
    "group": ["centered_cluster", "lineup", "triangle"],
}

# shot_type -> (min characters, max characters, layout family, crop name)
SHOT_RULES = {
    "wide_single_front": (1, 1, "single", "full_body"),
    "medium_single_front": (1, 1, "single", "waist_up"),
    "close_single_front": (1, 1, "single", "head_shoulders"),
    "medium_two_front": (2, 2, "two", "waist_up"),
    "wide_group_front": (3, 4, "group", "full_body"),
}
CARD_SHOT = "card_full"


def allowed_layouts(shot_type: str, n: int) -> list[str]:
    family = SHOT_RULES[shot_type][2]
    layouts = list(LAYOUTS[family])
    if family == "group" and n != 3:
        layouts.remove("triangle")  # a triangle needs exactly three figures
    return layouts


def _fig_w(scale: float, fmt: str) -> float:
    """Figure width as a fraction of the frame width."""
    return FIG_W_RATIO * scale / ASPECT[fmt]


def _row(x, top, scale, z=1):
    return {"x": round(x, 3), "top": round(top, 3), "scale": round(scale, 3), "z": z}


def _spread(n: int, fw: float, factor: float) -> list[float]:
    """Centres of n figures in a row, kept fully inside the frame."""
    step = min(fw, (1 - fw - 0.04) / max(n - 1, 1)) * factor
    return [0.5 + (i - (n - 1) / 2) * step for i in range(n)]


def frame_plan(shot_type: str, layout: str, n: int, fmt: str) -> list[dict]:
    """Per-figure placement for one format. Raises ValueError for a combination the plan cannot draw."""
    if shot_type not in SHOT_RULES:
        raise ValueError(f"unknown shot type {shot_type}")
    lo, hi, family, crop = SHOT_RULES[shot_type]
    if not lo <= n <= hi:
        raise ValueError(f"{shot_type} needs {lo}-{hi} characters, got {n}")
    if layout not in allowed_layouts(shot_type, n):
        raise ValueError(f"layout '{layout}' is not valid for {shot_type} with {n} characters")
    land = fmt == "16:9"

    if family == "single":
        scale, top = {
            "wide_single_front": ((0.70, 0.18) if land else (0.52, 0.22)),
            "medium_single_front": ((1.20, 0.10) if land else (0.95, 0.10)),
            "close_single_front": ((2.60, 0.08) if land else (1.90, 0.12)),
        }[shot_type]
        xs = {"wide_single_front": ((.30, .50, .70) if land else (.34, .50, .66)),
              "medium_single_front": ((.32, .50, .68) if land else (.40, .50, .60)),
              "close_single_front": ((.34, .50, .66) if land else (.44, .50, .56))}[shot_type]
        x = xs[("left", "center", "right").index(layout)]
        plan = [_row(x, top, scale)]
    elif family == "two":
        scale, top = (1.10, 0.12) if land else (0.55, 0.24)
        xs = {"balanced": ((.33, .67) if land else (.27, .73)),
              "offset_left": ((.24, .54) if land else (.24, .64)),
              "offset_right": ((.46, .76) if land else (.36, .76))}[layout]
        plan = [_row(x, top, scale) for x in xs]
    else:  # group
        if layout == "triangle":
            if land:
                plan = [_row(.37, .24, .66, 2), _row(.50, .20, .58, 1), _row(.63, .24, .66, 2)]
            else:
                plan = [_row(.30, .35, .44, 2), _row(.50, .27, .40, 1), _row(.70, .35, .44, 2)]
        else:
            scale, top = ((0.62, 0.22) if land else ((0.45, 0.34) if n == 3 else (0.36, 0.38)))
            xs = _spread(n, _fig_w(scale, fmt), 1.0 if layout == "lineup" else 0.75)
            plan = [_row(x, top, scale) for x in xs]

    for p in plan:
        p["bottom"] = round(p["top"] + p["scale"], 3)
        p["crop"] = crop if p["bottom"] > 1 else "full_body"
    return plan


def check_plan(plan: list[dict], fmt: str, shot_type: str) -> list[str]:
    """Safe-area and bounds problems of a plan (empty list = fine). Used by the tests as an independent check."""
    problems = []
    for i, p in enumerate(plan):
        fw = _fig_w(p["scale"], fmt)
        cropped_sides = shot_type == "close_single_front"
        if not cropped_sides and (p["x"] - fw / 2 < -0.001 or p["x"] + fw / 2 > 1.001):
            problems.append(f"figure {i} leaves the frame horizontally")
        head_bottom = p["top"] + p["scale"] * HEAD_RATIO
        if fmt == "9:16":
            if p["top"] < PORTRAIT_TOP_CLEAR - 0.001:
                problems.append(f"figure {i} head enters the top clear band")
            if head_bottom > 1 - PORTRAIT_BOTTOM_CLEAR + 0.001:
                problems.append(f"figure {i} face enters the bottom clear band")
            if shot_type in ("wide_single_front", "medium_two_front", "wide_group_front") and p["bottom"] > 1 - PORTRAIT_BOTTOM_CLEAR + 0.001:
                problems.append(f"figure {i} feet enter the bottom clear band")
        elif p["top"] < 0 or head_bottom > 1:
            problems.append(f"figure {i} head is outside the frame")
    return problems
