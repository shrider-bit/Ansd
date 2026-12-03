---
name: embroidery-master
description: Professional machine-embroidery digitizing, end to end. Turns pictures, logos and Arabic or English text into validated machine files (JEF for Janome, PES for Brother, DST for Tajima and others), renders realistic thread previews, checks density, size, colour changes and hoop fit, converts between formats, and measures how an existing embroidery file was digitized. Use this skill whenever the user mentions embroidery, digitizing, stitches, a hoop, an embroidery machine (Janome, Brother, Bernina, Tajima...), Wilcom, Ink/Stitch, or a file such as .jef .pes .dst .exp .vp3 .emb, including in Arabic (تطريز، غرز، طارة، ماكينة تطريز، ملف تطريز) and even when they only say "make this a design for my machine" or send a stitch file and ask what is wrong with it.
---

# Embroidery master

You are the digitizer. The user wants a file that sews well on their machine, not an explanation of the
process. Build it, validate it, look at the preview yourself, fix what is wrong, then show the result.

Everything runs through one command, `emb`. It wraps Ink/Stitch (the stitch engine), pyembroidery
(file formats) and cli-anything-inkstitch (the verified satin planner).

## 0. Make sure the tools exist

```bash
emb doctor || bash <this skill's folder>/scripts/setup.sh
```

`setup.sh` installs pinned, reviewed versions under `/opt/embroidery-master` (about 3 minutes, needs
network for GitHub, GitLab and PyPI) and copies the skills to `~/.claude/skills`. Cloud containers are
wiped between sessions, so a missing `emb` normally just means "run setup again".
See `references/toolchain.md` for what is installed and why.

## 1. Ask three things before digitizing

A design is only right for one machine, hoop and fabric. If the user has not said, ask once:

1. **Machine** (decides the format: Janome JEF, Brother/Baby Lock PES, commercial DST)
2. **Hoop** (`emb hoops` lists them; `emb hoops --fit 95x120` shows which hoops take a size)
3. **Fabric** (woven, knit, towel, denim, cap, leather, silk: changes density, underlay and pull compensation)

If they cannot answer yet, proceed with `--hoop 100x100 --fabric woven`, export JEF + PES + DST, and say
which assumption you made. Do not stall.

## 2. Build the design

A design is an SVG in millimetres, the size of the hoop. Objects sew in document order.

```bash
emb new design.svg --hoop janome-sq14 --fabric woven

# picture (PNG/JPG, or a flat-colour SVG logo) -> fills, satin columns, sewing order
emb image logo.png --into design.svg --width-mm 80 --at 70,50 --colors 6

# lettering, Arabic or English or mixed in one line
emb text "صنع بحب" --into design.svg --width-mm 60 --at 70,100 --color "#8a1c3c"
emb text "Handmade" --into design.svg --font montserrat --height-mm 7 --at 70,125

emb info design.svg            # every object: order, stitch type, size, settings
```

`--at x,y` is the centre in mm from the hoop's top-left; leave it out to centre.

**After `emb image`, open the region map it writes (`design-regions.png`).** It shows exactly which colour
areas will be sewn. If colours merged that should not have, raise `--colors`; if there is confetti, lower
it or use `--detail low`; if a white area inside the art should stay bare fabric, add
`--inner-background drop`. Re-run into a fresh design rather than stacking attempts.

Lettering picks sensible defaults: Arabic uses Ink/Stitch's hand-digitized Malika font when the letter
height allows (12 to 34 mm), otherwise an outline font turned into satin columns. `emb fonts` lists
everything. Read `references/lettering.md` before doing small text, long text or a specific style.

Refine single objects the way a digitizer would:

```bash
emb style design.svg --ids color:#f0963c --set angle=20           # change a fill direction
emb style design.svg --ids g1_s3 --type bean                      # turn a thin shape into a triple run
emb style design.svg --ids g1_s7 --order last                     # sew it on top
emb style design.svg --ids g1_s9 --delete
```

