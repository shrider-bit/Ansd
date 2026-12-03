"""The design file: an SVG in millimetres, sized to the hoop, whose shapes carry Ink/Stitch settings."""
import json
import re
from pathlib import Path

from lxml import etree

from . import fabrics, hoops

SVG = "http://www.w3.org/2000/svg"
INKSCAPE = "http://www.inkscape.org/namespaces/inkscape"
SODIPODI = "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"
INKSTITCH = "http://inkstitch.org/namespace"
XLINK = "http://www.w3.org/1999/xlink"
EMB = "https://embroidery-master.local/ns"
NSMAP = {None: SVG, "inkscape": INKSCAPE, "sodipodi": SODIPODI, "inkstitch": INKSTITCH, "xlink": XLINK, "emb": EMB}
MIN_STITCH_MM = 0.4      # the engine drops stitches shorter than this, which keeps narrow fills from shredding thread


def q(ns, name):
    return "{%s}%s" % (ns, name)


def new(path, hoop="100x100", fabric="woven", force=False):
    path = Path(path)
    if path.exists() and not force:
        raise ValueError("%s exists (use --force to replace it)" % path)
    name, w, h = hoops.parse_hoop(hoop)
    fkey, _ = fabrics.get(fabric)
    root = etree.Element(q(SVG, "svg"), nsmap=NSMAP)
    root.set("width", "%gmm" % w)
    root.set("height", "%gmm" % h)
    root.set("viewBox", "0 0 %g %g" % (w, h))
    root.set(q(EMB, "hoop"), name)
    root.set(q(EMB, "fabric"), fkey)
    md = etree.SubElement(root, q(SVG, "metadata"))
    etree.SubElement(md, q(INKSTITCH, "min_stitch_len_mm")).text = str(MIN_STITCH_MM)
    etree.SubElement(md, q(INKSTITCH, "collapse_len_mm")).text = "3.0"
    etree.SubElement(md, q(INKSTITCH, "inkstitch_svg_version")).text = "3"
    path.parent.mkdir(parents=True, exist_ok=True)
    save(etree.ElementTree(root), path)
    return path


def load(path):
    parser = etree.XMLParser(remove_blank_text=True, huge_tree=True)
    tree = etree.parse(str(path), parser)
    return tree, tree.getroot()


def save(tree, path):
    tree.write(str(path), xml_declaration=True, encoding="UTF-8", pretty_print=True)


def ensure(path, hoop=None, fabric=None):
    """Open the design, creating it for `hoop` when it does not exist yet."""
    if not Path(path).exists():
        new(path, hoop or "100x100", fabric or "woven")
    tree, root = load(path)
    if fabric:
        root.set(q(EMB, "fabric"), fabrics.get(fabric)[0])
    return tree, root


def meta(root):
    vb = [float(v) for v in re.split(r"[ ,]+", root.get("viewBox", "0 0 100 100").strip())]
    hoop = root.get(q(EMB, "hoop"))
    return dict(width=vb[2], height=vb[3], hoop=hoop or "%gx%g" % (vb[2], vb[3]),
                fabric=root.get(q(EMB, "fabric")) or "woven")


def uid(root, prefix):
    used = {e.get("id") for e in root.iter() if e.get("id")}
    i = 1
    while "%s%d" % (prefix, i) in used:
        i += 1
    return "%s%d" % (prefix, i)


def add_group(root, label, transform=None):
    g = etree.SubElement(root, q(SVG, "g"))
    g.set("id", uid(root, "g"))
    g.set(q(INKSCAPE, "label"), label)
    g.set(q(INKSCAPE, "groupmode"), "layer")
    if transform:
        g.set("transform", transform)
    return g


def set_params(el, params):
    for k, v in params.items():
        key = q(INKSTITCH, k)
        if v is None:
            if key in el.attrib:
                del el.attrib[key]
            continue
        if isinstance(v, bool):
            v = "True" if v else "False"
        el.set(key, str(v))


def get_params(el):
    pre = "{%s}" % INKSTITCH
    return {k[len(pre):]: v for k, v in el.attrib.items() if k.startswith(pre)}


