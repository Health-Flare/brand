"""Construction geometry for the Health Flare marks.

Every shape is built from primitives (circle, flame outline, rectangles)
with boolean operations (skia-pathops), then written out as plain filled
paths. The shipped SVGs therefore carry no clipPaths, masks, strokes or
ids: they render the same in browsers, Figma, Inkscape, flutter_svg,
Android VectorDrawable converters and icon pipelines, and several can be
inlined on one page without id collisions.

All coordinates are on a 100 x 100 artboard.
"""

from __future__ import annotations

import math

import pathops
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.svgLib.path import parse_path

# ---------------------------------------------------------------- primitives


def from_svg(d: str) -> pathops.Path:
    p = pathops.Path()
    parse_path(d, p.getPen())
    return p


def circle(cx: float, cy: float, r: float) -> pathops.Path:
    # Two arcs; parse_path turns them into cubics.
    return from_svg(
        f"M{cx - r} {cy}A{r} {r} 0 1 0 {cx + r} {cy}A{r} {r} 0 1 0 {cx - r} {cy}Z"
    )


def rect(x: float, y: float, w: float, h: float) -> pathops.Path:
    return from_svg(f"M{x} {y}H{x + w}V{y + h}H{x}Z")


def rrect(x: float, y: float, w: float, h: float, r: float) -> pathops.Path:
    r = min(r, w / 2, h / 2)
    return from_svg(
        f"M{x + r} {y}H{x + w - r}A{r} {r} 0 0 1 {x + w} {y + r}"
        f"V{y + h - r}A{r} {r} 0 0 1 {x + w - r} {y + h}"
        f"H{x + r}A{r} {r} 0 0 1 {x} {y + h - r}V{y + r}"
        f"A{r} {r} 0 0 1 {x + r} {y}Z"
    )


def union(*paths: pathops.Path) -> pathops.Path:
    out = pathops.Path()
    for p in paths:
        out = pathops.op(out, p, pathops.PathOp.UNION)
    return out


def intersect(a: pathops.Path, b: pathops.Path) -> pathops.Path:
    return pathops.op(a, b, pathops.PathOp.INTERSECTION)


def transform(p: pathops.Path, sx=1.0, sy=None, tx=0.0, ty=0.0) -> pathops.Path:
    sy = sx if sy is None else sy
    return p.transform(sx, 0, 0, sy, tx, ty)


def to_d(p: pathops.Path, ndigits: int = 2) -> str:
    p = pathops.Path(p)
    p.simplify()
    pen = SVGPathPen(None, ntos=lambda v: _num(v, ndigits))
    p.draw(pen)
    return pen.getCommands()


def _num(v: float, nd: int) -> str:
    s = f"{round(v, nd):.{nd}f}"
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def bounds(p: pathops.Path):
    return p.bounds  # (xmin, ymin, xmax, ymax)


# ------------------------------------------------------------------- bodies
# The shape above the horizon. Health Flare: the sun. Inner Flare: a flame
# whose tip leans right so it never reads as a water drop.

SUN = dict(cx=50.0, cy=50.0, r=38.0)

# Flame, v2.3 optical pass. The base is a circle; the left flank sweeps up in
# one long convex curve, the right flank pinches inward (concave) under the
# tip, so the silhouette has the flick of a flame rather than the symmetric
# shoulders of a drop. Both flanks leave the base circle on its tangent.
FLAME = dict(cx=50.0, cy=58.0, r=31.0)


def sun_body() -> pathops.Path:
    return circle(**SUN)


def _tangent_point(cx, cy, r, deg):
    a = math.radians(deg)
    return cx + r * math.cos(a), cy - r * math.sin(a), a


