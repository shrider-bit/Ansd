"""Numbers measured straight from needle points: density grids, stitch lengths, thread use."""
import math

import numpy as np

from .stitchio import stitch_lengths


def segments(design):
    """All sewn segments as an (N, 4) array x0,y0,x1,y1 in mm."""
    parts = []
    for r in design.runs:
        p = np.asarray(r.points, dtype=float)
        if len(p) >= 2:
            parts.append(np.hstack([p[:-1], p[1:]]))
    return np.vstack(parts) if parts else np.zeros((0, 4))


def density_grids(design, cell=1.0, pad=2.0):
    """Returns dict(thread, needle, x0, y0, cell).

    thread: mm of thread laid per mm2 in each cell (a single full-cover layer of 40 wt is ~2.5-4.5).
    needle: needle penetrations per mm2, smoothed over ~1.5 mm so a single stacked point does not dominate.
    """
    from scipy import ndimage
    segs = segments(design)
    x0, y0, x1, y1 = design.bounds
    x0 -= pad; y0 -= pad; x1 += pad; y1 += pad
    nx = max(1, int(math.ceil((x1 - x0) / cell)))
    ny = max(1, int(math.ceil((y1 - y0) / cell)))
    thread = np.zeros((ny, nx))
    needle = np.zeros((ny, nx))
    if len(segs):
        d = segs[:, 2:] - segs[:, :2]
        L = np.hypot(d[:, 0], d[:, 1])
        step = cell / 4.0
        n = np.maximum(1, np.ceil(L / step).astype(int))
        # sample every segment at its midpoints of n equal pieces, each carrying L/n of thread
        idx = np.repeat(np.arange(len(segs)), n)
        k = np.concatenate([np.arange(c) for c in n]) if len(n) else np.zeros(0)
        t = (k + 0.5) / n[idx]
        px = segs[idx, 0] + d[idx, 0] * t
        py = segs[idx, 1] + d[idx, 1] * t
        w = (L / n)[idx]
        ix = np.clip(((px - x0) / cell).astype(int), 0, nx - 1)
        iy = np.clip(((py - y0) / cell).astype(int), 0, ny - 1)
        np.add.at(thread, (iy, ix), w)
        ex = np.clip(((segs[:, 2] - x0) / cell).astype(int), 0, nx - 1)
        ey = np.clip(((segs[:, 3] - y0) / cell).astype(int), 0, ny - 1)
        np.add.at(needle, (ey, ex), 1.0)
    area = cell * cell
    thread /= area
    needle /= area
    k = max(1, int(round(1.5 / cell)))
    if k > 1:
        needle = ndimage.uniform_filter(needle, size=k, mode="constant")
        thread = ndimage.uniform_filter(thread, size=k, mode="constant")
    return dict(thread=thread, needle=needle, x0=x0, y0=y0, cell=cell)


def hotspots(grid, x0, y0, cell, level, limit=6):
    """Connected regions above `level`: [(peak, cx_mm, cy_mm, area_mm2)], worst first."""
    from scipy import ndimage
    mask = grid > level
    if not mask.any():
        return []
    lab, n = ndimage.label(mask)
    out = []
    for i in range(1, n + 1):
        ys, xs = np.nonzero(lab == i)
        peak = float(grid[ys, xs].max())
        j = int(np.argmax(grid[ys, xs]))
        out.append((peak, x0 + (xs[j] + 0.5) * cell, y0 + (ys[j] + 0.5) * cell, len(xs) * cell * cell))
    out.sort(reverse=True)
    return out[:limit]


def length_stats(design):
    L = []
    for r in design.runs:
        L.extend(stitch_lengths(r))
    if not L:
        return dict(count=0, max=0.0, mean=0.0, median=0.0, tiny=0, long=0, total=0.0)
    a = np.asarray(L)
    return dict(count=int(len(a)), max=float(a.max()), mean=float(a.mean()), median=float(np.median(a)),
                tiny=int((a < 0.3).sum()), under_half=int((a < 0.5).sum()), long=int((a > 7.05).sum()),
                very_long=int((a > 12.1).sum()), total=float(a.sum()))


def thread_use(design):
    """Top-thread length per colour block in metres, with a 5 % allowance for take-up; bobbin is roughly a third."""
    per = {}
    for r in design.runs:
        per[r.color] = per.get(r.color, 0.0) + sum(stitch_lengths(r))
    return [round(per.get(i, 0.0) * 1.05 / 1000.0, 2) for i in range(len(design.colors))]


def sewing_minutes(design, spm=600):
    """Rough machine time: stitches at `spm`, 8 s per trim, 45 s per thread change."""
    return round(design.stitch_count / float(spm) + design.trim_count * 8 / 60.0
                 + (design.color_changes + design.stops) * 45 / 60.0, 1)


def rgb_hex(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


def hex_rgb(s):
    s = s.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))
