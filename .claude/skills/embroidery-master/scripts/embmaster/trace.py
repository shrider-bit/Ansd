"""Picture -> embroidery objects (`emb image`).

The picture is reduced to a few flat thread colours, cleaned, turned into smooth shapes in millimetres, and each
shape gets the stitch a digitizer would give it:

  wide areas    tatami fill with underlay, stitch angle varied so neighbours catch the light differently
  narrow areas  satin columns (through the verified planner), falling back to a fill when no plan checks out
  specks        dropped: anything under --min-area-mm2 cannot be sewn cleanly

Colours sew largest first so details and outlines land on top, and every fill reaches a little way under the
shapes sewn after it, so no fabric shows between them when the stitches pull in.

This is a first draft, the way auto-digitizing always is. Look at the region map and the preview, then refine
objects with `emb style`.
"""
import json
import math
from pathlib import Path

import numpy as np
import shapely
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from scipy import ndimage as ndi
from shapely import affinity
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from . import fabrics, metrics, svgdoc, threads

BG, UNKNOWN = -1, -2
DETAIL = {
    "low": dict(smooth_mm=0.5, median=5, k0=10),
    "medium": dict(smooth_mm=0.3, median=3, k0=12),
    "high": dict(smooth_mm=0.15, median=3, k0=14),
}
SATIN_MAX_MM = 7.0      # widest satin stitch before it snags; wider shapes are filled
SATIN_MIN_MM = 1.0      # narrowest column a needle can form cleanly
UNDERLAP_MM = 0.35      # how far a fill reaches under the shapes sewn after it
FILL_ANGLES = (45, 135, 20, 110, 70, 160)


# ---------------------------------------------------------------- loading

def _raster_svg(path, max_px=1600):
    """Flat-colour rendering of an SVG (fills and strokes, no gradients or filters): enough to pick up a logo."""
    from svgelements import SVG as SE, Line, Move, Close, Path as SPath, Shape

    svg = SE.parse(str(path), reify=True)
    shapes = [e for e in svg.elements() if isinstance(e, Shape)]
    boxes = [b for b in (s.bbox() for s in shapes) if b]
    if not boxes:
        raise ValueError("%s has no drawable shapes" % path)
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
    k = max_px / max(x1 - x0, y1 - y0, 1e-6)
    pad = 4
    size = (int((x1 - x0) * k) + 2 * pad, int((y1 - y0) * k) + 2 * pad)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))

    def pts_of(sub):
        out = []
        for seg in sub:
            if isinstance(seg, Move):
                continue
            n = 1 if isinstance(seg, (Line, Close)) else 14
            for i in range(n + 1):
                p = seg.point(i / n)
                out.append(((p.x - x0) * k + pad, (p.y - y0) * k + pad))
        return out

    for s in shapes:
        path_ = SPath(s)
        subs = [pts_of(sub) for sub in path_.as_subpaths()]
        subs = [p for p in subs if len(p) >= 2]
        fill, stroke = s.fill, s.stroke
        if fill is not None and fill.value is not None and (fill.opacity is None or fill.opacity > 0.3):
            mask = Image.new("1", size, 0)
            for p in subs:
                if len(p) >= 3:
                    one = Image.new("1", size, 0)
                    ImageDraw.Draw(one).polygon(p, fill=1)
                    mask = ImageChops.logical_xor(mask, one)
            canvas.paste((fill.red, fill.green, fill.blue, 255), (0, 0), mask)
        if stroke is not None and stroke.value is not None and (s.stroke_width or 0) > 0:
            w = max(1, int(round(s.stroke_width * k)))
            d = ImageDraw.Draw(canvas)
            for p in subs:
                d.line(p, fill=(stroke.red, stroke.green, stroke.blue, 255), width=w, joint="curve")
    return canvas


def _load(path):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError("no such image: %s" % path)
    if path.suffix.lower() == ".svg":
        return _raster_svg(path), True
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGBA")
    if max(im.size) > 2400:
        im.thumbnail((2400, 2400), Image.LANCZOS)
    return im, False


# ---------------------------------------------------------------- background

