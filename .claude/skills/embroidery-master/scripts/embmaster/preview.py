"""Realistic thread preview drawn from the needle points of a stitch file.

Each stitch is drawn in sewing order as a strand: a soft dark edge, a body whose brightness depends on the
angle between the thread and the light (which is why differently angled fills read as different tones on
real embroidery), a highlight down the middle, and a small dimple where the needle goes in.
"""
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from . import hoops, metrics, stitchio, threads

THREAD_MM = 0.38
LIGHT_DEG = 125.0     # light comes from the upper left


def _fabric(w, h, color, ppmm, seed=7):
    """Plain-weave texture: two crossed sets of soft stripes plus fine grain."""
    rng = np.random.default_rng(seed)
    base = np.asarray(color, dtype=np.float32)
    pitch = max(2.0, 0.45 * ppmm)
    x = np.arange(w, dtype=np.float32)[None, :]
    y = np.arange(h, dtype=np.float32)[:, None]
    wx = np.sin(2 * np.pi * x / pitch)
    wy = np.sin(2 * np.pi * y / pitch)
    weave = 0.5 * (wx * np.sign(np.sin(2 * np.pi * y / (2 * pitch))) + wy * np.sign(np.sin(2 * np.pi * x / (2 * pitch))))
    grain = rng.normal(0, 1, (h, w)).astype(np.float32)
    lum = 1.0 + 0.022 * weave + 0.012 * grain
    img = np.clip(base[None, None, :] * lum[..., None], 0, 255).astype(np.uint8)
    return Image.fromarray(img, "RGB")


def _shade(rgb, k):
    return tuple(int(max(0, min(255, c * k))) for c in rgb)


def _mix(rgb, other, t):
    return tuple(int(c * (1 - t) + o * t) for c, o in zip(rgb, other))


def _font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    try:
        return ImageFont.load_default(size)
    except TypeError:
        return ImageFont.load_default()


