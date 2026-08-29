# Arcanum favicon — `favicon.svg` and how to rasterize

`favicon.svg` is the **source of truth**: a clean stylised "A" / arcane-peak glyph.
It draws with `currentColor`, so it tints to a site's accent when you set `color`
on its parent (the header brand mark does exactly this). On its own it falls back
to the hub blue `#1565c0`.

## What to ship per site
| File | Purpose | How |
|---|---|---|
| `favicon.svg` | modern browsers, scalable, accent-tintable | link directly (below) |
| `favicon.ico` | legacy / address-bar / bookmarks (16+32+48) | rasterize (below) |
| `apple-touch-icon.png` | iOS home-screen (180×180) | rasterize (below) |

```html
<link rel="icon" href="/static/_shared/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/static/_shared/favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="/static/_shared/apple-touch-icon.png">
```

## Rasterization (build step — NOT committed as binary here)
The binary rasters are **intentionally not fabricated**. Generate them with a
build step from the SVG. Two equivalent toolchains:

### Option A — `rsvg-convert` + ImageMagick (recommended)
```bash
cd deploy/_shared/arcanum-site-kit/v1/favicon

# apple-touch-icon (180×180, opaque background recommended for iOS)
rsvg-convert -w 180 -h 180 -b "#0e1116" favicon.svg -o apple-touch-icon.png

# multi-resolution .ico (16/32/48)
for s in 16 32 48; do rsvg-convert -w $s -h $s favicon.svg -o _f_$s.png; done
magick _f_16.png _f_32.png _f_48.png favicon.ico
rm _f_16.png _f_32.png _f_48.png
```

### Option B — Inkscape + ImageMagick
```bash
inkscape favicon.svg -w 180 -h 180 -o apple-touch-icon.png
for s in 16 32 48; do inkscape favicon.svg -w $s -h $s -o _f_$s.png; done
magick _f_*.png favicon.ico && rm _f_*.png
```

### Per-site accent tint (optional)
The favicon is monochrome `currentColor`. To bake a site's accent into the
raster, pre-substitute the color before rasterizing (SVG stays the shared source):
```bash
sed 's/#1565c0/#b8860b/g; s/currentColor/#b8860b/g' favicon.svg > _tinted.svg
rsvg-convert -w 180 -h 180 -b "#0e1116" _tinted.svg -o apple-touch-icon.png && rm _tinted.svg
```
Most sites can skip this — the SVG `<link rel="icon">` already tints live via
`currentColor`, and the `.ico` fallback in hub-blue is fine.

> Offline rule: rasterize locally at build/deploy time. Do **not** pull icons
> from a CDN or an online favicon generator.
