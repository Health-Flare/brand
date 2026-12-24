#!/usr/bin/env python3
"""Build every Health Flare brand asset from geometry.py.

    python tools/build.py            # write SVGs and rasters into assets/
    python tools/build.py --check    # rebuild into a temp dir, fail if assets/ differs

SVGs are the source; PNG/ICO files are rendered from them with
rsvg-convert, so the two never drift. Text in lockups and social graphics
is converted to outlines here, so no file depends on a font being
installed.
"""

from __future__ import annotations

import argparse
import filecmp
import io
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pathops
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import geometry as g  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "tools" / "fonts"

# ------------------------------------------------------------------ palette
SUNRISE, ROSE, AMBER = "#E0694E", "#D2546E", "#F2A33A"
INK, SLATE, DAWN, SAND, WHITE = "#221C18", "#6B5E54", "#FBF7F2", "#F3E9DD", "#FFFFFF"

PRODUCTS = {
    "healthflare": dict(primary=SUNRISE, primary_name="sunrise", name="Health Flare",
                        tagline="Your private health companion"),
    "innerflare": dict(primary=ROSE, primary_name="rose", name="Inner Flare",
                       tagline="Your cycle, entirely yours", endorse="by Health Flare"),
}
# Org-level copy (the Health Flare organisation, covering both apps).
ORG_TAGLINE = "Free, open source health apps"


# -------------------------------------------------------------------- text
class Face:
    def __init__(self, filename: str):
        path = FONTS / filename
        blob = hb.Blob.from_file_path(str(path))
        self.hb_face = hb.Face(blob)
        self.font = hb.Font(self.hb_face)
        self.tt = TTFont(str(path))
        self.upem = self.tt["head"].unitsPerEm
        self.cap = self.tt["OS/2"].sCapHeight
        self.glyphs = self.tt.getGlyphSet()
        self.order = self.tt.getGlyphOrder()

    def path(self, text: str, size: float):
        """Outlined text, baseline at y=0, origin at x=0. Returns
        (path, advance, cap_height) in output units."""
        buf = hb.Buffer()
        buf.add_str(text)
        buf.guess_segment_properties()
        hb.shape(self.font, buf, {"kern": True, "liga": True})
        s = size / self.upem
        out = pathops.Path()
        x = 0.0
        for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
            name = self.order[info.codepoint]
            gp = pathops.Path()
            self.glyphs[name].draw(gp.getPen(glyphSet=self.glyphs))
            # font units are y-up; flip into SVG's y-down space
            gp = gp.transform(s, 0, 0, -s, (x + pos.x_offset) * s, -pos.y_offset * s)
            out = g.union(out, gp)
            x += pos.x_advance
        return out, x * s, self.cap * s


FRAUNCES = None
DMSANS = None


def faces():
    global FRAUNCES, DMSANS
    if FRAUNCES is None:
        FRAUNCES = Face("Fraunces-Medium.ttf")  # wordmark: Fraunces 500
        DMSANS = Face("DMSans-Regular.ttf")


# --------------------------------------------------------------------- svg
def svg_doc(w, h, layers, bg=None, px=None):
    """layers: list of (fill, path). px: (width, height) attributes."""
    attrs = f'viewBox="0 0 {g._num(w, 2)} {g._num(h, 2)}"'
    if px:
        attrs += f' width="{g._num(px[0], 0)}" height="{g._num(px[1], 0)}"'
    body = ""
    if bg:
        body += f'<rect width="{g._num(w, 2)}" height="{g._num(h, 2)}" fill="{bg}"/>'
    for fill, p in layers:
        d = g.to_d(p)
        if d:
            body += f'<path fill="{fill}" d="{d}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>\n'


def place(p, s, tx, ty):
    return g.transform(p, s, s, tx, ty)


# ------------------------------------------------------------------ writers
class Out:
    def __init__(self, root: Path):
        self.root = root
        self.written: list[Path] = []

    def svg(self, rel: str, text: str) -> Path:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        self.written.append(path)
        return path

    def png(self, rel: str, svg_path: Path, w: int, h: int | None = None,
            opaque: bool = False) -> Path:
        h = h or w
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), str(svg_path),
                        "-o", str(path)], check=True)
        im = Image.open(path)
        im.load()
        if opaque:  # App Store, Play feature graphic: no alpha channel
            im = im.convert("RGB")
        # Deterministic, small PNGs: strip metadata, max compression.
        im.save(path, optimize=True)
        self.written.append(path)
        return path

    def ico(self, rel: str, sources: dict[int, Path]):
        path = self.root / rel
        imgs = [Image.open(p).convert("RGBA") for _, p in sorted(sources.items())]
        imgs[-1].save(path, format="ICO", sizes=[(s, s) for s in sorted(sources)],
                      append_images=imgs[:-1])
        self.written.append(path)


