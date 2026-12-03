"""Checks a stitch file the way a machine operator would before pressing start."""
import json
import math
import struct
from pathlib import Path

import numpy as np

from . import fabrics, hoops, metrics, stitchio, threads

PASS, WARN, FAIL, INFO = "PASS", "WARN", "FAIL", "INFO"


def _jef_header(b):
    if len(b) < 0x74:
        return None
    off, flags = struct.unpack_from("<II", b, 0)
    colors, points, hoop = struct.unpack_from("<III", b, 24)
    ext = struct.unpack_from("<4i", b, 36)
    return dict(stitch_offset=off, colors=colors, records=points, hoop_code=hoop,
                width_mm=(ext[0] + ext[2]) / 10.0, height_mm=(ext[1] + ext[3]) / 10.0)


def _dst_header(b):
    if len(b) < 512:
        return None
    text = b[:512].decode("latin-1")
    out = {}
    for key in ("ST", "CO", "+X", "-X", "+Y", "-Y"):
        i = text.find(key + ":")
        if i >= 0:
            try:
                out[key] = int(text[i + 3:i + 3 + (7 if key == "ST" else 3 if key == "CO" else 5)].strip() or 0)
            except ValueError:
                pass
    if {"+X", "-X", "+Y", "-Y"} <= set(out):
        out["width_mm"] = (out["+X"] + out["-X"]) / 10.0
        out["height_mm"] = (out["+Y"] + out["-Y"]) / 10.0
    return out


def _pes_header(b):
    if not b.startswith(b"#PES") and not b.startswith(b"#PEC"):
        return None
    out = dict(version=b[4:8].decode("latin-1"))
    if b.startswith(b"#PES") and len(b) >= 12:
        out["pec_offset"] = struct.unpack_from("<I", b, 8)[0]
    return out