def _background(arr, mode, tol=42.0):
    """Returns (background mask, enclosed background-coloured mask, info)."""
    rgb = arr[..., :3].astype(np.float32)
    transparent = arr[..., 3] < 128
    none = np.zeros(transparent.shape, bool)
    if mode == "none":
        return transparent, none, dict(kind="transparent" if transparent.any() else "none", color=None)
    ref = None
    if mode == "auto":
        if transparent.mean() > 0.01:
            return transparent, none, dict(kind="transparent", color=None)
        border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
        ref = np.median(border, axis=0)
        share = float((np.sqrt(((border - ref) ** 2).sum(axis=1)) < tol).mean())
        if share < 0.7:
            return transparent, none, dict(kind="none", color=None,
                                           note="the picture fills its frame, so nothing was treated as background; "
                                                "pass --background '#rrggbb' to drop a colour")
    else:
        ref = np.array(metrics.hex_rgb(mode), np.float32)
    cand = (np.sqrt(((rgb - ref) ** 2).sum(axis=2)) < tol) | transparent
    lab, _ = ndi.label(cand)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, edge[edge > 0])
    return bg, cand & ~bg, dict(kind="colour", color=metrics.rgb_hex(tuple(int(round(v)) for v in ref)))


# ---------------------------------------------------------------- colour

def _rgb2lab(rgb):
    c = np.asarray(rgb, np.float32) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    x = (0.4124 * c[..., 0] + 0.3576 * c[..., 1] + 0.1805 * c[..., 2]) / 0.95047
    y = 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
    z = (0.0193 * c[..., 0] + 0.1192 * c[..., 1] + 0.9505 * c[..., 2]) / 1.08883

    def f(t):
        return np.where(t > 0.008856, np.cbrt(t), 7.787 * t + 16.0 / 116.0)
    fx, fy, fz = f(x), f(y), f(z)
    return np.stack([116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)], axis=-1).astype(np.float32)


def _assign(px, cent):
    out = np.empty(len(px), np.int32)
    for i in range(0, len(px), 200000):
        chunk = px[i:i + 200000]
        d = ((chunk[:, None, :] - cent[None, :, :]) ** 2).sum(axis=2)
        out[i:i + 200000] = d.argmin(axis=1)
    return out


def _kmeans(px, k, iters=12):
    rng = np.random.default_rng(7)
    sub = px if len(px) <= 60000 else px[rng.choice(len(px), 60000, replace=False)]
    # farthest-first start: small accent colours (an eye, a tongue) get their own centre
    cent = [np.median(sub, axis=0)]
    d = ((sub - cent[0]) ** 2).sum(axis=1)
    for _ in range(1, k):
        i = int(d.argmax())
        if d[i] < 4.0:
            break
        cent.append(sub[i])
        d = np.minimum(d, ((sub - sub[i]) ** 2).sum(axis=1))
    cent = np.array(cent, np.float32)
    for _ in range(iters):
        a = _assign(sub, cent)
        new = np.array([sub[a == j].mean(axis=0) if (a == j).any() else cent[j] for j in range(len(cent))], np.float32)
        if np.abs(new - cent).max() < 0.2:
            cent = new
            break
        cent = new
    return cent


def _merge(cent, counts, max_colors, de_same=13.0, min_count=0.0):
    """Merge near-identical colours, then tiny ones, then the closest pairs until max_colors remain.
    Returns (centres, mapping old index -> new index)."""
    cent = [np.array(c, np.float64) for c in cent]
    counts = [float(c) for c in counts]
    members = [[i] for i in range(len(cent))]
    alive = [i for i in range(len(cent)) if counts[i] > 0]

    def join(i, j):
        w = counts[i] + counts[j]
        cent[i] = (cent[i] * counts[i] + cent[j] * counts[j]) / w
        counts[i] = w
        members[i] += members[j]
        alive.remove(j)

    while len(alive) > 1:
        best = None
        for ai, i in enumerate(alive):
            for j in alive[ai + 1:]:
                dd = float(np.linalg.norm(cent[i] - cent[j]))
                if best is None or dd < best[0]:
                    best = (dd, i, j)
        small = min(alive, key=lambda i: counts[i])
        if best[0] < de_same:
            i, j = (best[1], best[2]) if counts[best[1]] >= counts[best[2]] else (best[2], best[1])
            join(i, j)
        elif counts[small] < min_count:
            near = min((i for i in alive if i != small), key=lambda i: float(np.linalg.norm(cent[i] - cent[small])))
            join(near, small)
        elif len(alive) > max_colors:
            i, j = (best[1], best[2]) if counts[best[1]] >= counts[best[2]] else (best[2], best[1])
            join(i, j)
        else:
            break
    mapping = {}
    for new, i in enumerate(alive):
        for m in members[i]:
            mapping[m] = new
    return np.array([cent[i] for i in alive], np.float32), mapping