def fill_params(fab, angle=45.0, underlay=True, trim=False, small=False):
    """Tatami fill. Underlay rows run across the top rows so the fabric is tied down in both directions."""
    p = dict(fill_method="auto_fill", angle="%g" % (angle % 180), row_spacing_mm=fab["fill_row_spacing"],
             max_stitch_length_mm=fab["fill_stitch_len"] if not small else min(3.0, fab["fill_stitch_len"]),
             staggers=4, expand_mm=fab["fill_expand"], running_stitch_length_mm=2.0, underpath=True,
             fill_underlay=bool(underlay))
    if underlay:
        angles = ["%g" % ((angle + 90) % 180)]
        if fab["fill_underlay_angles"] > 1:
            angles.append("%g" % ((angle + 45) % 180))
        p.update(fill_underlay_angle=",".join(angles), fill_underlay_row_spacing_mm=fab["fill_underlay_spacing"],
                 fill_underlay_max_stitch_length_mm=fab["fill_underlay_len"], fill_underlay_inset_mm=fab["fill_underlay_inset"])
    if trim:
        p["trim_after"] = True
    return p


def run_params(fab, bean=0, trim=False, length=None):
    p = dict(stroke_method="running_stitch", running_stitch_length_mm=length or fab["run_len"])
    if bean:
        p["bean_stitch_repeats"] = int(bean)
    if trim:
        p["trim_after"] = True
    return p


def zigzag_params(fab, trim=False):
    """Simple satin along a stroke: the stroke width is the column width."""
    p = dict(stroke_method="zigzag_stitch", zigzag_spacing_mm=fab["satin_spacing"], stroke_pull_compensation_mm=fab["satin_pull"])
    if trim:
        p["trim_after"] = True
    return p


def add_path(parent, d, color, params, root, prefix="p", stroke=False, stroke_width=0.3, label=None):
    el = etree.SubElement(parent, q(SVG, "path"))
    el.set("id", uid(root, prefix))
    el.set("d", d)
    if stroke:
        el.set("style", "fill:none;stroke:%s;stroke-width:%g;stroke-linecap:round;stroke-linejoin:round" % (color, stroke_width))
    else:
        el.set("style", "fill:%s;fill-rule:evenodd;stroke:none" % color)
    if label:
        el.set(q(INKSCAPE, "label"), label)
    set_params(el, params)
    return el


def parse_at(at, m):
    if not at:
        return m["width"] / 2.0, m["height"] / 2.0
    x, y = [float(v) for v in str(at).split(",")]
    return x, y


_STYLE_RE = re.compile(r"\s*([^:;]+)\s*:\s*([^;]+)")


def style_of(el):
    st = dict(_STYLE_RE.findall(el.get("style", "")))
    for k in ("fill", "stroke", "stroke-width"):
        if el.get(k) and k not in st:
            st[k] = el.get(k)
    return st


def stitch_kind(el):
    p = get_params(el)
    st = style_of(el)
    if p.get("satin_column", "").lower() == "true":
        return "satin"
    has_fill = st.get("fill", "black") not in ("none", "")
    has_stroke = st.get("stroke", "none") not in ("none", "")
    if has_stroke and not has_fill:
        m = p.get("stroke_method", "running_stitch")
        if m == "zigzag_stitch":
            return "zigzag"
        return "bean" if p.get("bean_stitch_repeats", "0") not in ("0", "") else "run"
    return "fill"


def shapes(root):
    """Stitchable elements in sewing (document) order."""
    tags = {q(SVG, t) for t in ("path", "rect", "circle", "ellipse", "polygon", "polyline", "line")}
    out = []
    for el in root.iter():
        if el.tag in tags and not any(a.tag in (q(SVG, "defs"), q(SVG, "symbol"), q(SVG, "clipPath")) for a in el.iterancestors()):
            out.append(el)
    return out


def bboxes(path):
    """{id: (x0, y0, x1, y1)} in document mm, with every transform applied."""
    from svgelements import SVG as SE, Shape
    out = {}
    doc = SE.parse(str(path), ppi=25.4, reify=True)        # 25.4 px per inch = 1 unit per mm
    vb = doc.viewbox
    for e in doc.elements():
        if isinstance(e, Shape) and e.id:
            try:
                b = e.bbox()
            except Exception:  # noqa: BLE001
                b = None
            if b:
                out[e.id] = tuple(float(v) for v in b)
    return out


def info(path):
    tree, root = load(path)
    m = meta(root)
    bb = bboxes(path)
    rows = []
    for i, el in enumerate(shapes(root)):
        st = style_of(el)
        kind = stitch_kind(el)
        color = st.get("stroke") if kind in ("run", "bean", "zigzag") else st.get("fill", st.get("stroke"))
        p = get_params(el)
        b = bb.get(el.get("id"))
        par = el.getparent()
        rows.append(dict(order=i + 1, id=el.get("id"), group=par.get(q(INKSCAPE, "label")) if par is not None else None,
                         kind=kind, color=color,
                         bbox_mm=[round(v, 1) for v in b] if b else None,
                         size_mm=[round(b[2] - b[0], 1), round(b[3] - b[1], 1)] if b else None, params=p))
    return dict(file=str(path), hoop=m["hoop"], width_mm=m["width"], height_mm=m["height"], fabric=m["fabric"], objects=rows)