# -------------------------------------------------------------------- marks
COLOURWAYS = ("primary", "amber", "ink", "white")


def colour_for(product, way):
    return {"primary": PRODUCTS[product]["primary"], "amber": AMBER, "ink": INK,
            "white": WHITE}[way]


def file_colour(product, way):
    return PRODUCTS[product]["primary_name"] if way == "primary" else way


def build_marks(o: Out):
    for product in PRODUCTS:
        for size in ("full", "compact", "micro"):
            p = g.mark(product, size)
            for way in COLOURWAYS:
                o.svg(f"assets/marks/{product}-mark-{size}-{file_colour(product, way)}.svg",
                      svg_doc(100, 100, [(colour_for(product, way), p)], px=(512, 512)))


def build_moments(o: Out):
    for product in PRODUCTS:
        p = g.moment(product)
        for way in COLOURWAYS:
            o.svg(f"assets/moment/{product}-moment-{file_colour(product, way)}.svg",
                  svg_doc(100, 100, [(colour_for(product, way), p)], px=(512, 512)))


# ---------------------------------------------------------------- app icons
# Mark scale on a finished icon tile. Android shows the middle 72dp of a 108dp
# layer and a maskable icon keeps the middle 80%, so those layers are scaled to
# look the same size as the tile once a launcher has cropped them.
ICON_SCALE = 0.76
ANDROID_SCALE = ICON_SCALE * 72 / 108
MASKABLE_SCALE = ICON_SCALE * 0.8


def icon_mark(product, size="compact", scale=ICON_SCALE):
    off = (100 - 100 * scale) / 2
    return place(g.mark(product, size), scale, off, off)


def build_app_icons(o: Out):
    for product, meta in PRODUCTS.items():
        d = "assets/app-icons"
        light = o.svg(f"{d}/{product}-app-icon.svg",
                      svg_doc(100, 100, [(WHITE, icon_mark(product))], bg=meta["primary"],
                              px=(1024, 1024)))
        o.png(f"{d}/{product}-app-icon.png", light, 1024, opaque=True)
        dark = o.svg(f"{d}/{product}-app-icon-dark.svg",
                     svg_doc(100, 100, [(AMBER, icon_mark(product))], bg=INK, px=(1024, 1024)))
        o.png(f"{d}/{product}-app-icon-dark.png", dark, 1024, opaque=True)
        # iOS 18+ dark appearance slot: the mark alone on transparency; iOS
        # supplies the dark backdrop. (The flattened -dark icon above is for
        # places that need a finished dark tile, not this slot.)
        darkt = o.svg(f"{d}/{product}-ios-dark-transparent.svg",
                      svg_doc(100, 100, [(AMBER, icon_mark(product))], px=(1024, 1024)))
        o.png(f"{d}/{product}-ios-dark-transparent.png", darkt, 1024)
        # Android adaptive layers on the 108dp canvas, mark inside the 66dp
        # safe zone. Foreground and monochrome share one transform so they
        # never drift. Background is the flat primary colour (set as a hex in
        # flutter_launcher_icons, no file needed).
        a = icon_mark(product, scale=ANDROID_SCALE)
        fg = o.svg(f"{d}/{product}-android-foreground.svg",
                   svg_doc(100, 100, [(WHITE, a)], px=(1024, 1024)))
        o.png(f"{d}/{product}-android-foreground.png", fg, 1024)
        mono = o.svg(f"{d}/{product}-android-monochrome.svg",
                     svg_doc(100, 100, [("#000000", a)], px=(1024, 1024)))
        o.png(f"{d}/{product}-android-monochrome.png", mono, 1024)
        # Google Play listing icon: 512px, full-bleed square (Play masks it).
        o.png(f"{d}/{product}-play-store-512.png", light, 512, opaque=True)