def _fill_unknown(L):
    unknown = L == UNKNOWN
    if not unknown.any():
        return L
    if unknown.all():
        return np.full_like(L, BG)
    idx = ndi.distance_transform_edt(unknown, return_distances=False, return_indices=True)
    return L[idx[0], idx[1]]


def _majority(L, n, size):
    if size < 3:
        return L
    best = np.full(L.shape, -1.0, np.float32)
    out = np.full(L.shape, BG, np.int32)
    for k in range(-1, n):
        s = ndi.uniform_filter((L == k).astype(np.float32), size=size, mode="nearest")
        take = s > best
        out[take] = k
        best[take] = s[take]
    return out


def _drop_small(L, n, min_px, also_bg=True):
    dropped = 0
    for k in list(range(n)) + ([BG] if also_bg else []):
        lab, cnt = ndi.label(L == k)
        if not cnt:
            continue
        area = ndi.sum(np.ones(L.shape, np.int32), lab, index=np.arange(1, cnt + 1))
        small = np.nonzero(area < min_px)[0] + 1
        if len(small):
            L[np.isin(lab, small)] = UNKNOWN
            if k != BG:
                dropped += len(small)
    return _fill_unknown(L), dropped


def _dissolve_fringe(L, cent, bg_lab, fringe_px):
    """Anti-aliasing leaves a thin rim of in-between colour where two colours meet. A rim is recognised by
    colour (it lies between two other colours) and by shape (it is only a few pixels wide), and is handed to
    its neighbours."""
    n = len(cent)
    refs = [(i, cent[i]) for i in range(n)]
    if bg_lab is not None:
        refs.append((BG, bg_lab))
    removed = 0
    for c in range(n):
        blend = False
        for ia in range(len(refs)):
            for ib in range(ia + 1, len(refs)):
                (ka, a), (kb, b) = refs[ia], refs[ib]
                if c in (ka, kb):
                    continue
                ab = b - a
                ln = float(np.dot(ab, ab))
                if ln < 25.0 ** 2:
                    continue
                t = float(np.dot(cent[c] - a, ab)) / ln
                if 0.12 < t < 0.88 and float(np.linalg.norm(cent[c] - (a + t * ab))) < 10.0:
                    blend = True
        if not blend:
            continue
        mask = L == c
        lab, cnt = ndi.label(mask)
        if not cnt:
            continue
        inner = ndi.binary_erosion(mask)
        idx = np.arange(1, cnt + 1)
        area = ndi.sum(mask, lab, index=idx)
        rim = ndi.sum(mask & ~inner, lab, index=idx)
        width = 2.0 * area / np.maximum(rim, 1.0)
        thin = idx[width < fringe_px]
        if len(thin):
            L[np.isin(lab, thin)] = UNKNOWN
            removed += len(thin)
    return _fill_unknown(L), removed


# ---------------------------------------------------------------- geometry

def _mask_polys(mask):
    """Pixel mask -> polygons in pixel units (one box per horizontal run, merged)."""
    h, w = mask.shape
    m = np.zeros((h, w + 2), np.int8)
    m[:, 1:-1] = mask
    d = np.diff(m, axis=1)
    ys, xs = np.nonzero(d == 1)
    _, xe = np.nonzero(d == -1)
    if not len(xs):
        return []
    u = shapely.union_all(shapely.box(xs, ys, xe, ys + 1))
    geoms = list(u.geoms) if isinstance(u, MultiPolygon) else [u]
    return [g for g in geoms if isinstance(g, Polygon) and not g.is_empty]


def _cut_corners(coords, cmax):
    """Chaikin corner cutting with a cap, so long straight edges and real corners keep their shape."""
    pts = np.asarray(coords[:-1], np.float64)
    n = len(pts)
    if n < 4:
        return coords
    nxt = np.roll(pts, -1, axis=0)
    seg = nxt - pts
    ln = np.maximum(np.hypot(seg[:, 0], seg[:, 1]), 1e-9)
    cut = np.minimum(0.25 * ln, cmax) / ln
    a = pts + seg * cut[:, None]
    b = nxt - seg * cut[:, None]
    out = np.empty((2 * n, 2))
    out[0::2], out[1::2] = a, b
    return np.vstack([out, out[:1]])