def check(path, hoop=None, margin=0.0, fabric="woven", max_stitches=None, max_colors=None,
          density_png=None, compare=None):
    path = str(path)
    ext = Path(path).suffix.lower().lstrip(".")
    fkey, fab = fabrics.get(fabric)
    checks = []

    def add(cid, status, message, **extra):
        checks.append(dict(id=cid, status=status, message=message, **extra))

    raw = Path(path).read_bytes()
    try:
        d = stitchio.load(path)
    except Exception as e:  # noqa: BLE001
        add("readable", FAIL, "cannot be read back: %s" % e)
        return dict(file=path, format=ext, status=FAIL, ok=False, checks=checks, summary={})
    if d.stitch_count == 0:
        add("readable", FAIL, "file reads but holds no stitches")
        return dict(file=path, format=ext, status=FAIL, ok=False, checks=checks, summary={})
    add("readable", PASS, "reads back: %d stitches, %d colour block(s)" % (d.stitch_count, len(d.colors)))

    W, H = d.width, d.height
    ls = metrics.length_stats(d)
    fmt = hoops.FORMATS.get(ext, {})
    brand = fmt.get("brand")

    # ---- size and hoop
    if hoop:
        hp = hoops.parse_hoop(hoop)
        ok, rot = hoops.fits(W, H, hp, margin)
        if ok and not rot:
            add("hoop", PASS, "%.1f x %.1f mm fits %s (%g x %g mm field%s)" % (
                W, H, hp[0], hp[1], hp[2], ", %g mm margin" % margin if margin else ""),
                clearance_mm=[round((hp[1] - W) / 2, 1), round((hp[2] - H) / 2, 1)])
        elif ok:
            add("hoop", WARN, "%.1f x %.1f mm only fits %s turned 90 degrees: rotate the design before export" % (W, H, hp[0]))
        else:
            add("hoop", FAIL, "%.1f x %.1f mm does not fit %s (%g x %g mm field): too %s by %.1f mm" % (
                W, H, hp[0], hp[1], hp[2], "wide" if W > hp[1] else "tall",
                max(W - hp[1] + 2 * margin, H - hp[2] + 2 * margin)))
        if ok and min(hp[1] - W, hp[2] - H) / 2 < 3 and not rot:
            add("hoop_margin", INFO, "less than 3 mm from the edge of the sewing field: hoop it centred")
    else:
        sm = hoops.smallest_hoops(W, H, brand=brand if brand in ("janome", "brother", "bernina", "viking") else None, limit=3)
        if sm:
            add("hoop", INFO, "%.1f x %.1f mm; smallest hoops that hold it: %s" % (
                W, H, ", ".join("%s (%gx%g)%s" % (s["name"], s["width_mm"], s["height_mm"], " rotated" if s["rotate_design"] else "") for s in sm)))
        else:
            add("hoop", WARN, "%.1f x %.1f mm is larger than every hoop in the table for this format" % (W, H))

    # ---- format header agrees with the stitches
    if ext == "jef":
        h = _jef_header(raw)
        if not h:
            add("header", FAIL, "JEF header is truncated")
        else:
            code = h["hoop_code"]
            name, cw, chh = hoops.JEF_HOOP_CODES.get(code, ("not in the published table", None, None))
            msg = "JEF header: %d colours, hoop code %d (%s), %.1f x %.1f mm" % (h["colors"], code, name, h["width_mm"], h["height_mm"])
            st = PASS
            if abs(h["width_mm"] - W) > 1.0 or abs(h["height_mm"] - H) > 1.0:
                st, msg = WARN, msg + "; header size differs from the stitches (%.1f x %.1f)" % (W, H)
            if h["colors"] != len(d.colors):
                st, msg = WARN, msg + "; header says %d colours, stitches have %d blocks" % (h["colors"], len(d.colors))
            if cw and (W > cw + 0.5 or H > chh + 0.5):
                st = FAIL
                msg += "; the hoop code is smaller than the design, a Janome will refuse it. pyembroidery only knows hoops up to 200x200"
            elif cw is None:
                msg += "; Wilcom writes such codes for the newer 200 mm+ hoops"
            add("header", st, msg, hoop_code=code)
    elif ext == "dst":
        h = _dst_header(raw)
        if not h or "ST" not in h:
            add("header", FAIL, "DST header is missing its ST field")
        else:
            st, msg = PASS, "DST header: %d records, %d colour changes, %.1f x %.1f mm" % (h["ST"], h.get("CO", 0), h.get("width_mm", 0), h.get("height_mm", 0))
            if "width_mm" in h and (abs(h["width_mm"] - W) > 1.0 or abs(h["height_mm"] - H) > 1.0):
                st, msg = WARN, msg + "; header extents differ from the stitches (%.1f x %.1f)" % (W, H)
            if h.get("CO", 0) != d.color_changes + d.stops:
                st, msg = WARN, msg + "; header colour changes differ from the stitch data (%d)" % (d.color_changes + d.stops)
            add("header", st, msg)
        add("dst_colors", INFO, "DST stores no colours: the machine stops %d time(s) and the operator threads from the colour sheet" % (d.color_changes + d.stops))
    elif ext == "pes":
        h = _pes_header(raw)
        if not h:
            add("header", FAIL, "missing #PES signature")
        elif "pec_offset" in h and not (0 < h["pec_offset"] < len(raw)):
            add("header", FAIL, "PES points to a PEC block outside the file")
        else:
            add("header", PASS, "PES version %s with a PEC stitch block" % h["version"])

    # ---- counts
    n_colors = len(d.colors)
    if max_stitches and d.stitch_count > max_stitches:
        add("stitch_count", FAIL, "%d stitches is over the limit of %d" % (d.stitch_count, max_stitches))
    else:
        add("stitch_count", INFO, "%d stitches, about %s min at 600 spm" % (d.stitch_count, metrics.sewing_minutes(d)))
    distinct = len(set(d.colors))
    msg = "%d thread change(s), %d colour block(s), %d distinct colour(s)" % (d.color_changes + d.stops, n_colors, distinct)
    if max_colors and distinct > max_colors:
        add("colors", FAIL, msg + "; over the limit of %d" % max_colors)
    elif n_colors > distinct:
        add("colors", INFO, msg + "; a thread comes back %d time(s). Fine when layering needs it, otherwise reorder to save changes" % (n_colors - distinct))
    else:
        add("colors", PASS if n_colors <= 15 else WARN, msg + ("" if n_colors <= 15 else "; many changes for a single-needle machine"))

    # ---- stitch lengths
    limit = fmt.get("max_stitch_mm", 12.1)
    if ls["max"] > limit + 0.05:
        add("stitch_length", FAIL, "longest stitch %.1f mm is over what %s can encode (%.1f mm)" % (ls["max"], ext.upper(), limit))
    else:
        over9 = sum(1 for r in d.runs for L in stitchio.stitch_lengths(r) if L > 9.0)
        if over9:
            add("stitch_length", WARN, "%d stitch(es) over 9 mm (longest %.1f): long floats snag, split the satin or shorten the stitch" % (over9, ls["max"]))
        else:
            add("stitch_length", PASS, "longest stitch %.1f mm, median %.1f mm" % (ls["max"], ls["median"]))
    tiny_pct = 100.0 * ls["tiny"] / max(1, ls["count"])
    if tiny_pct > 5:
        add("tiny_stitches", FAIL, "%.1f%% of stitches are under 0.3 mm: thread will shred and the needle will hammer one spot" % tiny_pct)
    elif tiny_pct > 1.5:
        add("tiny_stitches", WARN, "%.1f%% of stitches are under 0.3 mm (a clean file stays below 1%%)" % tiny_pct)
    else:
        add("tiny_stitches", PASS, "%d stitches under 0.3 mm (%.2f%%)" % (ls["tiny"], tiny_pct))

    # ---- jumps and trims
    long_jumps = [r.jump_in_mm for r in d.runs if not r.trimmed_before and r.jump_in_mm > 6.0]
    if long_jumps:
        add("jumps", WARN, "%d travel(s) over 6 mm without a trim (longest %.1f mm): the thread will lie across the design and need hand cutting" % (len(long_jumps), max(long_jumps)))
    else:
        add("jumps", PASS, "%d trim(s), no long untrimmed travel" % d.trim_count)

    # ---- density
    g = metrics.density_grids(d, cell=1.0)
    stitched = g["thread"] > 0.5
    needle_peak = float(g["needle"].max())
    thread_peak = float(g["thread"].max())
    thread_med = float(np.median(g["thread"][stitched])) if stitched.any() else 0.0
    over_area = float((g["thread"] > 16.0).sum()) * g["cell"] ** 2
    over_pct = 100.0 * over_area / max(1.0, float(stitched.sum()) * g["cell"] ** 2)
    hs = []
    if needle_peak > fab["needle_fail"]:
        st = FAIL
    elif needle_peak > fab["needle_warn"]:
        st = WARN
    else:
        st = PASS
    if st != PASS:
        hs = metrics.hotspots(g["needle"], g["x0"], g["y0"], g["cell"], fab["needle_warn"])
    add("needle_density", st, "peak %.1f needle penetrations per mm2 (%s limit: warn %d, fail %d)%s" % (
        needle_peak, fkey, fab["needle_warn"], fab["needle_fail"],
        "" if st == PASS else "; worst at " + ", ".join("(%.0f, %.0f) mm" % (x - d.bounds[0], y - d.bounds[1]) for _, x, y, _ in hs[:3])),
        peak=round(needle_peak, 1), hotspots=[dict(peak=round(p, 1), x_mm=round(x - d.bounds[0], 1), y_mm=round(y - d.bounds[1], 1), area_mm2=round(ar, 1)) for p, x, y, ar in hs])
    if thread_peak > fab["thread_fail"]:
        st = FAIL
    elif thread_peak > fab["thread_warn"] or over_pct > 4.0:
        st = WARN
    else:
        st = PASS
    hs2 = metrics.hotspots(g["thread"], g["x0"], g["y0"], g["cell"], fab["thread_warn"]) if st != PASS else []
    add("thread_density", st, "thread cover: typical %.1f, peak %.1f mm per mm2 (one fill layer is ~4.5; warn %d, fail %d); %.1f%% of the stitched area carries 3.5+ layers%s" % (
        thread_med, thread_peak, fab["thread_warn"], fab["thread_fail"], over_pct,
        "" if not hs2 else "; worst at " + ", ".join("(%.0f, %.0f) mm" % (x - d.bounds[0], y - d.bounds[1]) for _, x, y, _ in hs2[:3])),
        peak=round(thread_peak, 1), typical=round(thread_med, 1),
        hotspots=[dict(peak=round(p, 1), x_mm=round(x - d.bounds[0], 1), y_mm=round(y - d.bounds[1], 1), area_mm2=round(ar, 1)) for p, x, y, ar in hs2])
    if stitched.any() and thread_med < 2.2 and ls["count"] > 500:
        add("coverage", INFO, "typical cover is light (%.1f mm per mm2): fine for line work and open fills, thin for solid fills" % thread_med)
    if density_png:
        _heatmap(g, fab, density_png)

    # ---- same design as another file
    if compare:
        o = stitchio.load(compare)
        diffs = []
        if abs(o.stitch_count - d.stitch_count) > max(3, 0.01 * d.stitch_count):
            diffs.append("stitches %d vs %d" % (d.stitch_count, o.stitch_count))
        if abs(o.width - W) > 0.5 or abs(o.height - H) > 0.5:
            diffs.append("size %.1fx%.1f vs %.1fx%.1f" % (W, H, o.width, o.height))
        if (o.color_changes + o.stops) != (d.color_changes + d.stops):
            diffs.append("thread changes %d vs %d" % (d.color_changes + d.stops, o.color_changes + o.stops))
        add("matches", FAIL if diffs else PASS, ("differs from %s: " % Path(compare).name + "; ".join(diffs)) if diffs
            else "same design as %s (stitches, size, thread changes)" % Path(compare).name)

    chart_name = "brother" if ext in ("pes", "pec") else "janome"
    thread_rows = []
    use = metrics.thread_use(d)
    for i, c in enumerate(d.colors):
        n = threads.nearest(c, chart_name)
        thread_rows.append(dict(order=i + 1, color=metrics.rgb_hex(c), nearest="%s %s %s" % (n["brand"], n["number"], n["name"]),
                                metres=use[i] if i < len(use) else 0.0))

    worst = FAIL if any(c["status"] == FAIL for c in checks) else WARN if any(c["status"] == WARN for c in checks) else PASS
    summary = dict(width_mm=round(W, 1), height_mm=round(H, 1), stitches=d.stitch_count, color_blocks=n_colors,
                   distinct_colors=distinct, thread_changes=d.color_changes + d.stops, trims=d.trim_count, jumps=d.jump_count,
                   longest_stitch_mm=round(ls["max"], 2), median_stitch_mm=round(ls["median"], 2),
                   needle_peak_per_mm2=round(needle_peak, 1), thread_peak_mm_per_mm2=round(thread_peak, 1),
                   minutes_at_600spm=metrics.sewing_minutes(d), top_thread_m=round(sum(use), 1),
                   bobbin_m=round(sum(use) / 3.0, 1), fabric=fkey)
    return dict(file=path, format=ext, status=worst, ok=worst != FAIL, summary=summary, checks=checks, threads=thread_rows)