def flame_body(variant: str = "v2.3") -> pathops.Path:
    cx, cy, r = FLAME["cx"], FLAME["cy"], FLAME["r"]
    if variant == "v2.0":
        return from_svg(
            "M60 7C54.42 15.39 37.98 27.10 29.26 34.96A31 31 0 1 0 70.74 34.96"
            "C62.02 27.10 63.35 17.63 60 7Z"
        )
    # Leave the base circle at these angles (degrees, 0 = east, ccw).
    left_deg, right_deg = 128.0, 38.0
    tip = (64.5, 5.0)
    lx, ly, la = _tangent_point(cx, cy, r, left_deg)
    rx, ry, ra = _tangent_point(cx, cy, r, right_deg)
    # Tangent directions (travelling up/away from the circle).
    ltx, lty = -math.sin(la), -math.cos(la)  # ccw tangent at left point
    ltx, lty = -ltx, -lty  # flip so it heads up-right towards the tip
    rtx, rty = -math.sin(ra), -math.cos(ra)
    # Left flank: long convex sweep from the tip down to the left tangent.
    lk = 20.0
    left = (
        f"C{tip[0] - 7.5} {tip[1] + 13.0} {lx + ltx * lk} {ly + lty * lk} {lx} {ly}"
    )
    # Base arc round the bottom to the right tangent point.
    base = f"A{r} {r} 0 1 0 {rx} {ry}"
    # Right flank: rises off the circle, pinches in (concave), flicks to tip.
    rk = 9.0
    right = (
        f"C{rx + rtx * rk} {ry + rty * rk} {tip[0] - 1.0} {tip[1] + 17.0}"
        f" {tip[0]} {tip[1]}"
    )
    return from_svg(f"M{tip[0]} {tip[1]}{left}{base}{right}Z")


# ----------------------------------------------------------------- the mark
# Optical sizes. Each entry: (cut_top, [(band_top, band_bottom), ...]) as
# offsets from the body's centre, in artboard units. Values are the v2.0
# construction (horizon cut 7 / 9 / 11 units; reflection split once in full
# and compact, solid in micro) expressed relative to the body.

SIZES_SUN = {
    "full": (8.5, [(15.5, 25.85), (30.35, 38.0)]),
    "compact": (7.5, [(16.5, 25.74), (31.33, 38.0)]),
    "micro": (6.5, [(17.5, 38.0)]),
}
SIZES_FLAME = {
    "full": (4.5, [(11.5, 20.47), (24.37, 31.0)]),
    "compact": (3.5, [(12.5, 20.46), (25.27, 31.0)]),
    "micro": (2.5, [(13.5, 31.0)]),
}


def mark(product: str, size: str, flame_variant: str = "v2.3", spec=None) -> pathops.Path:
    if product == "healthflare":
        body, cy, default = sun_body(), SUN["cy"], SIZES_SUN[size]
    else:
        body, cy, default = flame_body(flame_variant), FLAME["cy"], SIZES_FLAME[size]
    cut, bands = spec or default
    parts = [intersect(body, rect(-10, -10, 120, cy + cut + 10))]
    for top, bottom in bands:
        parts.append(intersect(body, rect(-10, cy + top, 120, bottom - top)))
    return union(*parts)


def centred(p: pathops.Path, box: float = 100.0, fit: float | None = None):
    """Centre a path's bounding box on the artboard; optionally scale its
    larger side to `fit` units."""
    x0, y0, x1, y1 = bounds(p)
    w, h = x1 - x0, y1 - y0
    s = 1.0 if fit is None else fit / max(w, h)
    return transform(p, s, s, box / 2 - (x0 + w / 2) * s, box / 2 - (y0 + h / 2) * s)


# --------------------------------------------------------------- the moment
# Open sun arc, the product's shape rising inside it (the sun for Health
# Flare, the flame for Inner Flare), a horizon, and two tapering reflections. Built from outlines (no stroke-dasharray, so
# the gap does not depend on a renderer's path-length maths).


