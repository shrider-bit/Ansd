"""Text -> outlines in millimetres, with real shaping (Arabic joining, ligatures, kerning) via HarfBuzz."""
import math
import unicodedata
from pathlib import Path

import uharfbuzz as hb
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import polygonize, unary_union

RTL_BIDI = {"R", "AL"}


def script_of(text):
    """'arabic', 'hebrew' or 'latin' by the first strong letter that decides it."""
    for ch in text:
        o = ord(ch)
        if 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFF:
            return "arabic"
        if 0x0590 <= o <= 0x05FF:
            return "hebrew"
    return "latin"


def bidi_runs(text):
    """Split one line into directional runs and return them in visual (left to right) order.

    Implements the parts of the Unicode bidirectional algorithm that plain embroidery text needs (no
    explicit embedding controls): paragraph direction from the first strong character, numbers after
    Latin text stay with it (W7), neutrals take the direction of matching neighbours or else the
    paragraph's (N1, N2, numbers counting as right-to-left there), implicit levels (I1, I2) and
    reordering (L2).
    """
    cls = []
    for ch in text:
        b = unicodedata.bidirectional(ch)
        if b in RTL_BIDI:
            cls.append("R")
        elif b == "L":
            cls.append("L")
        elif b in ("EN", "AN"):
            cls.append("N")
        elif b == "NSM":
            cls.append("M")
        else:
            cls.append("?")
    base_rtl = next((c == "R" for c in cls if c in ("L", "R")), False)
    base = "R" if base_rtl else "L"
    for i, c in enumerate(cls):                     # marks follow the character they sit on
        if c == "M":
            cls[i] = cls[i - 1] if i else base
    strong = base
    for i, c in enumerate(cls):                     # W7: a number after Latin text is part of it
        if c in ("L", "R"):
            strong = c
        elif c == "N" and strong == "L":
            cls[i] = "L"
    n = len(cls)
    i = 0
    while i < n:                                    # N1 / N2
        if cls[i] != "?":
            i += 1
            continue
        j = i
        while j < n and cls[j] == "?":
            j += 1
        side = lambda v: base if v is None else ("R" if v == "N" else v)  # noqa: E731
        left = side(cls[i - 1] if i else None)
        right = side(cls[j] if j < n else None)
        for k in range(i, j):
            cls[k] = left if left == right else base
        i = j
    b0 = 1 if base_rtl else 0
    levels = []
    for c in cls:                                   # I1 / I2
        if c == "R":
            levels.append(1)
        elif c == "L":
            levels.append(2 if b0 else 0)
        else:
            levels.append(2)
    runs = []
    for ch, lv in zip(text, levels):
        if runs and runs[-1][1] == lv:
            runs[-1][0].append(ch)
        else:
            runs.append([[ch], lv])
    if runs:                                        # L2: reverse runs from the highest level down
        hi = max(lv for _, lv in runs)
        lo = min((lv for _, lv in runs if lv % 2), default=hi + 1)
        for level in range(hi, lo - 1, -1):
            k = 0
            while k < len(runs):
                if runs[k][1] >= level:
                    m = k
                    while m < len(runs) and runs[m][1] >= level:
                        m += 1
                    runs[k:m] = runs[k:m][::-1]
                    k = m
                else:
                    k += 1
    return [("".join(c), "rtl" if lv % 2 else "ltr") for c, lv in runs], base_rtl


class _FlattenPen:
    """Collects glyph contours as point lists, flattening curves."""

    def __init__(self, steps=10):
        self.contours = []
        self.cur = None
        self.steps = steps

    def moveTo(self, p):
        self._end()
        self.cur = [p]

    def lineTo(self, p):
        self.cur.append(p)

    def qCurveTo(self, c, p):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            self.cur.append((u * u * p0[0] + 2 * u * t * c[0] + t * t * p[0], u * u * p0[1] + 2 * u * t * c[1] + t * t * p[1]))

    def curveTo(self, c1, c2, p):
        p0 = self.cur[-1]
        for i in range(1, self.steps + 1):
            t = i / self.steps
            u = 1 - t
            self.cur.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p[0],
                             u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p[1]))

    def closePath(self):
        self._end()

    def endPath(self):
        self._end()

    def _end(self):
        if self.cur and len(self.cur) >= 3:
            self.contours.append(self.cur)
        self.cur = None


