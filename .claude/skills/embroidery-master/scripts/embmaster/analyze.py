"""Measure how an existing stitch file was digitized, so its settings can be reused.

Method: split every run into rows (chains of nearly collinear stitches). A row bounded by reversals is a
satin stitch if it is one stitch long and a fill (tatami) row if it is several; everything else is running
stitch. Spacing is the perpendicular distance between the midpoints of consecutive rows, i.e. from one
thread line to the next. That holds whether the software lays rows parallel (Ink/Stitch) or as a long
zigzag (Wilcom), where measuring to a row's end point would read twice as large. Rows that sit much further
apart than cover spacing are underlay.
"""
import json
import math
import statistics as st
import struct
from collections import Counter
from pathlib import Path

from . import metrics, stitchio

UNDERLAY_GAP_MM = 0.45     # thread lines further apart than this are underlay or open fill, not cover


def _turn(u, v):
    lu, lv = math.hypot(*u), math.hypot(*v)
    if lu < 1e-9 or lv < 1e-9:
        return 0.0
    c = max(-1.0, min(1.0, (u[0] * v[0] + u[1] * v[1]) / (lu * lv)))
    return math.degrees(math.acos(c))


def rows_of(points):
    """[(kind, n_stitches, lengths, span_mm, angle_deg, spacing_mm or None)] for one run."""
    V = [(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) for i in range(len(points) - 1)]
    if not V:
        return []
    bounds, start = [], 0
    for i in range(len(V) - 1):
        if _turn(V[i], V[i + 1]) > 25:
            bounds.append((start, i + 1))
            start = i + 1
    bounds.append((start, len(V)))
    rows = []
    n = len(bounds)
    for k, (a, b) in enumerate(bounds):
        L = [math.hypot(*v) for v in V[a:b]]
        dx, dy = points[b][0] - points[a][0], points[b][1] - points[a][1]
        span = math.hypot(dx, dy)
        ang = math.degrees(math.atan2(-dy, dx)) % 180        # y is down in stitch files; report like Ink/Stitch
        rev_in = k > 0 and _turn(V[bounds[k - 1][1] - 1], V[a]) > 140
        rev_out = k < n - 1 and _turn(V[b - 1], V[bounds[k + 1][0]]) > 140
        if (rev_in and rev_out) or ((rev_in or rev_out) and span > 0.7):
            kind = "satin" if b - a == 1 else "tatami"
        else:
            kind = "run"
        rows.append(dict(kind=kind, a=a, b=b, n=b - a, L=L, span=span, ang=ang, space=None))
    for k in range(1, n):
        r, p = rows[k], rows[k - 1]
        if r["kind"] == "run" or p["kind"] == "run":
            continue
        A, B = points[p["a"]], points[p["b"]]
        dx, dy = B[0] - A[0], B[1] - A[1]
        L = math.hypot(dx, dy)
        if L < 1e-6:
            continue
        C, D = points[r["a"]], points[r["b"]]
        mx = (C[0] + D[0]) / 2 - (A[0] + B[0]) / 2
        my = (C[1] + D[1]) / 2 - (A[1] + B[1]) / 2
        r["space"] = abs(mx * dy - my * dx) / L
    return rows


def _pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))] if xs else None


def _desc(xs, nd=2):
    if not xs:
        return None
    return dict(median=round(st.median(xs), nd), p10=round(_pct(xs, 0.1), nd), p90=round(_pct(xs, 0.9), nd), n=len(xs))


