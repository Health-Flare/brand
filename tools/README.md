# tools/

`build.py` writes every file under `assets/` from the construction in
`geometry.py`. Edit the geometry or the build script, never an exported
file: the next build overwrites hand edits.

## Setup

Needs Python 3.9+ and `rsvg-convert` (`brew install librsvg`).

```sh
python3 -m venv ~/.venvs/hf-brand
~/.venvs/hf-brand/bin/pip install -r tools/requirements.txt
```

## Use

```sh
~/.venvs/hf-brand/bin/python tools/build.py          # rebuild assets/
~/.venvs/hf-brand/bin/python tools/build.py --check  # fail if assets/ is stale
```

Run `--check` before opening a PR. It rebuilds into a temp dir and
compares every SVG byte for byte, and checks every raster exists.

## What it guarantees

- SVGs are plain filled paths: no clipPaths, masks, strokes, ids or
  embedded fonts. They render the same everywhere and can be inlined
  several to a page without id collisions.
- Text in lockups and social graphics is outlined from the fonts in
  `tools/fonts/` (Fraunces Medium for the wordmark, DM Sans for
  secondary lines; both OFL, licences alongside).
- Rasters are rendered from the SVG next to them, so they can't drift.
  Store-facing images (App Store, Play, share cards) have no alpha
  channel.
- Favicon PNGs are drawn on their own pixel grid so the horizon cut stays
  a clean row at 16px.

## Where things are defined

| Thing | Where |
|---|---|
| Sun, flame, optical sizes, moment | `geometry.py` |
| Palette, copy (taglines), schemes | top of `build.py` |
| Lockup proportions | `lockup()` in `build.py` |
| Social, store and share sizes | `build_social()` in `build.py` |
