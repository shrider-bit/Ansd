"""Command line for the embroidery-master tools: `emb <command> ...`."""
import argparse
import json
import sys
from pathlib import Path

from . import __version__, env


def _print(obj, as_json):
    if as_json:
        print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))
    else:
        print(obj if isinstance(obj, str) else json.dumps(obj, indent=2, ensure_ascii=False, default=str))


# ---------------------------------------------------------------- doctor
def cmd_doctor(a):
    import importlib
    import subprocess
    rows, ok = [], True

    def row(name, good, detail, required=True):
        nonlocal ok
        rows.append((name, "ok" if good else ("MISSING" if required else "absent"), detail))
        if required and not good:
            ok = False

    ink = env.inkstitch_bin()
    ver = ""
    if ink:
        v = Path(ink).resolve().parent / "VERSION"
        ver = v.read_text().strip() if v.exists() else ""
    row("Ink/Stitch engine", bool(ink), ("%s  %s" % (ink, ver)) if ink else "run scripts/setup.sh")
    if ink and a.deep:
        try:
            p = subprocess.run([ink, "--extension=output", "--help"], capture_output=True, timeout=120)
            row("Ink/Stitch starts", p.returncode == 0, "exit %d" % p.returncode)
        except Exception as e:  # noqa: BLE001
            row("Ink/Stitch starts", False, str(e))
    cli = env.cli_bin()
    row("cli-anything-inkstitch", bool(cli), cli or "run scripts/setup.sh")
    for mod, why, req in (("pyembroidery", "read/write JEF PES DST", True), ("PIL", "previews", True),
                          ("numpy", "", True), ("shapely", "geometry", True), ("scipy", "density maps", True),
                          ("vtracer", "line-art tracing in cli-anything-inkstitch", False), ("uharfbuzz", "Arabic/Latin text shaping", True),
                          ("fontTools", "font outlines", True), ("svgelements", "SVG geometry", True),
                          ("lxml", "SVG editing", True), ("olefile", "Wilcom EMB info", False)):
        try:
            m = importlib.import_module(mod)
            row(mod, True, "%s %s" % (getattr(m, "__version__", ""), ("- " + why) if why else ""), req)
        except Exception:  # noqa: BLE001
            row(mod, False, why, req)
    fd = env.fonts_dir()
    n = len(list(fd.glob("*/*.ttf"))) if fd.is_dir() else 0
    row("bundled outline fonts", n > 0, "%d in %s" % (n, fd))
    ifd = env.inkstitch_fonts_dir()
    n2 = len([d for d in ifd.iterdir() if (d / "font.json").exists()]) if ifd else 0
    row("Ink/Stitch stitched fonts", n2 > 0, "%d in %s" % (n2, ifd) if ifd else "comes with the engine", required=False)
    report = dict(ok=ok, version=__version__, prefix=str(env.prefix()), skill_dir=str(env.SKILL_DIR),
                  checks=[dict(name=r[0], status=r[1], detail=r[2]) for r in rows])
    if a.json:
        _print(report, True)
    else:
        w = max(len(r[0]) for r in rows)
        for r in rows:
            print("%-*s  %-7s  %s" % (w, r[0], r[1], r[2]))
        print("\nembroidery-master %s: %s" % (__version__, "ready" if ok else "NOT ready - run scripts/setup.sh"))
    return 0 if ok else 1


# ---------------------------------------------------------------- hoops
def cmd_hoops(a):
    from . import hoops
    rows = []
    for name, (w, h, brand, note) in hoops.HOOPS.items():
        if a.brand and brand != a.brand:
            continue
        if a.fit:
            fw, fh = [float(v) for v in a.fit.lower().split("x")]
            good, rot = hoops.fits(fw, fh, (name, w, h), a.margin)
            if not good:
                continue
        rows.append(dict(name=name, width_mm=w, height_mm=h, brand=brand, format=hoops.FORMAT_FOR_BRAND.get(brand), note=note))
    if a.json:
        _print(rows, True)
    else:
        for r in rows:
            print("%-18s %4g x %-4g mm  %-10s .%-3s  %s" % (r["name"], r["width_mm"], r["height_mm"], r["brand"], r["format"], r["note"]))
    return 0


# ---------------------------------------------------------------- lazy commands
def cmd_validate(a):
    from . import validate
    return validate.main(a)


def cmd_preview(a):
    from . import preview
    return preview.main(a)


def cmd_analyze(a):
    from . import analyze
    return analyze.main(a)


def cmd_new(a):
    from . import svgdoc
    return svgdoc.main_new(a)


