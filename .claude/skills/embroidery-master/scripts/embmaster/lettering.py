"""Lettering. Two kinds of font:

stitched  Ink/Stitch's own fonts: every letter was digitized by hand as satin columns. Best stitch quality,
          fixed style, and a size window (each font says how far it scales). Arabic: Malika and Hasoub.
outline   Any TrueType/OpenType font. The text is shaped with HarfBuzz (so Arabic joins correctly and mixed
          Arabic/English lines order themselves), then each connected piece is planned as satin columns, or
          filled when it is too wide or the plan cannot be verified.
"""
import copy
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path

from lxml import etree
from shapely import affinity

from . import env, fabrics, shaping, svgdoc
from .svgdoc import INKSCAPE, INKSTITCH, SVG, q

PLANNER_FABRIC = {"woven": "standard", "knit": "knit", "towel": "fleece", "denim": "twill", "cap": "cap",
                  "leather": "standard", "silk": "standard"}
DEFAULT_OUTLINE = {"arabic": "amiri-bold", "hebrew": None, "latin": "montserrat"}
DEFAULT_STITCHED = {"arabic": "malika"}


def _norm(s):
    return re.sub(r"[^a-z0-9؀-ۿ]+", "", (s or "").lower())


def outline_fonts():
    out = []
    d = env.fonts_dir()
    if d.is_dir():
        for f in sorted(d.glob("*/*.[to]tf")):
            key = re.sub(r"\[.*?\]", "", f.stem).lower()
            key = key[:-8] if key.endswith("-regular") and len(list(f.parent.glob("*.[to]tf"))) == 1 else key
            out.append(dict(kind="outline", name=key, path=str(f)))
    return out