def analyze_design(d):
    blocks = []
    tot = Counter()
    all_sat_sp, all_sat_w, all_tat_sp, all_tat_len, all_und_sp, all_run_len = [], [], [], [], [], []
    tie_in, tie_out = [], []
    for bi, runs in enumerate(d.blocks()):
        c = Counter()
        sat_w, sat_sp, tat_sp, tat_len, tat_ang, und_sat, und_tat, und_len, run_len = [], [], [], [], [], [], [], [], []
        for run in runs:
            Ls = stitchio.stitch_lengths(run)
            if len(Ls) >= 8:
                tie_in.append(Ls[:4])
                tie_out.append(Ls[-3:])
            for r in rows_of(run.points):
                sp = r["space"]
                if r["kind"] == "satin":
                    if sp is not None and sp > UNDERLAY_GAP_MM:
                        c["zigzag underlay"] += 1
                        und_sat.append(sp)
                    else:
                        c["satin"] += 1
                        sat_w.append(r["span"])
                        if sp is not None:
                            sat_sp.append(sp)
                elif r["kind"] == "tatami":
                    if sp is not None and sp > UNDERLAY_GAP_MM:
                        c["fill underlay"] += r["n"]
                        und_tat.append(sp)
                        und_len += r["L"][1:-1] if r["n"] > 2 else []
                    else:
                        c["fill"] += r["n"]
                        tat_ang.append(int(round(r["ang"] / 5.0) * 5) % 180)
                        if sp is not None:
                            tat_sp.append(sp)
                        tat_len += r["L"][1:-1] if r["n"] > 2 else []
                else:
                    c["run"] += r["n"]
                    run_len += r["L"]
        n = sum(c.values()) or 1
        tot.update(c)
        all_sat_sp += sat_sp; all_sat_w += sat_w; all_tat_sp += tat_sp; all_tat_len += tat_len
        all_und_sp += und_tat; all_run_len += run_len
        blocks.append(dict(
            order=bi + 1, color=metrics.rgb_hex(d.colors[bi]) if bi < len(d.colors) else None,
            stitches=n, runs=len(runs),
            mix={k: round(100.0 * v / n) for k, v in c.most_common()},
            satin_width_mm=_desc(sat_w), satin_zigzag_spacing_mm=_desc([2 * v for v in sat_sp]),
            fill_row_spacing_mm=_desc(tat_sp), fill_stitch_length_mm=_desc(tat_len),
            fill_angles_deg=[a for a, _ in Counter(tat_ang).most_common(3)],
            fill_underlay_row_spacing_mm=_desc(und_tat), fill_underlay_stitch_length_mm=_desc(und_len),
            zigzag_underlay_spacing_mm=_desc(und_sat), run_stitch_length_mm=_desc(run_len)))

    n = sum(tot.values()) or 1
    ls = metrics.length_stats(d)
    g = metrics.density_grids(d)
    import numpy as np
    stitched = g["thread"] > 0.5
    med = lambda xs: round(st.median(xs), 2) if xs else None  # noqa: E731

    def tie(lists):
        flat = [x for L in lists for x in L]
        short = [x for x in flat if x < 1.2]
        return dict(objects=len(lists), share_short=round(len(short) / max(1, len(flat)), 2), typical_mm=med(short))

    recipe = {}
    if all_tat_sp:
        # measured line to line, which is what Ink/Stitch calls row_spacing_mm
        recipe["fill"] = {"row_spacing_mm": med(all_tat_sp), "max_stitch_length_mm": round(_pct(all_tat_len, 0.6) or 4.0, 1),
                          "wilcom_spacing_mm": round(2 * st.median(all_tat_sp), 2)}
        if all_und_sp:
            recipe["fill"]["fill_underlay"] = True
            recipe["fill"]["fill_underlay_row_spacing_mm"] = med(all_und_sp)
    if all_sat_sp:
        recipe["satin"] = {"zigzag_spacing_mm": round(2 * st.median(all_sat_sp), 2), "typical_width_mm": med(all_sat_w),
                           "widest_mm": round(max(all_sat_w), 1)}
    if all_run_len:
        recipe["run"] = {"running_stitch_length_mm": med(all_run_len)}

    return dict(
        file=d.path, width_mm=round(d.width, 1), height_mm=round(d.height, 1), stitches=d.stitch_count,
        color_blocks=len(d.colors), distinct_colors=len(set(d.colors)), thread_changes=d.color_changes + d.stops,
        trims=d.trim_count, runs=len(d.runs),
        stitch_mix={k: round(100.0 * v / n, 1) for k, v in tot.most_common()},
        longest_stitch_mm=round(ls["max"], 2), median_stitch_mm=round(ls["median"], 2),
        stitches_under_0_3mm_pct=round(100.0 * ls["tiny"] / max(1, ls["count"]), 2),
        density=dict(thread_typical=round(float(np.median(g["thread"][stitched])), 1) if stitched.any() else 0,
                     thread_peak=round(float(g["thread"].max()), 1), needle_peak=round(float(g["needle"].max()), 1),
                     stitches_per_cm2=round(100.0 * d.stitch_count / max(1.0, float(stitched.sum())), 0)),
        tie_in=tie(tie_in), tie_off=tie(tie_out),
        recipe=recipe, blocks=blocks)