def _smooth(poly, ppm):
    p = poly.simplify(1.0, preserve_topology=True)
    for cmax in (0.4 * ppm, 0.2 * ppm):
        ext = _cut_corners(np.asarray(p.exterior.coords), cmax)
        holes = [_cut_corners(np.asarray(r.coords), cmax) for r in p.interiors]
        try:
            p = Polygon(ext, [h for h in holes if len(h) >= 4])
        except ValueError:
            break
    p = p.simplify(0.25, preserve_topology=True).buffer(0)
    if isinstance(p, MultiPolygon):
        p = max(p.geoms, key=lambda g: g.area)
    return p


def _half_width(poly):
    """Radius of the largest circle that fits inside: half the widest stitch a satin would need."""
    try:
        return float(shapely.maximum_inscribed_circle(poly, tolerance=0.05).length)
    except Exception:  # noqa: BLE001
        return poly.area / max(poly.length, 1e-6)


def _axis_angle(poly):
    """(angle of the long axis in degrees, elongation >= 1) from the outline's second moments."""
    xy = np.asarray(poly.exterior.coords)
    c = xy - xy.mean(axis=0)
    cov = np.cov(c.T)
    w, v = np.linalg.eigh(cov)
    major = v[:, int(w.argmax())]
    return math.degrees(math.atan2(-major[1], major[0])) % 180.0, float(math.sqrt(max(w.max(), 1e-9) / max(w.min(), 1e-9)))


def _path_d(poly, nd=2):
    def ring(coords):
        pts = list(coords)[:-1]
        return "M " + " L ".join("%.*f,%.*f" % (nd, x, nd, y) for x, y in pts) + " Z"
    return " ".join([ring(poly.exterior.coords)] + [ring(r.coords) for r in poly.interiors])


# ---------------------------------------------------------------- pipeline

