"""Nearest thread on the Janome (JEF) and Brother (PES/PEC) charts."""
import json

from .metrics import hex_rgb, rgb_hex


def chart(name):
    if name == "janome":
        from pyembroidery import EmbThreadJef as m
    else:
        from pyembroidery import EmbThreadPec as m
    out = []
    for i, t in enumerate(m.get_thread_set()):
        if t is None:
            continue
        out.append(dict(index=i, name=t.description, number=str(t.catalog_number), brand=t.brand,
                        rgb=(t.get_red(), t.get_green(), t.get_blue())))
    return out


def _lab(rgb):
    def f(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in rgb)
    x = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883

    def g2(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116
    fx, fy, fz = g2(x), g2(y), g2(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(a, b):
    la, lb = _lab(a), _lab(b)
    return sum((p - q) ** 2 for p, q in zip(la, lb)) ** 0.5


def nearest(rgb, chart_name="janome"):
    best = min(chart(chart_name), key=lambda t: delta_e(rgb, t["rgb"]))
    return dict(best, hex=rgb_hex(best["rgb"]), delta_e=round(delta_e(rgb, best["rgb"]), 1))


def main(a):
    colors = [hex_rgb(c) for c in a.colors]
    if a.file:
        from . import stitchio
        colors = stitchio.load(a.file).colors
    rows = []
    for i, c in enumerate(colors):
        n = nearest(c, a.chart)
        rows.append(dict(order=i + 1, color=rgb_hex(c), thread=n["name"], number=n["number"], brand=n["brand"],
                         thread_color=n["hex"], delta_e=n["delta_e"]))
    if a.json:
        print(json.dumps(rows, indent=2))
    else:
        for r in rows:
            print("%2d  %s -> %-6s %-3s %-22s %s  (dE %s)" % (r["order"], r["color"], r["brand"], r["number"], r["thread"], r["thread_color"], r["delta_e"]))
    return 0