# ---------------------------------------------------------------- Wilcom EMB summary
def wilcom_info(path):
    """Design properties stored in a Wilcom .EMB (an OLE file). Stitch data itself is proprietary."""
    try:
        import olefile
    except ImportError:
        return None
    if not olefile.isOleFile(str(path)):
        return None
    o = olefile.OleFileIO(str(path))
    try:
        name = [s for s in o.listdir() if "Wilcom" in s[0]]
        if not name:
            return None
        d = o.openstream(name[0]).read()
    finally:
        o.close()
    off = struct.unpack_from("<I", d, 44)[0]
    _, nprops = struct.unpack_from("<II", d, off)
    ids = [struct.unpack_from("<II", d, off + 8 + 8 * i) for i in range(nprops)]

    def rd_str(p, wide):
        n = struct.unpack_from("<I", d, p)[0]
        p += 4
        if wide:
            return d[p:p + 2 * n].decode("utf-16-le", "ignore").rstrip("\0")
        return d[p:p + n].decode("latin-1").rstrip("\0")

    names = {}
    for pid, po in ids:
        if pid == 0:
            p = off + po
            cnt = struct.unpack_from("<I", d, p)[0]
            p += 4
            for _ in range(cnt):
                k = struct.unpack_from("<I", d, p)[0]
                n = struct.unpack_from("<I", d, p + 4)[0]
                names[k] = d[p + 8:p + 8 + n].decode("latin-1").rstrip("\0")
                p += 8 + n
    out = {}
    for pid, po in ids:
        if pid in (0, 1):
            continue
        p = off + po
        t = struct.unpack_from("<I", d, p)[0] & 0xFFFF
        p += 4
        try:
            if t == 2:
                v = struct.unpack_from("<h", d, p)[0]
            elif t in (3, 22):
                v = struct.unpack_from("<i", d, p)[0]
            elif t in (19, 23):
                v = struct.unpack_from("<I", d, p)[0]
            elif t == 4:
                v = round(struct.unpack_from("<f", d, p)[0], 4)
            elif t == 5:
                v = round(struct.unpack_from("<d", d, p)[0], 4)
            elif t == 11:
                v = bool(struct.unpack_from("<h", d, p)[0])
            elif t == 30:
                v = rd_str(p, False)
            elif t == 31:
                v = rd_str(p, True)
            else:
                continue
        except (struct.error, UnicodeDecodeError):
            continue
        out[str(names.get(pid, pid))] = v
    return out


def wilcom_summary(w):
    """Readable subset of the EMB properties. Wilcom stores lengths in 1/180 mm."""
    u = 180.0
    out = {}

    def put(label, key, fn=lambda v: v):
        if key in w and w[key] not in ("", None):
            try:
                out[label] = fn(w[key])
            except (TypeError, ValueError):
                pass
    put("objects", "number of objects")
    put("stitches", "number of stitches")
    put("trims", "number of trims")
    put("colours", "number of colours")
    put("colour changes", "number of colour changes")
    put("width mm", "design width", lambda v: round(float(v) / u, 1))
    put("height mm", "design height", lambda v: round(float(v) / u, 1))
    put("longest stitch mm", "longest stitch in design", lambda v: round(float(v) / u, 2))
    put("shortest stitch mm", "shortest stitch in design", lambda v: round(float(v) / u, 2))
    put("top thread m", "thread length", lambda v: round(float(v) / u / 1000.0, 1))
    put("bobbin thread m", "bobbin length", lambda v: round(float(v) / u / 1000.0, 1))
    put("machine format", "embroidery machine name")
    put("jumps per trim", "number of jumps per trim")
    put("fabric", "auto fabric")
    return out