def cmd_image(a):
    from . import trace
    return trace.main(a)


def cmd_text(a):
    from . import lettering
    return lettering.main(a)


def cmd_fonts(a):
    from . import lettering
    return lettering.main_fonts(a)


def cmd_stitch(a):
    from . import build
    return build.main(a)


def cmd_convert(a):
    from . import build
    return build.main_convert(a)


def cmd_info(a):
    from . import svgdoc
    return svgdoc.main_info(a)


def cmd_style(a):
    from . import svgdoc
    return svgdoc.main_style(a)


def cmd_threads(a):
    from . import threads
    return threads.main(a)


def build_parser():
    p = argparse.ArgumentParser(prog="emb", description="Machine embroidery digitizing tools (embroidery-master skill).")
    p.add_argument("--version", action="version", version="embroidery-master " + __version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("doctor", help="check that the engine and libraries are installed")
    s.add_argument("--deep", action="store_true", help="also start Ink/Stitch once")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_doctor)

    s = sub.add_parser("hoops", help="list machine hoops, or the ones a size fits")
    s.add_argument("--brand", choices=["janome", "brother", "bernina", "viking", "generic", "commercial"])
    s.add_argument("--fit", metavar="WxH", help="only hoops that hold a design of this size in mm")
    s.add_argument("--margin", type=float, default=0.0)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_hoops)

    s = sub.add_parser("new", help="start an empty design sized to a hoop")
    s.add_argument("svg")
    s.add_argument("--hoop", default="100x100", help="hoop name or WxH in mm")
    s.add_argument("--fabric", default="woven", help="woven, knit, towel, denim, cap, leather, fleece, silk")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_new)

    s = sub.add_parser("image", help="turn a picture into embroidery objects (fills, satins, outlines)")
    s.add_argument("image")
    s.add_argument("--into", required=True, help="design SVG to add to (created if missing)")
    s.add_argument("--hoop", default=None, help="hoop for a new design")
    s.add_argument("--width-mm", type=float, help="finished width of the artwork")
    s.add_argument("--height-mm", type=float, help="finished height (give one of width/height)")
    s.add_argument("--at", default=None, help="centre 'x,y' in mm from the top-left of the hoop (default: centre)")
    s.add_argument("--colors", type=int, default=6, help="number of thread colours to reduce to")
    s.add_argument("--background", default="auto", help="auto, none, or a colour like #ffffff to drop")
    s.add_argument("--min-area-mm2", type=float, default=1.5, help="drop specks smaller than this")
    s.add_argument("--detail", choices=["low", "medium", "high"], default="medium")
    s.add_argument("--outline", choices=["none", "run", "bean", "satin"], default="none",
                   help="add a contour around the whole motif (its silhouette and openings)")
    s.add_argument("--outline-color", default=None, help="colour of that contour (default: the darkest colour found)")
    s.add_argument("--inner-background", choices=["keep", "drop"], default="keep",
                   help="areas enclosed by the artwork that have the background colour: sew them (keep) or leave fabric (drop)")
    s.add_argument("--map", default=None, help="where to write the colour-region map PNG (default: beside the design)")
    s.add_argument("--satin", choices=["auto", "never"], default="auto",
                   help="auto: narrow shapes become satin columns when the planner can verify them")
    s.add_argument("--fabric", default=None)
    s.add_argument("--name", default=None, help="group label")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_image)

    s = sub.add_parser("text", help="add lettering (Arabic, English or mixed)")
    s.add_argument("text")
    s.add_argument("--into", required=True)
    s.add_argument("--hoop", default=None)
    s.add_argument("--font", default=None, help="font name from `emb fonts`, or a .ttf/.otf path")
    s.add_argument("--height-mm", type=float, default=None, help="letter height in mm")
    s.add_argument("--width-mm", type=float, default=None, help="scale so the line is this wide")
    s.add_argument("--at", default=None, help="centre 'x,y' in mm (default: centre of the hoop)")
    s.add_argument("--color", default="#1a1a1a")
    s.add_argument("--style", choices=["auto", "satin", "fill"], default="auto")
    s.add_argument("--weight", type=float, default=None, help="weight for variable fonts, e.g. 700")
    s.add_argument("--spacing", type=float, default=0.0, help="extra letter spacing, percent of height (Latin only)")
    s.add_argument("--align", choices=["left", "center", "right"], default="center")
    s.add_argument("--trim", choices=["none", "word", "glyph", "line"], default="word")
    s.add_argument("--fabric", default=None)
    s.add_argument("--name", default=None)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_text)

    s = sub.add_parser("fonts", help="list lettering fonts")
    s.add_argument("--script", choices=["arabic", "latin", "hebrew", "any"], default="any")
    s.add_argument("--kind", choices=["stitched", "outline", "any"], default="any")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_fonts)

    s = sub.add_parser("info", help="list the objects in a design SVG with their stitch settings")
    s.add_argument("svg")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_info)

    s = sub.add_parser("style", help="set stitch settings on objects in a design SVG")
    s.add_argument("svg")
    s.add_argument("--ids", required=True, help="comma-separated ids, or 'all', or 'color:#rrggbb'")
    s.add_argument("--type", choices=["fill", "satin", "run", "bean", "zigzag", "keep"], default="keep")
    s.add_argument("--set", action="append", default=[], metavar="NAME=VALUE",
                   help="any Ink/Stitch parameter, e.g. --set angle=45 --set row_spacing_mm=0.25")
    s.add_argument("--color", default=None)
    s.add_argument("--fabric", default=None, help="apply this fabric's defaults for the chosen type")
    s.add_argument("--order", choices=["keep", "first", "last"], default="keep", help="move the objects in sewing order")
    s.add_argument("--delete", action="store_true")
    s.set_defaults(fn=cmd_style)

    s = sub.add_parser("stitch", help="digitize a design SVG and write validated machine files")
    s.add_argument("svg")
    s.add_argument("--formats", default="jef,pes,dst")
    s.add_argument("--out", default=None, help="output folder (default: next to the SVG)")
    s.add_argument("--name", default=None, help="file name stem")
    s.add_argument("--hoop", default=None, help="hoop to validate against (default: the design's)")
    s.add_argument("--no-preview", action="store_true")
    s.add_argument("--trim-mm", type=float, default=3.0, help="add a trim wherever the thread would travel this far between objects (0 = leave jumps as they are)")
    s.add_argument("--px-per-mm", type=float, default=None)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_stitch)

    s = sub.add_parser("convert", help="convert a stitch file to other machine formats, then validate")
    s.add_argument("file")
    s.add_argument("--formats", default="jef,pes,dst")
    s.add_argument("--out", default=None)
    s.add_argument("--hoop", default=None)
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_convert)

    s = sub.add_parser("validate", help="check a stitch file: size, hoop, density, stitch lengths, colours")
    s.add_argument("files", nargs="+")
    s.add_argument("--hoop", default=None)
    s.add_argument("--margin", type=float, default=0.0, help="keep this many mm clear inside the hoop edge")
    s.add_argument("--fabric", default="woven")
    s.add_argument("--max-stitches", type=int, default=None)
    s.add_argument("--max-colors", type=int, default=None)
    s.add_argument("--density-png", default=None, help="write a density heat map")
    s.add_argument("--compare", default=None, help="another stitch file that should hold the same design")
    s.add_argument("--strict", action="store_true", help="treat warnings as failures")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("preview", help="render a realistic thread preview of a stitch file")
    s.add_argument("file")
    s.add_argument("--out", default=None)
    s.add_argument("--px-per-mm", type=float, default=None)
    s.add_argument("--fabric-color", default="#e9e4d8")
    s.add_argument("--hoop", default=None, help="draw this hoop's field")
    s.add_argument("--plain", action="store_true", help="flat lines in sewing colours, no thread shading")
    s.add_argument("--jumps", action="store_true", help="show untrimmed jumps")
    s.add_argument("--zoom", default=None, help="crop 'x,y,w,h' in mm of the design, rendered larger")
    s.add_argument("--upto", type=int, default=None, help="stop after this many stitches (sewing progress)")
    s.add_argument("--sheet", action="store_true", help="add a legend: size, stitches, colours in order")
    s.set_defaults(fn=cmd_preview)

    s = sub.add_parser("analyze", help="measure how an existing stitch file was digitized")
    s.add_argument("file")
    s.add_argument("--out", default=None, help="write the report (markdown) and a recipe (json) here")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_analyze)

    s = sub.add_parser("threads", help="match colours to a machine thread chart")
    s.add_argument("colors", nargs="*", help="#rrggbb values; or use --file")
    s.add_argument("--file", default=None, help="stitch file to list threads for")
    s.add_argument("--chart", choices=["janome", "brother"], default="janome")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_threads)
    return p


def main(argv=None):
    a = build_parser().parse_args(argv)
    try:
        return a.fn(a) or 0
    except env.EngineError as e:
        print("emb: %s" % e, file=sys.stderr)
        return 3
    except (FileNotFoundError, ValueError) as e:
        print("emb: %s" % e, file=sys.stderr)
        return 2