def _arc_segment(cx, cy, r, w, a0, a1, steps=48) -> pathops.Path:
    """Annular arc from angle a0 to a1 (degrees, 0 = east, ccw, y up) with
    round caps."""
    pts_out, pts_in = [], []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts_out.append((cx + (r + w / 2) * math.cos(a), cy - (r + w / 2) * math.sin(a)))
        pts_in.append((cx + (r - w / 2) * math.cos(a), cy - (r - w / 2) * math.sin(a)))
    ro, ri = r + w / 2, r - w / 2
    large = 1 if abs(a1 - a0) > 180 else 0
    sweep = 0 if a1 > a0 else 1
    (ox0, oy0), (ox1, oy1) = pts_out[0], pts_out[-1]
    (ix0, iy0), (ix1, iy1) = pts_in[0], pts_in[-1]
    d = (
        f"M{ox0} {oy0}A{ro} {ro} 0 {large} {sweep} {ox1} {oy1}"
        f"L{ix1} {iy1}A{ri} {ri} 0 {large} {1 - sweep} {ix0} {iy0}Z"
    )
    seg = from_svg(d)
    caps = []
    for a in (a0, a1):
        ar = math.radians(a)
        caps.append(circle(cx + r * math.cos(ar), cy - r * math.sin(ar), w / 2))
    return union(seg, *caps)


def moment(product: str, spark: str = "v2.3", horizon: bool = True) -> pathops.Path:
    cx, cy, r, w = 50.0, 62.0, 32.0, 7.0
    # v2.0 dash pattern: 35.27 on, 30 off, 35.27 on along a half circle of
    # length pi*r. Convert to angles.
    half = math.pi * r
    on = 35.27 / half * 180.0
    arcs = union(_arc_segment(cx, cy, r, w, 180.0, 180.0 - on),
                 _arc_segment(cx, cy, r, w, 0.0, on))
    # The arc ends inside the horizon; without this its round caps poke out
    # half a unit below the line.
    arcs = intersect(arcs, rect(-10, -10, 120, cy + 10))
    line = rrect(8, 59, 84, 6, 3) if horizon else pathops.Path()
    refl = union(rrect(24, 73, 52, 5, 2.5), rrect(36, 83, 28, 5, 2.5))
    if product == "healthflare":
        if spark == "v2.0":
            # v2.0: a spark floating above the opening. At header sizes the
            # dot over a dome on a line read as a serving cloche.
            top = circle(50, 11, 6)
        else:
            # v2.3: the sun rises inside the open arc, sitting on the
            # horizon, the same way Inner Flare's flame does.
            top = intersect(circle(50, 59, 20), rect(0, 0, 100, 59))
    else:
        top = from_svg(
            "M39 59C34 51 36 44 42 37C43 42 45 45 47.5 46C46 37 48 27 53 17"
            "C54 26 57 31 60 37C63 42 65 47 64 52C63.5 56 62 59 60 59Z"
        )
    return union(arcs, top, line, refl)


def pixel_fitted_micro(product: str, px: int, fill: float = 0.94):
    """The micro mark for an exact pixel size (favicons). The horizon cut is
    moved by under half a pixel so both of its edges land on whole pixels;
    otherwise at 16px the cut smears across two rows and disappears."""
    if product == "healthflare":
        cy, r, (cut, bands) = SUN["cy"], SUN["r"], SIZES_SUN["micro"]
        p0 = mark(product, "micro")
    else:
        cy, r, (cut, bands) = FLAME["cy"], FLAME["r"], SIZES_FLAME["micro"]
        p0 = mark(product, "micro")
    x0, y0, x1, y1 = bounds(p0)
    s = px * fill / max(x1 - x0, y1 - y0)
    ty = round((px - (y1 - y0) * s) / 2 - y0 * s)  # whole-pixel top offset
    tx = px / 2 - (x0 + x1) / 2 * s
    to_px = lambda v: (cy + v) * s + ty
    from_px = lambda y: (y - ty) / s - cy
    cut_px = round(to_px(cut))
    gap = max(2 if px >= 32 else 1, round((bands[0][0] - cut) * s))
    spec = (from_px(cut_px), [(from_px(cut_px + gap), bands[0][1])])
    return transform(mark(product, "micro", spec=spec), s, s, tx, ty)
