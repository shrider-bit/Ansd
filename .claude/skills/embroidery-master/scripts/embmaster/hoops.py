"""Machine hoops (sewing fields, mm) and what each file format can hold.

Sizes are the embroiderable field, not the outer frame. Brands rename hoops between models, so
match on the field size when the user's manual and this table disagree.
"""

# name: (width_mm, height_mm, brand, note)
HOOPS = {
    # Janome / Elna (JEF)
    "janome-a":     (126, 110, "janome", "Hoop A, standard on MC300E/350E/9500/9700/10000/11000"),
    "janome-b":     (140, 200, "janome", "Hoop B, MC350E/9700/10001/11000"),
    "janome-c":     (50, 50, "janome", "Hoop C, free-arm"),
    "janome-f":     (126, 110, "janome", "Hoop F, free-arm"),
    "janome-sq14":  (140, 140, "janome", "SQ14/SQ14b, MC400E/500E/550E/12000/14000/15000, Skyline S9"),
    "janome-re20":  (140, 200, "janome", "RE20/RE20b, MC500E/550E, Skyline S9"),
    "janome-sq20":  (200, 200, "janome", "SQ20/SQ20b, MC400E/500E/550E/12000/14000/15000"),
    "janome-sq23":  (230, 230, "janome", "SQ23, MC12000/14000/15000"),
    "janome-re28":  (200, 280, "janome", "RE28b, MC500E/550E"),
    "janome-ge":    (230, 300, "janome", "GR/GE, MC12000/14000/15000"),
    "janome-re36":  (200, 360, "janome", "RE36b, MC550E"),
    "janome-m1":    (240, 200, "janome", "MB-4/MB-7 M1"),
    # Brother / Baby Lock (PES)
    "brother-4x4":   (100, 100, "brother", "PE535/PE550D/SE600/SE630/SE700, Innov-is M370"),
    "brother-5x7":   (130, 180, "brother", "PE800/PE900/SE1900/SE2000, NS1750D, F540E"),
    "brother-6x10":  (160, 260, "brother", "NQ1600E/NQ1700E, F580, NV880E"),
    "brother-8x8":   (200, 200, "brother", "PR series, VE2300"),
    "brother-8x12":  (200, 300, "brother", "PR670E/PR680W, Innov-is V series"),
    "brother-9.5x14": (240, 360, "brother", "Luminaire/Stellaire (XP/XJ), PRS100 with wide frame"),
    "brother-10x16": (272, 408, "brother", "Luminaire XP1/XP2/XP3, Aveneer"),
    "brother-pr-14x8": (360, 200, "brother", "PR1050X/PR1055X"),
    # Bernina (EXP/ART; reads PES and DST)
    "bernina-small":  (72, 50, "bernina", "Small oval"),
    "bernina-medium": (100, 130, "bernina", "Medium oval"),
    "bernina-large":  (145, 255, "bernina", "Large oval"),
    "bernina-midi":   (265, 165, "bernina", "Midi"),
    "bernina-maxi":   (210, 400, "bernina", "Maxi"),
    "bernina-jumbo":  (260, 400, "bernina", "Jumbo"),
    # Husqvarna Viking / Pfaff (VP3)
    "viking-100":  (100, 100, "viking", "Standard 100x100"),
    "viking-120":  (120, 120, "viking", "creative 120 square"),
    "viking-170x100": (170, 100, "viking", "Midsize"),
    "viking-200":  (200, 200, "viking", "Quilters / creative 200 square"),
    "viking-240x150": (240, 150, "viking", "Large / creative master"),
    "viking-260x200": (260, 200, "viking", "Crown / creative elite"),
    "viking-360x200": (360, 200, "viking", "Royal / creative deluxe"),
    "viking-360x350": (360, 350, "viking", "Majestic / creative grand dream"),
    # Singer / generic single-needle
    "generic-4x4":  (100, 100, "generic", "4x4 in"),
    "generic-5x7":  (130, 180, "generic", "5x7 in"),
    "generic-6x10": (160, 260, "generic", "6x10 in"),
    "generic-8x8":  (200, 200, "generic", "8x8 in"),
    "generic-8x12": (200, 300, "generic", "8x12 in"),
    # Commercial multi-needle tubular frames (DST): round frames are listed by diameter
    "tajima-9cm":   (90, 90, "commercial", "9 cm round (usable about 70 mm)"),
    "tajima-12cm":  (120, 120, "commercial", "12 cm round (usable about 100 mm)"),
    "tajima-15cm":  (150, 150, "commercial", "15 cm round (usable about 130 mm)"),
    "tajima-18cm":  (180, 180, "commercial", "18 cm round (usable about 160 mm)"),
    "tajima-21cm":  (210, 210, "commercial", "21 cm round (usable about 190 mm)"),
    "tajima-24x24": (240, 240, "commercial", "24x24 cm square"),
    "tajima-30x30": (300, 300, "commercial", "30x30 cm square"),
    "tajima-36x30": (360, 300, "commercial", "Jacket back frame"),
    "cap-front":    (130, 60, "commercial", "Cap front on a cap driver (height limit near 60 mm)"),
}
ROUND = {"tajima-9cm", "tajima-12cm", "tajima-15cm", "tajima-18cm", "tajima-21cm"}