def _signed_area(c):
    return 0.5 * sum(c[i][0] * c[(i + 1) % len(c)][1] - c[(i + 1) % len(c)][0] * c[i][1] for i in range(len(c)))


def _nonzero_fill(contours):
    """Polygon for a set of contours under the non-zero winding rule (handles overlapping contours)."""
    polys = []
    for c in contours:
        if abs(_signed_area(c)) < 1e-9:
            continue
        p = Polygon(c)
        if not p.is_valid:
            p = p.buffer(0)
        if p.is_empty:
            continue
        polys.append((p, 1 if _signed_area(c) > 0 else -1))
    if not polys:
        return Polygon()
    if len(polys) == 1:
        return polys[0][0]
    lines = unary_union([LineString(list(c) + [c[0]]) for c in contours if len(c) >= 3])
    faces = list(polygonize(lines))
    keep = []
    for f in faces:
        pt = f.representative_point()
        w = sum(s for p, s in polys if p.contains(pt))
        if w != 0:
            keep.append(f)
    return unary_union(keep) if keep else Polygon()


class OutlineFont:
    def __init__(self, path, weight=None):
        self.path = str(path)
        blob = hb.Blob.from_file_path(self.path)
        self.face = hb.Face(blob)
        self.font = hb.Font(self.face)
        self.upem = self.face.upem
        self.axes = {}
        try:
            from fontTools.ttLib import TTFont
            tt = TTFont(self.path, lazy=True)
            if "fvar" in tt:
                self.axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in tt["fvar"].axes}
            self.cap_height = getattr(tt["OS/2"], "sCapHeight", 0) or 0
            self.cmap = tt.getBestCmap()
            self.family = tt["name"].getDebugName(1) or Path(self.path).stem
            tt.close()
        except Exception:  # noqa: BLE001
            self.cap_height, self.cmap, self.family = 0, {}, Path(self.path).stem
        if "wght" in self.axes:
            lo, _, hi = self.axes["wght"]
            w = weight if weight is not None else min(hi, max(lo, 700))     # bold stitches better than regular
            self.weight = max(lo, min(hi, w))
            self.font.set_variations({"wght": self.weight})
        else:
            self.weight = None
        self._glyph = {}

    def glyph(self, gid):
        if gid not in self._glyph:
            pen = _FlattenPen()
            self.font.draw_glyph_with_pen(gid, pen)
            pen._end()
            self._glyph[gid] = _nonzero_fill(pen.contours)
        return self._glyph[gid]

    def has(self, ch):
        return ord(ch) in self.cmap

    def reference_height(self, script):
        """Font units that `--height-mm` maps to: alef height for Arabic, capital height for Latin."""
        probe = {"arabic": "ا", "hebrew": "א"}.get(script, "H")
        if self.has(probe):
            buf = hb.Buffer()
            buf.add_str(probe)
            buf.guess_segment_properties()
            hb.shape(self.font, buf)
            g = self.glyph(buf.glyph_infos[0].codepoint)
            if not g.is_empty:
                return g.bounds[3] - max(0.0, g.bounds[1])
        return self.cap_height or 0.7 * self.upem

    def shape_line(self, text, letter_spacing_units=0.0):
        """Returns ([(polygon_in_font_units, cluster_char)], advance_units, base_rtl)."""
        runs, base_rtl = bidi_runs(text)
        x = 0.0
        out = []
        missing = set()
        for run, direction in runs:
            buf = hb.Buffer()
            buf.add_str(run)
            buf.guess_segment_properties()
            buf.direction = direction
            hb.shape(self.font, buf, {"kern": True, "liga": True})
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
                if info.codepoint == 0:
                    ch = run[info.cluster] if info.cluster < len(run) else "?"
                    if not ch.isspace():
                        missing.add(ch)
                g = self.glyph(info.codepoint)
                if not g.is_empty:
                    out.append(affinity.translate(g, x + pos.x_offset, pos.y_offset))
                x += pos.x_advance
                if direction == "ltr" and pos.x_advance:
                    x += letter_spacing_units
        return out, x, base_rtl, sorted(missing)