# ---------------------------------------------------------------- favicons
def build_favicons(o: Out):
    d = "assets/favicon"
    for product, meta in PRODUCTS.items():
        pre = "" if product == "healthflare" else "innerflare-"
        micro = g.mark(product, "micro")
        # Tight but not cramped: the micro mark centred and scaled to 92% of
        # the artboard so it holds up at 16px.
        fav = o.svg(f"{d}/{pre}favicon.svg",
                    svg_doc(100, 100, [(meta["primary"], g.centred(micro, fit=92))],
                            px=(512, 512)))
        # PNG sizes are drawn on their own pixel grid (see pixel_fitted_micro).
        pngs = {}
        with tempfile.TemporaryDirectory() as tmp:
            for s in (16, 32, 48):
                src = Path(tmp) / f"{s}.svg"
                src.write_text(svg_doc(s, s, [(meta["primary"],
                                              g.pixel_fitted_micro(product, s))]))
                pngs[s] = o.png(f"{d}/{pre}favicon-{s}.png", src, s)
        o.ico(f"{d}/{pre}favicon.ico", pngs)
        o.written.remove(pngs[48])
        pngs[48].unlink()  # only used inside the .ico
        tile = o.svg(f"{d}/{pre}icon-tile.svg",
                     svg_doc(100, 100, [(WHITE, icon_mark(product))], bg=meta["primary"]))
        o.png(f"{d}/{pre}apple-touch-icon-180.png", tile, 180, opaque=True)
        o.png(f"{d}/{pre}icon-192.png", tile, 192, opaque=True)
        o.png(f"{d}/{pre}icon-512.png", tile, 512, opaque=True)
        # Maskable: Android may crop to a circle of 80% diameter; keep the
        # mark well inside it.
        mask = o.svg(f"{d}/{pre}icon-maskable.svg",
                     svg_doc(100, 100, [(WHITE, icon_mark(product, scale=MASKABLE_SCALE))],
                             bg=meta["primary"]))
        o.png(f"{d}/{pre}icon-maskable-512.png", mask, 512, opaque=True)
        tile.unlink(); o.written.remove(tile)
        mask.unlink(); o.written.remove(mask)


# ------------------------------------------------------------------ lockups
def lockup(product, kind, mark_fill, text_fill, size=100.0):
    """Returns (w, h, layers). size = wordmark font size in output units.

    Horizontal: compact mark at 1.3x the wordmark cap height, gap 25% of the
    mark width, mark centred on the cap height. Stacked: full mark above,
    centred. Inner Flare adds the "by Health Flare" endorsement under its
    name."""
    faces()
    meta = PRODUCTS[product]
    word, wadv, cap = FRAUNCES.path(meta["name"], size)
    endorse = None
    if meta.get("endorse"):
        endorse, eadv, ecap = DMSANS.path(meta["endorse"], size * 0.36)
    if kind == "horizontal":
        m = g.mark(product, "compact")
        x0, y0, x1, y1 = g.bounds(m)
        s = 1.3 * cap / (y1 - y0)
        mw, mh = (x1 - x0) * s, (y1 - y0) * s
        gap = 0.25 * mw
        # text block: cap top at 0, baseline at cap
        text_h = cap
        block = [place(word, 1, 0, cap)]
        if endorse is not None:
            line = cap * 0.55
            block.append(place(endorse, 1, 0, cap + line + ecap))
            text_h = cap + line + ecap
        top = min(0.0, (text_h - mh) / 2) if endorse is not None else (cap - mh) / 2
        # centre mark on the cap height of the name (not the whole block)
        my = (cap - mh) / 2
        mark_p = place(m, s, -x0 * s, -y0 * s + my)
        text_p = g.union(*[place(b, 1, mw + gap, 0) for b in block])
        layers = [(mark_fill, mark_p), (text_fill, text_p)]
    else:
        m = g.mark(product, "full")
        x0, y0, x1, y1 = g.bounds(m)
        s = 2.1 * cap / (y1 - y0)
        mw, mh = (x1 - x0) * s, (y1 - y0) * s
        gap = 0.25 * mw
        width = max(mw, wadv, eadv if endorse is not None else 0)
        mark_p = place(m, s, (width - mw) / 2 - x0 * s, -y0 * s)
        parts = [place(word, 1, (width - wadv) / 2, mh + gap + cap)]
        if endorse is not None:
            parts.append(place(endorse, 1, (width - eadv) / 2,
                               mh + gap + cap + cap * 0.55 + ecap))
        layers = [(mark_fill, mark_p), (text_fill, g.union(*parts))]
    # tight viewBox around the ink
    allp = g.union(*[p for _, p in layers])
    bx0, by0, bx1, by1 = g.bounds(allp)
    layers = [(f, place(p, 1, -bx0, -by0)) for f, p in layers]
    return bx1 - bx0, by1 - by0, layers