def stitched_fonts():
    out = []
    d = env.inkstitch_fonts_dir()
    if not d:
        return out
    for fj in sorted(d.glob("*/font.json")):
        try:
            j = json.loads(fj.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        kw = [k.lower() for k in j.get("keywords", [])]
        script = "arabic" if "arabic" in kw else "hebrew" if ("hebrew" in kw or "hebrew" in fj.parent.name.lower()) else "latin"
        size = float(j.get("size", 0) or 0)
        out.append(dict(kind="stitched", name=j.get("name", fj.parent.name), id=fj.parent.name, script=script,
                        rtl=j.get("text_direction") == "rtl", size_mm=size,
                        min_mm=round(size * float(j.get("min_scale", 1)), 1), max_mm=round(size * float(j.get("max_scale", 1)), 1),
                        min_scale=float(j.get("min_scale", 1)), max_scale=float(j.get("max_scale", 1)),
                        keywords=kw, description=(j.get("description") or "")[:160]))
    return out


def _outline_script(path):
    from fontTools.ttLib import TTFont
    cm = TTFont(path, lazy=True).getBestCmap()
    s = []
    if 0x0628 in cm:
        s.append("arabic")
    if 0x05D0 in cm:
        s.append("hebrew")
    if 0x41 in cm:
        s.append("latin")
    return s


def resolve_font(name, text, height_mm=None):
    script = shaping.script_of(text)
    if name and Path(name).suffix.lower() in (".ttf", ".otf") and Path(name).is_file():
        return dict(kind="outline", name=Path(name).stem, path=str(Path(name)))
    st, ol = stitched_fonts(), outline_fonts()
    if name:
        n = _norm(name)
        for group in (ol, st):
            for f in group:
                if n in (_norm(f["name"]), _norm(f.get("id"))):
                    return f
        for group in (ol, st):
            hits = [f for f in group if _norm(f["name"]).startswith(n) or _norm(f.get("id")).startswith(n)]
            if hits:
                return hits[0]
        raise ValueError("no font named %r. See: emb fonts" % name)
    want = DEFAULT_STITCHED.get(script)
    if want:
        f = next((f for f in st if f["id"] == want), None)
        if f and (height_mm is None or f["min_mm"] <= height_mm <= f["max_mm"]):
            return f
    want = DEFAULT_OUTLINE.get(script)
    f = next((f for f in ol if f["name"] == want), None)
    if f:
        return f
    raise ValueError("no default font for %s text; choose one with --font (emb fonts)" % script)


# ---------------------------------------------------------------- stitched fonts
def _add_stitched(root, design_path, text, font, a, m):
    size = font["size_mm"] or 20.0
    height = a.height_mm or size
    notes = []

    def run(scale_pct):
        with tempfile.TemporaryDirectory() as td:
            tpl = Path(td) / "template.svg"
            svgdoc.new(tpl, "%gx%g" % (m["width"], m["height"]), m["fabric"])
            args = ["--extension=batch_lettering", "--text=%s" % text.replace("\n", "\\n"), "--font=%s" % font["name"],
                    "--scale=%d" % scale_pct, "--trim=%s" % ("off" if a.trim == "none" else a.trim),
                    "--text-align=%s" % a.align, "--file-formats=svg"]
            data, err = env.run_inkstitch(args, tpl)
            if data[:2] != b"PK":
                raise env.EngineError("lettering with %s failed:\n%s" % (font["name"], err[-2000:]))
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                svg_bytes = z.read(z.namelist()[0])
            out = Path(td) / "lettered.svg"
            out.write_bytes(svg_bytes)
            tree, r = svgdoc.load(out)
            g = next((e for e in r.iter(q(SVG, "g")) if e.get(q(INKSTITCH, "lettering")) is not None), None)
            if g is None or not list(g.iter(q(SVG, "path"))):
                raise ValueError("font %s has no glyphs for this text" % font["name"])
            ids = {e.get("id") for e in g.iter() if e.get("id")}
            bb = [b for i, b in svgdoc.bboxes(out).items() if i in ids]
            if not bb:
                raise ValueError("font %s produced no measurable letters for %r" % (font["name"], text))
            box = (min(b[0] for b in bb), min(b[1] for b in bb), max(b[2] for b in bb), max(b[3] for b in bb))
            return copy.deepcopy(g), box, err

    lo, hi = int(round(font["min_scale"] * 100)), int(round(font["max_scale"] * 100))
    scale = int(round(100.0 * height / size))
    if a.width_mm:
        _, box, _ = run(100)
        scale = int(round(100.0 * a.width_mm / max(1e-6, box[2] - box[0])))
    if scale < lo or scale > hi:
        notes.append("%s only scales %d-%d%% (%.1f-%.1f mm letters); asked for %d%%, using %d%%. For other sizes use an outline font."
                     % (font["name"], lo, hi, font["min_mm"], font["max_mm"], scale, max(lo, min(hi, scale))))
        scale = max(lo, min(hi, scale))
    g, box, err = run(scale)
    cx, cy = svgdoc.parse_at(a.at, m)
    dx, dy = cx - (box[0] + box[2]) / 2.0, cy - (box[1] + box[3]) / 2.0
    wrap = svgdoc.add_group(root, a.name or "text: %s" % text[:30], "translate(%.3f,%.3f)" % (dx, dy))
    prefix = wrap.get("id") + "_"
    colors = set()
    for e in g.iter():
        if e.get("id"):
            e.set("id", prefix + e.get("id"))
        colors.update(c.lower() for c in re.findall(r"(?:stroke|fill)\s*:\s*(#[0-9a-fA-F]{3,6})", e.get("style", "")))
    if a.color and len(colors) <= 1:
        for e in g.iter():
            st = e.get("style")
            if st:
                e.set("style", re.sub(r"((?:stroke|fill)\s*:\s*)#[0-9a-fA-F]{3,6}", r"\g<1>" + a.color, st))
    wrap.append(g)
    return dict(kind="stitched", font=font["name"], scale_pct=scale, letter_height_mm=round(size * scale / 100.0, 1),
                width_mm=round(box[2] - box[0], 1), height_mm=round(box[3] - box[1], 1),
                centre_mm=[round(cx, 1), round(cy, 1)], group=wrap.get("id"), notes=notes)


# ---------------------------------------------------------------- outline fonts
def _add_outline(tree, root, design_path, text, font, a, m):
    fkey, fab = fabrics.get(a.fabric or m["fabric"])
    of = shaping.OutlineFont(font["path"], a.weight)
    height = a.height_mm or 12.0
    pieces, info = shaping.text_to_pieces(of, text, height, a.spacing, align=a.align)
    if a.width_mm:
        height *= a.width_mm / info["width_mm"]
        pieces, info = shaping.text_to_pieces(of, text, height, a.spacing, align=a.align)
    notes = []
    if info["missing_glyphs"]:
        notes.append("font %s has no glyph for: %s" % (font["name"], " ".join(info["missing_glyphs"])))
    cx, cy = svgdoc.parse_at(a.at, m)
    dx, dy = cx - info["width_mm"] / 2.0, cy - info["height_mm"] / 2.0
    pieces = [affinity.translate(p, dx, dy) for p in pieces]
    members = [[affinity.translate(q, dx, dy) for q in grp] for grp in info["members"]]
    g = svgdoc.add_group(root, a.name or "text: %s" % text[:30])
    ids = []
    widths = []
    for i, p in enumerate(pieces):
        w = 2 * p.area / p.length if p.length else 0
        widths.append(w)
        nxt = pieces[i + 1] if i + 1 < len(pieces) else None
        trim = nxt is None or p.distance(nxt) > 2.0
        el = svgdoc.add_path(g, shaping.polygon_path(p), a.color, svgdoc.fill_params(fab, angle=45, small=True, trim=trim),
                             root, prefix=g.get("id") + "_l")
        ids.append(el.get("id"))
    svgdoc.save(tree, design_path)
    stroke = info["stroke_width_mm"]
    if stroke < 0.9:
        notes.append("strokes are about %.1f mm wide: too thin to sew cleanly. Use taller letters or a bolder font (satin wants 1-7 mm)." % stroke)
    result = dict(kind="outline", font=font["name"], weight=info["weight"], letter_height_mm=round(height, 1),
                  width_mm=info["width_mm"], height_mm=info["height_mm"], centre_mm=[round(cx, 1), round(cy, 1)],
                  pieces=len(pieces), stroke_width_mm=stroke, group=g.get("id"), notes=notes)
    style = a.style
    if style == "auto" and stroke > 6.5:
        style = "fill"
        notes.append("strokes are about %.1f mm wide: sewn as fills, which wear better than very long satin stitches" % stroke)
    if style in ("auto", "satin"):
        fallback = "satin" if a.style == "satin" else "fill"
        plan = plan_satin(design_path, ids, fkey, fallback=fallback)
        satin, filled = plan["satin"], plan["filled"]
        notes.extend(plan["notes"])
        # A joined word (script fonts, Arabic) that cannot be planned as one shape is planned letter by letter
        # instead: the letters overlap slightly where they join, which is how lettering is normally digitized.
        redo = [(sid, members[ids.index(sid)]) for sid in plan["failed_ids"] if sid in ids and len(members[ids.index(sid)]) > 1]
        if redo:
            tree, root = svgdoc.load(design_path)
            g = next(e for e in root.iter() if e.get("id") == result["group"])
            new_ids = []
            for sid, parts in redo:
                old_el = next((e for e in root.iter() if e.get("id") == sid), None)
                holder = old_el.getparent() if old_el is not None else g
                at = list(holder).index(old_el) if old_el is not None else len(holder)
                if old_el is not None:
                    holder.remove(old_el)
                for j, q in enumerate(parts):
                    el = svgdoc.add_path(g, shaping.polygon_path(q), a.color,
                                         svgdoc.fill_params(fab, angle=45, small=True, trim=(j == len(parts) - 1)),
                                         root, prefix=sid + "_g")
                    g.remove(el)
                    holder.insert(at + j, el)
                    new_ids.append(el.get("id"))
            svgdoc.save(tree, design_path)
            plan2 = plan_satin(design_path, new_ids, fkey, fallback=fallback)
            satin += plan2["satin"]
            filled += plan2["filled"] - len(redo)
            notes.extend(plan2["notes"])
            notes.append("%d joined piece(s) were planned letter by letter (%d letters)" % (len(redo), len(new_ids)))
            result["pieces"] = len(ids) - len(redo) + len(new_ids)
        result.update(satin_shapes=satin, filled_shapes=filled)
        if filled:
            notes.append("%d of %d pieces stayed as fills because no verified satin plan was found" % (filled, result["pieces"]))
    else:
        result.update(satin_shapes=0, filled_shapes=len(ids))
    return result


def plan_satin(design_path, ids, fabric_key="woven", fallback="fill"):
    """Turn filled shapes into satin columns with cli-anything-inkstitch's verified planner. Edits the SVG in place."""
    design_path = Path(design_path).resolve()
    notes = []
    with tempfile.TemporaryDirectory() as td:
        proj = str(Path(td) / "plan.inkstitch-cli.json")
        env.run_cli(["document", "open", "--project", proj, "--svg", str(design_path), "--force"])
        rc, out, err = env.run_cli(["--json", "-p", proj, "tools", "shapes-to-satin", "--ids", ",".join(ids),
                                    "--fallback", fallback, "--fabric", PLANNER_FABRIC.get(fabric_key, "standard")], check=False)
    if rc != 0:
        notes.append("satin planner did not run (%s); shapes left as fills" % (err or out).strip().splitlines()[-1][:200])
        return dict(satin=0, filled=len(ids), notes=notes, failed_ids=[])
    try:
        j = json.loads(out)
    except ValueError:
        return dict(satin=0, filled=len(ids), notes=["satin planner output was not understood; check the preview"], failed_ids=[])
    shapes = j.get("shapes", [])
    filled = [s for s in shapes if s.get("stitch") == "fill" or s.get("plan_ok") is False]
    return dict(satin=len(shapes) - len(filled), filled=len(filled), notes=notes,
                failed_ids=[s.get("shape") for s in filled if s.get("shape")])


def main(a):
    tree, root = svgdoc.ensure(a.into, a.hoop, a.fabric)
    m = svgdoc.meta(root)
    font = resolve_font(a.font, a.text, a.height_mm)
    script = shaping.script_of(a.text)
    if font["kind"] == "stitched":
        if font["script"] != script and script != "latin":
            raise ValueError("%s is a %s font; this text is %s. See: emb fonts --script %s" % (font["name"], font["script"], script, script))
        r = _add_stitched(root, a.into, a.text, font, a, m)
        svgdoc.save(tree, a.into)
    else:
        r = _add_outline(tree, root, a.into, a.text, font, a, m)
    r.update(text=a.text, script=script, into=str(a.into))
    half_w, half_h = r["width_mm"] / 2.0, r["height_mm"] / 2.0
    cx, cy = r["centre_mm"]
    if cx - half_w < 0 or cy - half_h < 0 or cx + half_w > m["width"] or cy + half_h > m["height"]:
        r["notes"].append("text is %.1f x %.1f mm and runs outside the %g x %g mm hoop: lower --height-mm or use --width-mm %g"
                          % (r["width_mm"], r["height_mm"], m["width"], m["height"], m["width"] - 10))
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
    else:
        print("added %r with %s (%s): %.1f x %.1f mm, letters %.1f mm, centre %s" % (
            a.text, r["font"], r["kind"], r["width_mm"], r["height_mm"], r["letter_height_mm"], r["centre_mm"]))
        if r["kind"] == "outline":
            print("  %d piece(s): %d satin, %d fill; strokes about %.1f mm wide" % (r["pieces"], r["satin_shapes"], r["filled_shapes"], r["stroke_width_mm"]))
        for n in r["notes"]:
            print("  note: " + n)
    return 0


def main_fonts(a):
    rows = []
    if a.kind in ("outline", "any"):
        for f in outline_fonts():
            scripts = _outline_script(f["path"])
            if a.script != "any" and a.script not in scripts:
                continue
            rows.append(dict(kind="outline", name=f["name"], scripts=scripts, sizes="any (strokes should end up 1-7 mm wide)", path=f["path"]))
    if a.kind in ("stitched", "any"):
        for f in stitched_fonts():
            if a.script != "any" and a.script != f["script"]:
                continue
            rows.append(dict(kind="stitched", name=f["name"], id=f["id"], scripts=[f["script"]],
                             sizes="%.0f-%.0f mm" % (f["min_mm"], f["max_mm"]), keywords=f["keywords"]))
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
    else:
        for r in rows:
            print("%-8s %-32s %-14s %-26s %s" % (r["kind"], r["name"], "+".join(r["scripts"]), r["sizes"], " ".join(r.get("keywords", []))[:60]))
    return 0