def text_to_pieces(font, text, height_mm, letter_spacing_pct=0.0, line_gap=1.35, align="center"):
    """Lay out text and return (pieces, info).

    pieces: polygons in mm, y down, origin at the top-left of the text block, already merged where glyphs
    touch (so an Arabic word is one shape and its dots are separate shapes), in sewing order.
    """
    script = script_of(text)
    ref = font.reference_height(script)
    k = height_mm / ref
    lines = text.replace("\\n", "\n").split("\n")
    laid = []
    missing = set()
    for ln in lines:
        glyphs, adv, rtl, miss = font.shape_line(ln, letter_spacing_pct / 100.0 * ref)
        missing.update(miss)
        laid.append((glyphs, adv, rtl))
    width_units = max((a for _, a, _ in laid), default=0.0)
    pieces = []
    members = []
    for li, (glyphs, adv, rtl) in enumerate(laid):
        if not glyphs:
            continue
        dx = {"left": 0.0, "center": (width_units - adv) / 2.0, "right": width_units - adv}[align]
        merged = unary_union(glyphs)
        # close hairline gaps where joining letters meet, without changing the outline visibly
        eps = 0.02 / k
        merged = merged.buffer(eps, join_style=2).buffer(-eps, join_style=2)
        parts = list(merged.geoms) if isinstance(merged, MultiPolygon) else [merged]

        def place(p, dx=dx, li=li):
            return affinity.scale(affinity.translate(p, dx, -li * line_gap * (ref / 0.72)), k, -k, origin=(0, 0))

        parts = [place(p) for p in parts if not p.is_empty and p.area * k * k > 0.05]
        ordered = _sewing_order(parts, rtl)
        # remember which single glyphs make up each merged piece, so a joined word can be re-planned letter by letter
        singles = []
        for gl in glyphs:
            for q in (gl.geoms if isinstance(gl, MultiPolygon) else [gl]):
                if not q.is_empty and q.area * k * k > 0.05:
                    singles.append(place(q))
        for part in ordered:
            mine = [q for q in singles if part.contains(q.representative_point())]
            mine.sort(key=lambda q: q.centroid.x, reverse=rtl)
            members.append(mine)
        pieces.extend(ordered)
    if not pieces:
        raise ValueError("no outlines produced for %r with font %s" % (text, font.path))
    minx = min(p.bounds[0] for p in pieces)
    miny = min(p.bounds[1] for p in pieces)
    pieces = [affinity.translate(p, -minx, -miny) for p in pieces]
    members = [[affinity.translate(q, -minx, -miny) for q in grp] for grp in members]
    maxx = max(p.bounds[2] for p in pieces)
    maxy = max(p.bounds[3] for p in pieces)
    stroke = sorted(2 * p.area / p.length for p in pieces if p.length > 0)
    info = dict(script=script, width_mm=round(maxx, 2), height_mm=round(maxy, 2), pieces=len(pieces),
                letter_height_mm=height_mm, stroke_width_mm=round(stroke[len(stroke) // 2], 2) if stroke else 0.0,
                missing_glyphs=sorted(missing), weight=font.weight, font=font.family, members=members)
    return pieces, info


def _sewing_order(parts, rtl):
    """Bodies in reading direction, each followed by the small marks (dots, hamza, accents) nearest to it."""
    if len(parts) <= 1:
        return parts
    areas = sorted(p.area for p in parts)
    big = areas[-1] * 0.12
    bodies = [p for p in parts if p.area >= big]
    marks = [p for p in parts if p.area < big]
    bodies.sort(key=lambda p: p.centroid.x, reverse=rtl)
    owned = {id(b): [] for b in bodies}
    for m in marks:
        b = min(bodies, key=lambda q: q.distance(m) + 0.001 * abs(q.centroid.x - m.centroid.x))
        owned[id(b)].append(m)
    out = []
    for b in bodies:
        out.append(b)
        out.extend(sorted(owned[id(b)], key=lambda p: p.centroid.x, reverse=rtl))
    return out


def polygon_path(poly, nd=3):
    """SVG path data for a polygon with holes (use fill-rule evenodd)."""
    def ring(coords):
        pts = list(coords)[:-1]
        return "M " + " L ".join("%.*f,%.*f" % (nd, x, nd, y) for x, y in pts) + " Z"
    polys = list(poly.geoms) if isinstance(poly, MultiPolygon) else [poly]
    out = []
    for p in polys:
        out.append(ring(p.exterior.coords))
        out.extend(ring(i.coords) for i in p.interiors)
    return " ".join(out)