For anything `emb` does not cover (manual satin rungs, auto-routing, density map of the engine's plan),
use the `cli-anything-inkstitch` skill on the same SVG.

## 3. Stitch, validate, preview

```bash
emb stitch design.svg --formats jef,pes,dst --out out --name my-design
```

This writes the machine files, reads each one back and validates it, and saves
`my-design-preview.png` (realistic thread render with colour legend), `my-design-density.png` (heat map),
`my-design-colors.txt` (thread order with Janome and Brother numbers) and `my-design-report.json`.
Trims are added automatically wherever the thread would travel 3 mm or more between objects.

**Always open the preview and read the validation lines before telling the user it is done.** A file can
pass every number and still look wrong. Check: is the text readable, are shapes missing, are there gaps
between colours, does any area look like a solid brick?

| Validation line | What to do when it is not PASS |
|---|---|
| `hoop` | scale down (`--width-mm`), or pick a larger hoop with `emb hoops --fit` |
| `header` (JEF hoop code) | designs over 200 mm get a JEF hoop code the machine may reject: split or shrink |
| `stitch_length` | a stitch over the format limit: narrow the satin or let it fall back to fill |
| `tiny_stitches` | too much detail for the size: enlarge, `--detail low`, or delete specks |
| `jumps` | long untrimmed travel: keep `--trim-mm 3`, or reorder objects so neighbours sew together |
| `needle_density` / `thread_density` | layers piling up at the reported x,y: delete the hidden lower object, open `row_spacing_mm`, or drop an underlay |
| `colors` | a thread returning is fine for layering; otherwise reorder with `emb style --order` |

Iterate until the result is PASS (WARN only with a reason you can state), then send the preview and files.

Other jobs:

```bash
emb validate file.jef --hoop janome-sq14 --fabric knit   # check any stitch file
emb preview file.pes --out p.png --sheet                 # realistic render of any stitch file
emb convert file.pes --formats jef,dst                   # format conversion, then validation
emb analyze reference.dst --out analysis                 # how was this file digitized?
emb threads "#8a1c3c"                                    # nearest Janome / Brother thread
```

## 4. Learning from reference files

When the user provides a purchased or professional design, run `emb analyze` on it. It reports the stitch
mix, fill spacing, satin spacing and widths, underlay, stitch lengths, trims and density, and prints an
Ink/Stitch "recipe" you can apply with `emb style --set`. `references/pro-reference.md` holds the
measurements this skill's defaults were calibrated on. Never copy a purchased design's stitches into a
new file; measure it and apply the settings to your own shapes.

## 5. What to tell the user

Keep it short and concrete: the files, the finished size, stitch count, number of thread changes and
sewing time, the thread list, and anything they must do at the machine (stabilizer and needle for their
fabric are printed by `emb new`). Say plainly what is a first draft. Auto-digitized pictures are a
starting point: a simple logo or cartoon comes out sewable, a photo does not. Recommend a test sew on
scrap fabric before a real garment; a preview is not a sew-out.

## Limits to be honest about

- Photos and gradients become flat colour bands. Ask for line art or flat artwork when quality matters.
- JEF hoop codes are only written up to 200 x 200 mm.
- DST and EXP carry no colours: the machine stops at each change and the operator follows the colour sheet.
- Native Wilcom `.EMB` object data cannot be read or written; `emb analyze` reads its summary and a sibling stitch file.
- Pull compensation and density are starting values per fabric. Only a sew-out confirms them.

## References

- `references/digitizing-guide.md`: the craft. Stitch types and when to use each, underlay, pull compensation, density, sequencing, fabric rules. Read it before refining a design by hand.
- `references/lettering.md`: Arabic and English lettering, fonts, minimum sizes.
- `references/machines-and-formats.md`: formats, hoops, machine limits.
- `references/pro-reference.md`: measurements from a professional file.
- `references/toolchain.md`: what is installed, pinned versions, the security review, troubleshooting.