LOCKUP_WAYS = {
    # name: (mark colour, text colour)  — one ground per composition
    "primary": (None, INK),   # mark in product colour, name in Ink: on Dawn/Sand
    "ink": (INK, INK),        # one colour, print/Sand
    "white": (WHITE, WHITE),  # on Sunrise / Rose / photos
    "dusk": (AMBER, DAWN),    # on Ink
}


def build_lockups(o: Out):
    for product, meta in PRODUCTS.items():
        for kind in ("horizontal", "stacked"):
            for way, (mf, tf) in LOCKUP_WAYS.items():
                w, h, layers = lockup(product, kind, mf or meta["primary"], tf)
                name = meta["primary_name"] if way == "primary" else way
                o.svg(f"assets/lockups/{product}-lockup-{kind}-{name}.svg",
                      svg_doc(w, h, layers, px=(w * 4, h * 4)))


# ------------------------------------------------------- wide moment + social
def wide_moment(product, W, H, cx, horizon_y, scale):
    """The moment for wide formats: sun/flame, arc and reflections scale
    uniformly; the horizon runs the full canvas width."""
    p = g.moment(product, horizon=False)
    # moment horizon (on the 100 artboard) sits at y 59..65
    ty = horizon_y - 59 * scale
    tx = cx - 50 * scale
    body = place(p, scale, tx, ty)
    horizon = g.rect(0, horizon_y, W, 6 * scale)
    return g.union(body, horizon)


SCHEMES = {
    # scheme: (ground, mark/graphic colour, text, secondary text)
    "dawn": (DAWN, SUNRISE, INK, SLATE),
    "sunrise": (SUNRISE, WHITE, WHITE, WHITE),
    "dusk": (INK, AMBER, DAWN, "#D9CFC4"),
    "rose": (ROSE, WHITE, WHITE, WHITE),
    "rose-dawn": (DAWN, ROSE, INK, SLATE),
}


def card(W, H, product, scheme, tagline, org=False):
    """Lockup + one line of copy, centred, with the moment's horizon and
    reflections as a quiet base. For share cards and repo previews."""
    faces()
    ground, gfill, tfill, sfill = SCHEMES[scheme]
    lw, lh, layers = lockup(product, "horizontal", gfill, tfill, size=H * 0.155)
    tag, tadv, tcap = DMSANS.path(tagline, H * 0.058)
    gap = H * 0.07
    block_h = lh + gap + tcap
    top = H * 0.40 - block_h / 2
    out = [(f, place(p, 1, (W - lw) / 2, top)) for f, p in layers]
    out.append((sfill, place(tag, 1, (W - tadv) / 2, top + lh + gap + tcap)))
    # Base: horizon edge to edge with the two tapering reflections.
    hy = H * 0.78
    unit = H * 0.012
    base = g.union(
        g.rect(0, hy, W, unit * 1.6),
        g.rrect(W / 2 - W * 0.16, hy + unit * 4.2, W * 0.32, unit * 1.4, unit * 0.7),
        g.rrect(W / 2 - W * 0.08, hy + unit * 7.6, W * 0.16, unit * 1.4, unit * 0.7),
    )
    out.append((gfill, base))
    return svg_doc(W, H, out, bg=ground, px=(W, H))


def avatar(product_or_org, scheme, W=1000):
    """Square avatar, safe for a circular crop: the mark sits inside the
    inscribed circle with room to spare."""
    ground, gfill, _, _ = SCHEMES[scheme]
    product = "healthflare" if product_or_org == "org" else product_or_org
    m = g.centred(g.mark(product, "compact"), box=W, fit=W * 0.5)
    return svg_doc(W, W, [(gfill, m)], bg=ground, px=(W, W))


def header(product, scheme, W, H, cx_frac=0.5):
    ground, gfill, _, _ = SCHEMES[scheme]
    scale = H * 0.0085
    p = wide_moment(product, W, H, W * cx_frac, H * 0.56, scale)
    return svg_doc(W, H, [(gfill, p)], bg=ground, px=(W, H))