def render(design, out, px_per_mm=None, fabric_color=(233, 228, 216), hoop=None, plain=False, jumps=False,
           zoom=None, upto=None, sheet=False, margin_mm=6.0, max_side=1800):
    x0, y0, x1, y1 = design.bounds
    if zoom:
        zx, zy, zw, zh = zoom
        x0, y0 = x0 + zx, y0 + zy
        x1, y1 = x0 + zw, y0 + zh
        margin_mm = 0.0
    field = None
    if hoop and not zoom:
        _, hw, hh = hoop
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        field = (cx - hw / 2, cy - hh / 2, cx + hw / 2, cy + hh / 2)
        x0, y0, x1, y1 = min(x0, field[0]), min(y0, field[1]), max(x1, field[2]), max(y1, field[3])
    x0 -= margin_mm; y0 -= margin_mm; x1 += margin_mm; y1 += margin_mm
    wmm, hmm = x1 - x0, y1 - y0
    if px_per_mm is None:
        px_per_mm = max(6.0, min(40.0, max_side / max(wmm, hmm)))
    ss = 3 if px_per_mm < 12 else 2
    s = px_per_mm * ss
    W, H = int(math.ceil(wmm * s)), int(math.ceil(hmm * s))
    if W * H > 180e6:
        raise ValueError("preview would be %dx%d px; lower --px-per-mm" % (W // ss, H // ss))

    img = _fabric(W, H, fabric_color, s)
    draw = ImageDraw.Draw(img, "RGBA")
    tw = max(1.0, THREAD_MM * s)
    light = math.radians(LIGHT_DEG)

    if field:
        fx0, fy0, fx1, fy1 = [(v - o) * s for v, o in zip(field, (x0, y0, x0, y0))]
        draw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=6 * s, outline=(90, 90, 90, 150), width=max(2, int(0.35 * s)))

    drawn = 0
    last_end = None
    for run in design.runs:
        rgb = design.colors[run.color] if run.color < len(design.colors) else (60, 60, 60)
        pts = [((px - x0) * s, (py - y0) * s) for px, py in run.points]
        if jumps and last_end is not None and not run.trimmed_before:
            draw.line([last_end, pts[0]], fill=_shade(rgb, 0.8) + (150,), width=max(1, int(tw * 0.5)))
        dark = _shade(rgb, 0.42)
        for i in range(len(pts) - 1):
            if upto is not None and drawn >= upto:
                break
            a, b = pts[i], pts[i + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            drawn += 1
            if L < 0.2:
                continue
            if plain:
                draw.line([a, b], fill=rgb + (255,), width=max(1, int(round(tw * 0.7))))
                continue
            ang = math.atan2(dy, dx)
            sheen = abs(math.sin(ang - light))            # brightest when the strand lies across the light
            k = 0.80 + 0.30 * sheen
            body = _shade(rgb, k)
            draw.line([a, b], fill=dark + (120,), width=int(round(tw * 1.45)))
            # pull the visible strand in slightly at both ends, where it dives into the fabric
            t = min(0.5, 0.18 * tw / L)
            a2 = (a[0] + dx * t, a[1] + dy * t)
            b2 = (b[0] - dx * t, b[1] - dy * t)
            draw.line([a2, b2], fill=body + (255,), width=int(round(tw)))
            hi = _mix(body, (255, 255, 255), 0.22 + 0.25 * sheen)
            nx, ny = -dy / L, dx / L
            off = tw * 0.14 * (1 if (nx * math.cos(light) + ny * math.sin(light)) < 0 else -1)
            draw.line([(a2[0] + nx * off, a2[1] + ny * off), (b2[0] + nx * off, b2[1] + ny * off)],
                      fill=hi + (200,), width=max(1, int(round(tw * 0.3))))
            r = tw * 0.36
            draw.ellipse([b[0] - r, b[1] - r, b[0] + r, b[1] + r], fill=_shade(rgb, 0.5) + (110,))
        last_end = pts[-1]
        if upto is not None and drawn >= upto:
            break

    img = img.resize((W // ss, H // ss), Image.LANCZOS)
    if not plain:
        img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=60, threshold=2))
    if sheet:
        img = _add_sheet(img, design)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    return dict(out=str(out), width_px=img.width, height_px=img.height, px_per_mm=round(px_per_mm, 2), stitches_drawn=drawn)


def _add_sheet(img, design):
    """Legend under the picture: size, counts, and the threads in sewing order."""
    pad = 24
    fs = max(16, img.width // 60)
    font, bold = _font(fs), _font(int(fs * 1.25))
    rows = []
    use = metrics.thread_use(design)
    for i, c in enumerate(design.colors):
        n = threads.nearest(c, "janome")
        rows.append((c, "%d. %s  %s %s  %.1f m" % (i + 1, metrics.rgb_hex(c), n["number"], n["name"], use[i] if i < len(use) else 0)))
    cols = 2 if len(rows) > 5 else 1
    per = int(math.ceil(len(rows) / cols))
    line = int(fs * 1.7)
    h = pad * 2 + int(fs * 2.2) + per * line
    sheet = Image.new("RGB", (img.width, img.height + h), (250, 250, 248))
    sheet.paste(img, (0, 0))
    d = ImageDraw.Draw(sheet)
    y = img.height + pad
    d.text((pad, y), "%.1f x %.1f mm   %d stitches   %d thread change(s)   %d trims   ~%s min" % (
        design.width, design.height, design.stitch_count, design.color_changes + design.stops, design.trim_count,
        metrics.sewing_minutes(design)), fill=(30, 30, 30), font=bold)
    y += int(fs * 2.2)
    colw = (img.width - 2 * pad) // cols
    for i, (c, text) in enumerate(rows):
        cx = pad + (i // per) * colw
        cy = y + (i % per) * line
        d.rounded_rectangle([cx, cy, cx + fs * 1.6, cy + fs * 1.15], radius=4, fill=tuple(c), outline=(120, 120, 120))
        d.text((cx + fs * 2.1, cy - 1), text, fill=(40, 40, 40), font=font)
    return sheet


def main(a):
    d = stitchio.load(a.file)
    out = a.out or str(Path(a.file).with_suffix("")) + "-preview.png"
    zoom = [float(v) for v in a.zoom.split(",")] if a.zoom else None
    hp = hoops.parse_hoop(a.hoop) if a.hoop else None
    r = render(d, out, px_per_mm=a.px_per_mm, fabric_color=metrics.hex_rgb(a.fabric_color), hoop=hp, plain=a.plain,
               jumps=a.jumps, zoom=zoom, upto=a.upto, sheet=a.sheet)
    print("%s  %dx%d px at %s px/mm" % (r["out"], r["width_px"], r["height_px"], r["px_per_mm"]))
    return 0