def trace(image, design, hoop=None, width_mm=None, height_mm=None, at=None, colors=6, background="auto",
          min_area_mm2=1.5, detail="medium", outline="none", satin="auto", fabric=None, name=None,
          inner_background="keep", outline_color=None, map_path=None):
    from . import lettering

    opt = DETAIL[detail]
    tree, root = svgdoc.ensure(design, hoop, fabric)
    m = svgdoc.meta(root)
    fkey, fab = fabrics.get(fabric or m["fabric"])
    notes = []

    im, was_svg = _load(image)
    arr = np.asarray(im)
    bg, inner, bginfo = _background(arr, background)
    if bginfo.get("note"):
        notes.append(bginfo["note"])
    if inner_background == "drop":
        bg = bg | inner
    elif inner.sum() > 0.002 * inner.size:
        notes.append("areas enclosed by the artwork that have the background colour (%s) are sewn as a colour; "
                     "pass --inner-background drop to leave fabric showing there" % bginfo.get("color"))
    fg = ~bg
    if fg.sum() < 50:
        raise ValueError("nothing left after removing the background; try --background none")
    ys, xs = np.nonzero(fg)
    box = (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)
    im = im.crop(box)
    bgm = Image.fromarray((bg[box[1]:box[3], box[0]:box[2]] * 255).astype(np.uint8))
    sw, sh = im.size

    # finished size
    aspect = sw / sh
    if width_mm and height_mm:
        k = min(width_mm / sw, height_mm / sh)
        w_mm, h_mm = sw * k, sh * k
    elif width_mm:
        w_mm, h_mm = width_mm, width_mm / aspect
    elif height_mm:
        w_mm, h_mm = height_mm * aspect, height_mm
    else:
        room_w, room_h = m["width"] - 20.0, m["height"] - 20.0
        k = min(room_w / sw, room_h / sh)
        w_mm, h_mm = sw * k, sh * k
        notes.append("no size given: scaled to %.0f x %.0f mm to fit the %s hoop with a 10 mm margin" % (w_mm, h_mm, m["hoop"]))
    ppm = max(4.0, min(10.0, 2000.0 / max(w_mm, h_mm)))
    W, H = max(8, int(round(w_mm * ppm))), max(8, int(round(h_mm * ppm)))
    scale = W / sw
    if scale > 3.0 and not was_svg:
        notes.append("the picture is small for this size (%d px across for %.0f mm): edges will be soft. "
                     "A larger picture gives cleaner shapes." % (sw, w_mm))
    resample = Image.LANCZOS if scale < 1 else Image.BICUBIC
    rgb = im.convert("RGB").resize((W, H), resample)
    if opt["median"] and not was_svg:
        rgb = rgb.filter(ImageFilter.MedianFilter(opt["median"]))
    bgw = np.asarray(bgm.resize((W, H), Image.NEAREST if was_svg else Image.BILINEAR)) > 127
    px = np.asarray(rgb)
    lab = _rgb2lab(px)
    fgw = ~bgw
    lab_fg = lab[fgw]

    # colours
    cent = _kmeans(lab_fg, opt["k0"])
    a = _assign(lab_fg, cent)
    cent, mp = _merge(cent, np.bincount(a, minlength=len(cent)), max_colors=opt["k0"], de_same=8.0)
    a = np.vectorize(mp.get, otypes=[np.int32])(a) if len(mp) else a
    L = np.full((H, W), BG, np.int32)
    L[fgw] = a
    bg_lab = _rgb2lab(np.array(metrics.hex_rgb(bginfo["color"]), np.float32)) if bginfo.get("color") else None
    fringe_px = max(0.45 * ppm, 3.5 * scale if not was_svg else 0.0)
    if not was_svg:
        L, n_fringe = _dissolve_fringe(L, cent, bg_lab, fringe_px)
    # clean first, then count: only colours that still own a sewable area compete for the thread slots
    L = _majority(L, len(cent), 2 * int(round(opt["smooth_mm"] * ppm)) + 1)
    min_px = max(4.0, min_area_mm2 * ppm * ppm)
    L, dropped = _drop_small(L, len(cent), min_px)
    counts = np.array([(L == i).sum() for i in range(len(cent))])
    cent, mp = _merge(cent, counts, max_colors=max(1, colors), min_count=2.0 * min_px)
    remap = np.full(len(counts) + 2, BG, np.int32)
    for old, new in mp.items():
        remap[old] = new
    L = np.where(L >= 0, remap[np.clip(L, 0, None)], BG)
    if (L == BG).all():
        raise ValueError("nothing sewable was found; try --detail high or a smaller --min-area-mm2")
    n = len(cent)

    # thread colour of each cluster: the median pixel, which ignores blended edge pixels
    palette = []
    for i in range(n):
        sel = px[L == i]
        palette.append(tuple(int(v) for v in np.median(sel, axis=0)) if len(sel) else (0, 0, 0))

    # shapes in mm, placed in the hoop
    cx, cy = svgdoc.parse_at(at, m)
    ox, oy = cx - w_mm / 2.0, cy - h_mm / 2.0
    regions = []
    for i in range(n):
        for p in _mask_polys(L == i):
            p = _smooth(p, ppm)
            if p.is_empty or p.area < min_px * 0.6:
                continue
            p = affinity.translate(affinity.scale(p, 1.0 / ppm, 1.0 / ppm, origin=(0, 0)), ox, oy)
            regions.append(dict(color=i, poly=p, area=p.area))
    if not regions:
        raise ValueError("no sewable shapes found; try more --colors, --detail high or a smaller --min-area-mm2")

    for r in regions:
        r["half"] = _half_width(r["poly"])
        r["mean_w"] = 2.0 * r["area"] / max(r["poly"].length, 1e-6)

    # colour order: big areas first, line work (thin, usually the dark outline) last
    order = []
    for i in range(n):
        rs = [r for r in regions if r["color"] == i]
        if not rs:
            continue
        area = sum(r["area"] for r in rs)
        width = sum(2.0 * r["half"] * r["area"] for r in rs) / area
        order.append(dict(color=i, area=area, width=width, line=width < 2.6))
    order.sort(key=lambda c: (c["line"], -c["area"]))
    seq = []
    last = None
    for c in order:
        rs = [r for r in regions if r["color"] == c["color"]]
        while rs:
            if last is None:
                nxt = max(rs, key=lambda r: r["area"])
            else:
                nxt = min(rs, key=lambda r: r["poly"].distance(last))
            rs.remove(nxt)
            seq.append(nxt)
            last = nxt["poly"].representative_point()

    # stitch type
    widened = 0
    for r in seq:
        w = 2.0 * r["half"]
        r["kind"] = "satin" if (satin == "auto" and w <= SATIN_MAX_MM) else "fill"
        if w < SATIN_MIN_MM:
            r["poly"] = r["poly"].buffer((SATIN_MIN_MM - w) / 2.0 + 0.03, join_style=1)
            if isinstance(r["poly"], MultiPolygon):
                r["poly"] = max(r["poly"].geoms, key=lambda g: g.area)
            widened += 1
            r["kind"] = "satin" if satin == "auto" else "fill"
    if widened:
        notes.append("%d hairline shape(s) were widened to %.0f mm, the narrowest a needle can sew cleanly" % (widened, SATIN_MIN_MM))

    # layering: close small holes that later shapes cover, and reach under later neighbours
    polys = [r["poly"] for r in seq]
    tree_ix = STRtree(polys)
    closed = 0
    for i, r in enumerate(seq):
        if r["kind"] != "fill":
            continue
        p = r["poly"]
        near = [j for j in tree_ix.query(p.buffer(UNDERLAP_MM + 0.1)) if j > i]
        if not near:
            continue
        later = unary_union([polys[j] for j in near])
        keep = []
        for ring in p.interiors:
            hole = Polygon(ring)
            if hole.area < 40.0 and hole.intersection(later).area > 0.85 * hole.area:
                closed += 1
            else:
                keep.append(ring)
        if len(keep) != len(p.interiors):
            p = Polygon(p.exterior, keep)
        grown = p.union(p.buffer(UNDERLAP_MM, join_style=1).intersection(later.buffer(0.05)))
        if isinstance(grown, MultiPolygon):
            grown = max(grown.geoms, key=lambda g: g.area)
        if isinstance(grown, Polygon) and not grown.is_empty:
            r["poly"] = grown.buffer(0)
            if isinstance(r["poly"], MultiPolygon):
                r["poly"] = max(r["poly"].geoms, key=lambda g: g.area)

    # write the objects
    label = name or "image: %s" % Path(image).stem[:30]
    g = svgdoc.add_group(root, label)
    gid = g.get("id")
    satin_ids, fills = [], 0
    per_color = {}
    for i, r in enumerate(seq):
        hexc = metrics.rgb_hex(palette[r["color"]])
        nxt = seq[i + 1] if i + 1 < len(seq) else None
        trim = nxt is None or nxt["color"] != r["color"] or r["poly"].distance(nxt["poly"]) > 2.0
        pc = per_color.setdefault(r["color"], dict(hex=hexc, area_mm2=0.0, shapes=0, fills=0, satins=0))
        pc["area_mm2"] += r["area"]
        pc["shapes"] += 1
        if r["kind"] == "satin":
            params = svgdoc.fill_params(fab, angle=45, underlay=False, small=True, trim=trim)
        else:
            ang, elong = _axis_angle(r["poly"])
            angle = (ang + 90.0) if elong > 2.2 else FILL_ANGLES[r["color"] % len(FILL_ANGLES)]
            small = r["area"] < 25.0
            params = svgdoc.fill_params(fab, angle=angle, underlay=not small, small=small, trim=trim)
            fills += 1
            pc["fills"] += 1
        el = svgdoc.add_path(g, _path_d(r["poly"]), hexc, params, root, prefix=gid + "_s",
                             label="%s %s" % (r["kind"], hexc))
        r["id"] = el.get("id")
        if r["kind"] == "satin":
            satin_ids.append(r["id"])

    # optional outline around the whole motif
    outline_id = None
    if outline != "none":
        dark = min(range(n), key=lambda i: _rgb2lab(np.array(palette[i], np.float32))[0])
        oc = outline_color or metrics.rgb_hex(palette[dark])
        sil = unary_union([r["poly"] for r in seq]).buffer(0.25, join_style=1).buffer(-0.1, join_style=1)
        rings = []
        for geom in (sil.geoms if isinstance(sil, MultiPolygon) else [sil]):
            rings.append(geom.exterior)
            rings.extend(geom.interiors)
        d = " ".join("M " + " L ".join("%.2f,%.2f" % xy for xy in list(rg.coords)[:-1]) + " Z" for rg in rings if rg.length > 4.0)
        if outline == "satin":
            params, width = svgdoc.zigzag_params(fab, trim=True), 1.6
        else:
            params, width = svgdoc.run_params(fab, bean=1 if outline == "bean" else 0, trim=True), 0.3
        el = svgdoc.add_path(g, d, oc, params, root, prefix=gid + "_o", stroke=True, stroke_width=width, label="outline")
        outline_id = el.get("id")
    svgdoc.save(tree, design)

    planned = dict(satin=0, filled=0, notes=[], failed_ids=[])
    if satin_ids:
        planned = lettering.plan_satin(design, satin_ids, fkey, fallback="fill")
        notes.extend(planned["notes"])
        failed = set(planned["failed_ids"])
        for r in seq:
            if r["kind"] == "satin":
                pc = per_color[r["color"]]
                if r["id"] in failed:
                    r["kind"] = "fill"
                    pc["fills"] += 1
                else:
                    pc["satins"] += 1
        if failed:
            notes.append("%d narrow shape(s) stayed as fills because no verified satin plan was found" % len(failed))
    n_satin = sum(1 for r in seq if r["kind"] == "satin")

    if map_path is None:
        map_path = Path(design).with_name(Path(design).stem + "-regions.png")
    pal = np.array([(236, 236, 232)] + list(palette), np.uint8)
    Image.fromarray(pal[np.clip(L, -1, None) + 1]).save(map_path)

    cols = []
    for c in order:
        pc = per_color.get(c["color"])
        if not pc:
            continue
        t = threads.nearest(palette[c["color"]], "janome")
        cols.append(dict(hex=pc["hex"], thread="Janome %s %s" % (t["number"], t["name"]), area_mm2=round(pc["area_mm2"], 1),
                         shapes=pc["shapes"], fills=pc["fills"], satins=pc["satins"], line_work=bool(c["line"])))
    if closed:
        notes.append("%d small opening(s) in fills were closed because a later shape is sewn on top of them" % closed)
    return dict(image=str(image), into=str(design), group=gid, width_mm=round(w_mm, 1), height_mm=round(h_mm, 1),
                centre_mm=[round(cx, 1), round(cy, 1)], colors=cols, shapes=len(seq), fills=len(seq) - n_satin,
                satins=n_satin, specks_dropped=int(dropped), background=bginfo, outline=outline_id,
                region_map=str(map_path), fabric=fkey, notes=notes)