def markdown(r, wilcom=None):
    L = ["# Reference analysis: %s" % Path(r["file"]).name, "",
         "- Size %.1f x %.1f mm, %d stitches, %d unbroken thread runs, %d trims" % (r["width_mm"], r["height_mm"], r["stitches"], r["runs"], r["trims"]),
         "- %d colour blocks (%d distinct threads, %d changes)" % (r["color_blocks"], r["distinct_colors"], r["thread_changes"]),
         "- Stitch mix: " + ", ".join("%s %s%%" % kv for kv in r["stitch_mix"].items()),
         "- Longest stitch %.1f mm, median %.1f mm, %.2f%% under 0.3 mm" % (r["longest_stitch_mm"], r["median_stitch_mm"], r["stitches_under_0_3mm_pct"]),
         "- Density: typical %.1f and peak %.1f mm of thread per mm2; peak %.1f needle penetrations per mm2" % (
             r["density"]["thread_typical"], r["density"]["thread_peak"], r["density"]["needle_peak"]),
         "- Tie-in: %d%% of the first four stitches of an object are short (about %s mm); tie-off: %d%% (about %s mm)" % (
             100 * r["tie_in"]["share_short"], r["tie_in"]["typical_mm"], 100 * r["tie_off"]["share_short"], r["tie_off"]["typical_mm"]),
         "", "## Settings to reuse (Ink/Stitch parameter names)", "", "```json", json.dumps(r["recipe"], indent=2), "```", "",
         "Fill `row_spacing_mm` is the distance from one thread line to the next. Wilcom's fill spacing counts forward rows only, so the same fill reads twice as large there. Satin `zigzag_spacing_mm` is peak to peak in both programs.",
         "", "## By colour block, in sewing order", "",
         "| # | colour | stitches | runs | mix | satin width | satin zigzag spacing | fill row spacing | fill stitch | fill angles | underlay rows |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]

    def m(x):
        return "-" if not x else "%s (%s-%s)" % (x["median"], x["p10"], x["p90"])
    for b in r["blocks"]:
        L.append("| %d | %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            b["order"], b["color"], b["stitches"], b["runs"], ", ".join("%s %d%%" % kv for kv in b["mix"].items()),
            m(b["satin_width_mm"]), m(b["satin_zigzag_spacing_mm"]), m(b["fill_row_spacing_mm"]), m(b["fill_stitch_length_mm"]),
            ", ".join(str(a) for a in b["fill_angles_deg"]) or "-", m(b["fill_underlay_row_spacing_mm"])))
    L += ["", "Values are median (10th-90th percentile) in mm; angles follow Ink/Stitch (0 = horizontal rows, counter-clockwise)."]
    if wilcom:
        L += ["", "## What the Wilcom file says about itself", ""]
        for k, v in wilcom_summary(wilcom).items():
            L.append("- %s: %s" % (k, v))
    return "\n".join(L) + "\n"


def main(a):
    path = Path(a.file)
    wil = None
    target = path
    if path.suffix.lower() == ".emb":
        wil = wilcom_info(path)
        sib = [p for p in path.parent.iterdir() if p.stem.lower() == path.stem.lower()
               and p.suffix.lower().lstrip(".") in ("dst", "pes", "jef", "vp3", "exp", "xxx")]
        if not sib:
            if wil is None:
                raise ValueError("%s: Wilcom EMB stitch data is proprietary; export a DST/PES/JEF of the same design and analyze that" % path)
            print(json.dumps(dict(file=str(path), wilcom=wilcom_summary(wil)), indent=2))
            return 0
        target = sorted(sib, key=lambda p: ("jef", "pes", "vp3", "xxx", "dst", "exp").index(p.suffix.lower().lstrip(".")))[0]
    else:
        emb = [p for p in path.parent.iterdir() if p.stem.lower() == path.stem.lower() and p.suffix.lower() == ".emb"]
        if emb:
            wil = wilcom_info(emb[0])
    r = analyze_design(stitchio.load(target))
    if wil:
        r["wilcom"] = wilcom_summary(wil)
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / (path.stem + "-analysis.md")).write_text(markdown(r, wil), encoding="utf-8")
        (out / (path.stem + "-recipe.json")).write_text(json.dumps(r["recipe"], indent=2), encoding="utf-8")
        (out / (path.stem + "-analysis.json")).write_text(json.dumps(r, indent=2), encoding="utf-8")
    if a.json:
        print(json.dumps(r, indent=2))
    else:
        print(markdown(r, wil))
    return 0