def main_new(a):
    p = new(a.svg, a.hoop, a.fabric, a.force)
    tree, root = load(p)
    m = meta(root)
    print("%s: empty design, %g x %g mm (%s), fabric %s" % (p, m["width"], m["height"], m["hoop"], m["fabric"]))
    return 0


def main_info(a):
    r = info(a.svg)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0
    print("%s  hoop %s (%g x %g mm)  fabric %s  %d object(s)" % (r["file"], r["hoop"], r["width_mm"], r["height_mm"], r["fabric"], len(r["objects"])))
    keys = ("angle", "row_spacing_mm", "zigzag_spacing_mm", "running_stitch_length_mm", "fill_underlay", "trim_after")
    for o in r["objects"]:
        ps = " ".join("%s=%s" % (k, o["params"][k]) for k in keys if k in o["params"])
        size = "%gx%g" % tuple(o["size_mm"]) if o["size_mm"] else "?"
        print("%3d %-14s %-6s %-8s %-11s %-22s %s" % (o["order"], o["id"], o["kind"], o["color"], size, (o["group"] or "")[:22], ps))
    return 0


def main_style(a):
    tree, root = load(a.svg)
    fab = fabrics.get(a.fabric or meta(root)["fabric"])[1]
    els = shapes(root)
    sel = a.ids.strip()
    if sel == "all":
        chosen = els
    elif sel.startswith("color:"):
        want = sel.split(":", 1)[1].lower()
        chosen = [e for e in els if want in (style_of(e).get("fill", "").lower(), style_of(e).get("stroke", "").lower())]
    elif sel.startswith("group:"):
        want = sel.split(":", 1)[1].lower()
        chosen = [e for e in els if any(want in (g.get(q(INKSCAPE, "label")) or "").lower() or want == (g.get("id") or "")
                                        for g in e.iterancestors())]
    else:
        ids = {s.strip() for s in sel.split(",")}
        chosen = [e for e in els if e.get("id") in ids]
        missing = ids - {e.get("id") for e in chosen}
        if missing:
            raise ValueError("no such object id(s): %s" % ", ".join(sorted(missing)))
    if not chosen:
        raise ValueError("nothing matched %r" % a.ids)
    extra = {}
    for kv in a.set:
        if "=" not in kv:
            raise ValueError("--set expects NAME=VALUE, got %r" % kv)
        k, v = kv.split("=", 1)
        extra[k.strip()] = None if v.strip().lower() in ("", "none", "unset") else v.strip()
    for el in chosen:
        if a.delete:
            el.getparent().remove(el)
            continue
        st = style_of(el)
        color = a.color or st.get("fill") if st.get("fill", "none") != "none" else a.color or st.get("stroke", "#000000")
        if a.type == "fill":
            for k in list(get_params(el)):
                set_params(el, {k: None})
            el.set("style", "fill:%s;fill-rule:evenodd;stroke:none" % color)
            set_params(el, fill_params(fab, float(extra.get("angle") or 45)))
        elif a.type in ("run", "bean", "zigzag"):
            for k in list(get_params(el)):
                set_params(el, {k: None})
            width = float(st.get("stroke-width", "0.3").replace("mm", "").replace("px", "") or 0.3)
            if a.type == "zigzag" and width < 1.0:
                width = 2.0
            el.set("style", "fill:none;stroke:%s;stroke-width:%g;stroke-linecap:round;stroke-linejoin:round" % (color, width))
            set_params(el, zigzag_params(fab) if a.type == "zigzag" else run_params(fab, bean=1 if a.type == "bean" else 0))
        elif a.type == "satin":
            raise ValueError("turn shapes into satin columns with: cli-anything-inkstitch tools shapes-to-satin (see SKILL.md)")
        elif a.color:
            s2 = dict(st)
            key = "stroke" if stitch_kind(el) in ("run", "bean", "zigzag") else "fill"
            s2[key] = a.color
            el.set("style", ";".join("%s:%s" % kv for kv in s2.items()))
        set_params(el, extra)
        if a.order != "keep":
            par = el.getparent()
            par.remove(el)
            if a.order == "first":
                par.insert(0, el)
            else:
                par.append(el)
    save(tree, a.svg)
    print("%d object(s) updated in %s" % (len(chosen), a.svg))
    return 0