def build_social(o: Out):
    d = "assets/social"
    # Avatars. Org: the Health Flare mark on Dawn, so the organisation is
    # distinct from the Health Flare app (whose avatar is its app icon tile).
    for name, scheme in (("org", "dawn"), ("org", "dusk")):
        s = o.svg(f"{d}/avatars/{name}-avatar-{scheme}.svg", avatar(name, scheme))
        o.png(f"{d}/avatars/{name}-avatar-{scheme}-1000.png", s, 1000, opaque=True)
        o.png(f"{d}/avatars/{name}-avatar-{scheme}-400.png", s, 400, opaque=True)
    for product in PRODUCTS:
        src = ROOT / "assets/app-icons" if o.root == ROOT else o.root / "assets/app-icons"
        icon = src / f"{product}-app-icon.svg"
        o.png(f"{d}/avatars/{product}-avatar-1000.png", icon, 1000, opaque=True)
        o.png(f"{d}/avatars/{product}-avatar-400.png", icon, 400, opaque=True)

    # Profile headers (org account). Bluesky 3000x1000; Mastodon and X
    # 1500x500. Moment sits right of centre: the avatar overlaps the
    # lower left on most clients.
    for scheme in ("dawn", "dusk"):
        for (W, H, label) in ((3000, 1000, "bluesky-3000x1000"),
                              (1500, 500, "mastodon-x-1500x500")):
            s = o.svg(f"{d}/headers/org-header-{scheme}-{label}.svg",
                      header("healthflare", scheme, W, H, cx_frac=0.6))
            o.png(f"{d}/headers/org-header-{scheme}-{label}.png", s, W, H, opaque=True)

    # Open Graph share cards (1200x630) for the website.
    for name, product, scheme, tag in (
        ("healthflare", "healthflare", "dawn", PRODUCTS["healthflare"]["tagline"]),
        ("innerflare", "innerflare", "rose-dawn", PRODUCTS["innerflare"]["tagline"]),
    ):
        s = o.svg(f"{d}/og/{name}-og-1200x630.svg", card(1200, 630, product, scheme, tag))
        o.png(f"{d}/og/{name}-og-1200x630.png", s, 1200, 630, opaque=True)

    # GitHub repository social previews (1280x640).
    for repo, product, scheme, tag in (
        ("app", "healthflare", "dawn", PRODUCTS["healthflare"]["tagline"]),
        ("InnerFlare", "innerflare", "rose-dawn", PRODUCTS["innerflare"]["tagline"]),
        ("website", "healthflare", "dawn", "healthflare.org"),
        ("brand", "healthflare", "dusk", "Brand system"),
        ("dotgithub", "healthflare", "dawn", ORG_TAGLINE),
    ):
        s = o.svg(f"{d}/github/{repo}-social-preview-1280x640.svg",
                  card(1280, 640, product, scheme, tag))
        o.png(f"{d}/github/{repo}-social-preview-1280x640.png", s, 1280, 640, opaque=True)

    # README banner for the app repo: the moment, centred.
    s = o.svg(f"{d}/github/app-readme-banner-1200x400.svg",
              header("healthflare", "dawn", 1200, 400))
    o.png(f"{d}/github/app-readme-banner-1200x400.png", s, 1200, 400, opaque=True)

    # Google Play feature graphic (1024x500): lockup only, white on the
    # product colour. Play overlays a play button on video listings, so keep
    # it centred and calm.
    for product, scheme in (("healthflare", "sunrise"), ("innerflare", "rose")):
        ground, gfill, tfill, _ = SCHEMES[scheme]
        lw, lh, layers = lockup(product, "horizontal", gfill, tfill, size=88)
        W, H = 1024, 500
        out = [(f, place(p, 1, (W - lw) / 2, (H - lh) / 2)) for f, p in layers]
        s = o.svg(f"{d}/play/{product}-feature-graphic-1024x500.svg",
                  svg_doc(W, H, out, bg=ground, px=(W, H)))
        o.png(f"{d}/play/{product}-feature-graphic-1024x500.png", s, W, H, opaque=True)


# --------------------------------------------------------------- top level
def build(root: Path):
    o = Out(root)
    build_marks(o)
    build_moments(o)
    build_app_icons(o)
    build_favicons(o)
    build_lockups(o)
    build_social(o)
    return o.written


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="rebuild into a temp dir and fail if assets/ is stale")
    args = ap.parse_args()
    if not args.check:
        files = build(ROOT)
        print(f"wrote {len(files)} files")
        return
    with tempfile.TemporaryDirectory() as tmp:
        files = build(Path(tmp))
        stale = []
        for f in files:
            rel = f.relative_to(tmp)
            if f.suffix == ".svg" and not filecmp.cmp(f, ROOT / rel, shallow=False):
                stale.append(str(rel))
            elif not (ROOT / rel).exists():
                stale.append(str(rel))
        if stale:
            print("stale or missing:\n  " + "\n  ".join(stale))
            sys.exit(1)
        print(f"ok: {len(files)} files match")


if __name__ == "__main__":
    main()