def _heatmap(g, fab, out):
    from PIL import Image
    t = g["thread"]
    scale = 6
    lo, warn, fail = 0.0, float(fab["thread_warn"]), float(fab["thread_fail"])
    img = np.zeros(t.shape + (3,), dtype=np.uint8)
    img[...] = 245
    stops = [(0.5, (222, 235, 247)), (4.5, (107, 174, 214)), (9.0, (49, 163, 84)), (16.0, (254, 196, 79)),
             (warn, (240, 100, 40)), (fail, (165, 15, 21))]
    for i in range(len(stops) - 1):
        (a, ca), (b, cb) = stops[i], stops[i + 1]
        m = (t >= a) & (t < b)
        f = ((t - a) / max(1e-6, b - a))[..., None]
        col = np.asarray(ca) * (1 - f) + np.asarray(cb) * f
        img[m] = col[m].astype(np.uint8)
    img[t >= fail] = stops[-1][1]
    Image.fromarray(img).resize((t.shape[1] * scale, t.shape[0] * scale), Image.NEAREST).save(out)


def format_report(r):
    s = r.get("summary", {})
    lines = ["%s  [%s]" % (r["file"], r["status"])]
    if s:
        lines.append("  %.1f x %.1f mm | %d stitches | %d colour block(s), %d thread change(s) | %d trims | ~%s min | top thread %.1f m" % (
            s["width_mm"], s["height_mm"], s["stitches"], s["color_blocks"], s["thread_changes"], s["trims"],
            s["minutes_at_600spm"], s["top_thread_m"]))
    for c in r["checks"]:
        lines.append("  %-4s %-15s %s" % (c["status"], c["id"], c["message"]))
    return "\n".join(lines)


def main(a):
    reports = [check(f, hoop=a.hoop, margin=a.margin, fabric=a.fabric, max_stitches=a.max_stitches,
                     max_colors=a.max_colors, density_png=a.density_png, compare=a.compare) for f in a.files]
    if a.json:
        print(json.dumps(reports if len(reports) > 1 else reports[0], indent=2))
    else:
        print("\n\n".join(format_report(r) for r in reports))
    bad = any(r["status"] == FAIL or (a.strict and r["status"] == WARN) for r in reports)
    return 1 if bad else 0
