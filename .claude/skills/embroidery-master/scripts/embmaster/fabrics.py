"""Starting settings per fabric. Values are Ink/Stitch parameters in mm.

The woven numbers come from measuring a commercially digitized file (references/pro-reference.md):
one thread line every 0.22 mm in fills, satin zigzags 0.43 mm peak to peak, underlay rows 1.5 mm apart.
Other fabrics move away from that for the usual reasons: stretch needs more underlay and pull
compensation, pile needs more cover, and anything that perforates (leather, vinyl) needs fewer holes.

Density limits use the two numbers `emb validate` measures, both averaged over a 2 mm window:
  needle_*  needle penetrations per mm2   (the reference file peaks at 10.5)
  thread_*  mm of thread laid per mm2     (one full-cover fill layer is about 4.5; the reference peaks at 22)
"""

FABRICS = {
    "woven": dict(
        label="Stable woven: cotton, poplin, twill, canvas, linen, felt",
        fill_row_spacing=0.22, fill_stitch_len=4.0, fill_expand=0.15,
        fill_underlay_spacing=1.5, fill_underlay_len=2.5, fill_underlay_inset=0.35, fill_underlay_angles=1,
        satin_spacing=0.42, satin_pull=0.2, run_len=2.2,
        needle_warn=12, needle_fail=18, thread_warn=25, thread_fail=32,
        stabilizer="medium tear-away (or cut-away for dense designs)", needle="75/11 sharp", topping=False),
    "knit": dict(
        label="Stretch: T-shirt jersey, polo pique, sweatshirt, lycra",
        fill_row_spacing=0.26, fill_stitch_len=4.0, fill_expand=0.3,
        fill_underlay_spacing=1.8, fill_underlay_len=2.5, fill_underlay_inset=0.4, fill_underlay_angles=2,
        satin_spacing=0.42, satin_pull=0.35, run_len=2.5,
        needle_warn=10, needle_fail=15, thread_warn=22, thread_fail=28,
        stabilizer="cut-away (no-show mesh for light shirts); do not stretch in the hoop", needle="75/11 ballpoint", topping=False),
    "towel": dict(
        label="Pile: terry towel, fleece, velvet, minky, faux fur",
        fill_row_spacing=0.22, fill_stitch_len=3.5, fill_expand=0.3,
        fill_underlay_spacing=1.2, fill_underlay_len=2.2, fill_underlay_inset=0.3, fill_underlay_angles=2,
        satin_spacing=0.36, satin_pull=0.4, run_len=2.5,
        needle_warn=13, needle_fail=20, thread_warn=27, thread_fail=34,
        stabilizer="tear-away below plus water-soluble topping above", needle="80/12 or 90/14", topping=True),
    "denim": dict(
        label="Heavy woven: denim, duck canvas, workwear, bags",
        fill_row_spacing=0.24, fill_stitch_len=4.0, fill_expand=0.1,
        fill_underlay_spacing=1.8, fill_underlay_len=2.5, fill_underlay_inset=0.35, fill_underlay_angles=1,
        satin_spacing=0.42, satin_pull=0.15, run_len=2.5,
        needle_warn=12, needle_fail=18, thread_warn=25, thread_fail=32,
        stabilizer="tear-away", needle="90/14 sharp", topping=False),
    "cap": dict(
        label="Structured cap front",
        fill_row_spacing=0.24, fill_stitch_len=4.0, fill_expand=0.25,
        fill_underlay_spacing=1.5, fill_underlay_len=2.5, fill_underlay_inset=0.35, fill_underlay_angles=1,
        satin_spacing=0.40, satin_pull=0.3, run_len=2.5,
        needle_warn=11, needle_fail=16, thread_warn=24, thread_fail=30,
        stabilizer="cap tear-away; sew bottom-up and centre-out; keep designs under 60 mm tall", needle="80/12 sharp", topping=False),
    "leather": dict(
        label="Perforating: leather, vinyl, faux leather, cork",
        fill_row_spacing=0.34, fill_stitch_len=4.5, fill_expand=0.05,
        fill_underlay_spacing=2.5, fill_underlay_len=3.0, fill_underlay_inset=0.4, fill_underlay_angles=1,
        satin_spacing=0.55, satin_pull=0.1, run_len=3.0,
        needle_warn=6, needle_fail=9, thread_warn=16, thread_fail=21,
        stabilizer="cut-away, floated rather than hooped", needle="80/12 leather point", topping=False),
    "silk": dict(
        label="Delicate: silk, satin, organza, chiffon, fine lawn",
        fill_row_spacing=0.28, fill_stitch_len=4.0, fill_expand=0.2,
        fill_underlay_spacing=2.0, fill_underlay_len=2.5, fill_underlay_inset=0.4, fill_underlay_angles=1,
        satin_spacing=0.45, satin_pull=0.25, run_len=2.2,
        needle_warn=9, needle_fail=13, thread_warn=20, thread_fail=26,
        stabilizer="soft cut-away or wash-away; 60 wt thread helps", needle="65/9 or 70/10 sharp", topping=False),
}
ALIASES = {"cotton": "woven", "twill": "woven", "canvas": "woven", "linen": "woven", "felt": "woven", "standard": "woven",
           "tshirt": "knit", "t-shirt": "knit", "jersey": "knit", "polo": "knit", "pique": "knit", "stretch": "knit",
           "terry": "towel", "fleece": "towel", "velvet": "towel", "pile": "towel", "minky": "towel",
           "jeans": "denim", "heavy": "denim", "hat": "cap", "vinyl": "leather", "satin": "silk", "delicate": "silk"}

THREAD_WIDTH_MM = 0.4   # 40 wt polyester/rayon lays down about this wide


def get(name):
    key = (name or "woven").strip().lower()
    key = ALIASES.get(key, key)
    if key not in FABRICS:
        raise ValueError("unknown fabric %r (known: %s)" % (name, ", ".join(FABRICS)))
    return key, FABRICS[key]
