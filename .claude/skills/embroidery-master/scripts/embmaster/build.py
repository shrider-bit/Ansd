"""Design SVG -> stitches (Ink/Stitch) -> machine files, each one read back and validated."""
import io
import json
import tempfile
import zipfile
from pathlib import Path

import pyembroidery as pe

from . import env, metrics, preview, stitchio, svgdoc, threads, validate


def _formats(spec):
    fmts = [f.strip().lower().lstrip(".") for f in spec.split(",") if f.strip()]
    ok = set(stitchio.supported_write_extensions())
    bad = [f for f in fmts if f not in ok]
    if bad:
        raise ValueError("cannot write: %s (writable: %s)" % (", ".join(bad), ", ".join(sorted(ok))))
    return fmts


def _with_trims(svg, trim_mm):
    """Copy of the design with a trim after every object whose exit travel is trim_mm or longer.

    Machines that cannot trim (and DST readers) otherwise drag thread across the design. The design file itself
    is left alone; the copy sits beside it so relative links keep working."""
    data, err = env.run_inkstitch(["--extension=jump_to_trim", "--minimum-jump-length=%g" % trim_mm,
                                   "--use-command-symbols=False"], svg)
    if b"<svg" not in data[:4000]:
        return None, err
    tmp = Path(tempfile.mkstemp(prefix=".%s-trim-" % svg.stem, suffix=".svg", dir=str(svg.parent))[1])
    tmp.write_bytes(data)
    return tmp, err


def stitch(svg, formats=("jef", "pes", "dst"), out=None, name=None, hoop=None, do_preview=True, px_per_mm=None,
           trim_mm=3.0):
    svg = Path(svg).resolve()
    tree, root = svgdoc.load(svg)
    m = svgdoc.meta(root)
    if not svgdoc.shapes(root):
        raise ValueError("%s has no shapes to stitch" % svg)
    hoop = hoop or m["hoop"]
    out = Path(out) if out else svg.parent
    out.mkdir(parents=True, exist_ok=True)
    name = name or svg.stem
    args = ["--extension=zip", "--custom-file-name=%s" % name] + ["--format-%s=True" % f for f in formats]
    src, tmp = svg, None
    if trim_mm and trim_mm > 0:
        tmp, _ = _with_trims(svg, trim_mm)
        src = tmp or svg
    try:
        data, err = env.run_inkstitch(args, src)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)
    if not data[:2] == b"PK":
        raise env.EngineError("Ink/Stitch wrote no files. Its message:\n%s" % (err or "(none)")[-3000:])
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for n in z.namelist():
            ext = Path(n).suffix.lower().lstrip(".")
            if ext in formats:
                dst = out / ("%s.%s" % (name, ext))
                dst.write_bytes(z.read(n))
                files[ext] = dst
    missing = [f for f in formats if f not in files]
    if missing:
        raise env.EngineError("Ink/Stitch did not produce: %s\n%s" % (", ".join(missing), err[-2000:]))
    return _finish(files, formats, out, name, hoop, m["fabric"], do_preview, px_per_mm, engine_notes=err)


def _finish(files, formats, out, name, hoop, fabric, do_preview, px_per_mm, engine_notes=""):
    first = files[formats[0]]
    reports = []
    for f in formats:
        reports.append(validate.check(files[f], hoop=hoop, fabric=fabric, compare=str(first) if files[f] != first else None))
    # colour source: the first format that keeps thread colours
    color_src = next((files[f] for f in formats if f not in ("dst", "exp")), first)
    d = stitchio.load(color_src)
    sheet = out / ("%s-colors.txt" % name)
    use = metrics.thread_use(d)
    lines = ["%s  %.1f x %.1f mm  %d stitches" % (name, d.width, d.height, d.stitch_count), "",
             "Thread order (needed at the machine for DST/EXP, which store no colours):"]
    for i, c in enumerate(d.colors):
        j, b = threads.nearest(c, "janome"), threads.nearest(c, "brother")
        lines.append("%2d. %s  Janome %s %s | Brother %s %s | %.1f m" % (i + 1, metrics.rgb_hex(c), j["number"], j["name"], b["number"], b["name"], use[i]))
    lines += ["", "Bobbin: about %.1f m" % (sum(use) / 3.0)]
    sheet.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = dict(name=name, out=str(out), files={k: str(v) for k, v in files.items()}, colors=str(sheet),
                  hoop=hoop, fabric=fabric, reports=reports,
                  status=max((r["status"] for r in reports), key=["PASS", "WARN", "FAIL"].index),
                  summary=reports[0]["summary"])
    if do_preview:
        png = out / ("%s-preview.png" % name)
        preview.render(d, png, px_per_mm=px_per_mm, hoop=None, sheet=True)
        result["preview"] = str(png)
        heat = out / ("%s-density.png" % name)
        validate.check(color_src, hoop=hoop, fabric=fabric, density_png=str(heat))
        result["density_map"] = str(heat)
    notes = [ln for ln in (engine_notes or "").splitlines() if ln.strip()]
    if notes:
        result["engine_notes"] = notes[-12:]
    (out / ("%s-report.json" % name)).write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result


def convert(src, formats, out=None, hoop=None):
    src = Path(src)
    pattern = stitchio.read_pattern(src)
    out = Path(out) if out else src.parent
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for f in formats:
        dst = out / ("%s.%s" % (src.stem, f))
        if dst.resolve() == src.resolve():
            files[f] = src
            continue
        pe.write(pattern, str(dst))
        files[f] = dst
    return _finish(files, formats, out, src.stem, hoop, "woven", True, None)


def _print(result, as_json):
    if as_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return
    for r in result["reports"]:
        print(validate.format_report(r))
        print()
    print("files:   " + "  ".join(result["files"].values()))
    print("colours: " + result["colors"])
    if "preview" in result:
        print("preview: " + result["preview"])
    for n in result.get("engine_notes", []):
        print("engine:  " + n)
    print("\nRESULT: %s" % result["status"])


def main(a):
    r = stitch(a.svg, _formats(a.formats), a.out, a.name, a.hoop, not a.no_preview, a.px_per_mm, a.trim_mm)
    _print(r, a.json)
    return 1 if r["status"] == "FAIL" else 0


def main_convert(a):
    r = convert(a.file, _formats(a.formats), a.out, a.hoop)
    _print(r, a.json)
    return 1 if r["status"] == "FAIL" else 0