# JEF files carry a hoop code. pyembroidery picks the smallest of these that holds the design.
JEF_HOOP_CODES = {0: ("A 110x110 (126x110 field)", 126, 110), 1: ("C 50x50", 50, 50),
                  2: ("B 140x200", 140, 200), 3: ("F 126x110", 126, 110), 4: ("D/SQ 200x200", 200, 200)}

FORMATS = {
    "jef": dict(brand="janome", colors="Janome thread chart (78 colours); other colours snap to the nearest",
                max_stitch_mm=12.7, note="Carries a hoop code; machines refuse a file whose code is bigger than the attached hoop."),
    "pes": dict(brand="brother", colors="Brother chart (64 colours) in the PEC block; exact RGB also stored",
                max_stitch_mm=12.7, note="PES v1 is the most widely readable version."),
    "dst": dict(brand="commercial", colors="none stored: the machine stops at each colour change and the operator follows a colour sheet",
                max_stitch_mm=12.1, note="Longer moves are split into jumps by the writer. Needs a thread list alongside."),
    "exp": dict(brand="bernina", colors="none stored", max_stitch_mm=12.7, note="Melco/Bernina expanded."),
    "vp3": dict(brand="viking", colors="RGB stored", max_stitch_mm=12.7, note="Husqvarna Viking / Pfaff."),
    "xxx": dict(brand="singer", colors="RGB stored", max_stitch_mm=12.7, note="Singer."),
    "pec": dict(brand="brother", colors="Brother chart", max_stitch_mm=12.7, note=""),
    "hus": dict(brand="viking", colors="palette", max_stitch_mm=12.7, note="Older Husqvarna."),
}

FORMAT_FOR_BRAND = {"janome": "jef", "brother": "pes", "bernina": "exp", "viking": "vp3",
                    "commercial": "dst", "generic": "dst"}


def parse_hoop(spec):
    """'janome-sq14', '100x100', '130x180mm' or '5x7in' -> (name, width_mm, height_mm)."""
    if spec is None:
        return None
    s = str(spec).strip().lower().replace(" ", "")
    if s in HOOPS:
        w, h = HOOPS[s][:2]
        return s, float(w), float(h)
    unit = 1.0
    t = s
    if t.endswith("in"):
        unit, t = 25.4, t[:-2]
    elif t.endswith("mm"):
        t = t[:-2]
    elif t.endswith("cm"):
        unit, t = 10.0, t[:-2]
    for sep in ("x", "×", "*"):
        if sep in t:
            a, b = t.split(sep, 1)
            try:
                return "%gx%g mm" % (float(a) * unit, float(b) * unit), float(a) * unit, float(b) * unit
            except ValueError:
                break
    matches = [k for k in HOOPS if s in k]
    if len(matches) == 1:
        w, h = HOOPS[matches[0]][:2]
        return matches[0], float(w), float(h)
    raise ValueError("unknown hoop %r. Give a name from `emb hoops` or a size like 130x180" % spec)


def fits(width_mm, height_mm, hoop, margin_mm=0.0, allow_rotate=True):
    """Does a design of this size fit the hoop field? Returns (fits, rotated)."""
    _, hw, hh = hoop
    hw -= 2 * margin_mm
    hh -= 2 * margin_mm
    if width_mm <= hw + 1e-6 and height_mm <= hh + 1e-6:
        return True, False
    if allow_rotate and width_mm <= hh + 1e-6 and height_mm <= hw + 1e-6:
        return True, True
    return False, False


def smallest_hoops(width_mm, height_mm, brand=None, margin_mm=0.0, limit=3):
    out = []
    for name, (w, h, b, note) in HOOPS.items():
        if brand and b != brand:
            continue
        ok, rot = fits(width_mm, height_mm, (name, w, h), margin_mm)
        if ok:
            out.append((w * h, name, w, h, rot, note))
    out.sort()
    return [dict(name=n, width_mm=w, height_mm=h, rotate_design=r, note=note) for _, n, w, h, r, note in out[:limit]]