def main(a):
    r = trace(a.image, a.into, hoop=a.hoop, width_mm=a.width_mm, height_mm=a.height_mm, at=a.at, colors=a.colors,
              background=a.background, min_area_mm2=a.min_area_mm2, detail=a.detail, outline=a.outline,
              satin=a.satin, fabric=a.fabric, name=a.name, inner_background=a.inner_background,
              outline_color=a.outline_color, map_path=a.map)
    tree, root = svgdoc.load(a.into)
    m = svgdoc.meta(root)
    cx, cy = r["centre_mm"]
    if cx - r["width_mm"] / 2 < 0 or cy - r["height_mm"] / 2 < 0 or cx + r["width_mm"] / 2 > m["width"] or cy + r["height_mm"] / 2 > m["height"]:
        r["notes"].append("the artwork is %.1f x %.1f mm and runs outside the %g x %g mm hoop" % (r["width_mm"], r["height_mm"], m["width"], m["height"]))
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    print("added %s: %.1f x %.1f mm at %s, %d shape(s): %d fill, %d satin; %d speck(s) dropped" % (
        Path(a.image).name, r["width_mm"], r["height_mm"], r["centre_mm"], r["shapes"], r["fills"], r["satins"], r["specks_dropped"]))
    print("sewing order:")
    for i, c in enumerate(r["colors"]):
        print("  %d. %s  %-28s %7.1f mm2  %d fill, %d satin%s" % (i + 1, c["hex"], c["thread"], c["area_mm2"], c["fills"], c["satins"],
                                                              "  (line work, sewn last)" if c["line_work"] else ""))
    print("region map: %s" % r["region_map"])
    for nmsg in r["notes"]:
        print("  note: " + nmsg)
    return 0
