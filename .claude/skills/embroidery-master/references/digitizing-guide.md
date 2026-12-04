# Digitizing guide

How a professional decides what each shape becomes. Numbers are the woven-fabric defaults this skill
uses (measured from a commercial design, see `pro-reference.md`); `emb new --fabric` shifts them.

## Contents
1. Stitch types and when to use each
2. Underlay
3. Pull and push compensation
4. Density
5. Sequencing, travel and trims
6. Fabric rules
7. Fixing what the preview shows

## 1. Stitch types

| Shape | Stitch | Settings |
|---|---|---|
| Line under 1 mm (whisker, stem, detail) | running stitch, or bean (triple) for a bolder line | stitch 2.0-2.5 mm; shorten to 1.5 on tight curves |
| Column 1 to 7 mm (letters, borders, leaves, small dots) | satin | `zigzag_spacing_mm` 0.42; never wider than 7 mm |
| Column 7 to 12 mm | split satin, or fill | `max_stitch_length_mm` 7 with split |
| Area wider than that | tatami fill | `row_spacing_mm` 0.22, `max_stitch_length_mm` 4.0, `staggers` 4 |
| Very large background | open fill or leave the fabric | `row_spacing_mm` 0.35-0.6 |

Satin reflects light and reads as "raised"; fills are flat and stable. A design made only of fills looks
cheap; one made only of satin snags. The reference file is 47 % satin, 34 % fill, 14 % run, 5 % underlay.

Change the fill angle between neighbouring areas (`emb style --set angle=`). Same colour at two angles
reads as two surfaces, and opposing angles balance the pull on the fabric.

## 2. Underlay

Underlay ties fabric to stabilizer and lifts the top stitching. It is not optional on anything bigger
than a dot.

- Fill: one open layer across the top rows (top angle + 90), rows 1.5 mm apart, inset 0.35 mm. Stretch
  fabrics take a second layer at +45.
- Satin under 2 mm: centre run only. 2 to 4 mm: contour (edge) run. Over 4 mm: contour plus zigzag.
- Small dots and letters under 5 mm tall: no underlay, it only adds bulk.

## 3. Pull and push compensation

Stitches pull the fabric in along their length and push it out at their ends. A drawn circle sews as an
oval unless you compensate.

- Satin: widen columns 0.2 mm (woven) to 0.35 mm (knit) with `pull_compensation_mm`.
- Fill: `expand_mm` 0.15 (woven) to 0.3 (knit, towel).
- Where two colours meet, the first one sewn reaches 0.35 mm under the second. `emb image` does this.
- Outlines sewn last hide the remaining gap. Without an outline, raise the underlap, not the density.

## 4. Density

More thread is not better. Past full cover the fabric stiffens, puckers and breaks needles.

`emb validate` measures two things over a 2 mm window:
- needle penetrations per mm2: the reference peaks at 10.5; warn at 12, fail at 18 on woven
- thread laid, mm per mm2: one fill layer is about 4.5, the reference peaks at 22; warn 25, fail 32

Fixes, in order: remove the hidden part of the lower object, drop an underlay layer, open
`row_spacing_mm` by 0.03-0.05, shorten nothing (shorter stitches raise needle density).
Small lettering and small satin take lighter spacing (0.45-0.5), not heavier.

## 5. Sequencing, travel and trims

- Background and large fills first, details on top, outlines and lettering last.
- Sew from the centre outwards on stretch fabric so the fabric is pushed away evenly.
- One thread colour should appear once unless layering needs it to come back.
- Within a colour, order neighbours together. Travel under 3 mm stays as a connecting stitch; longer
  travel gets a trim (`emb stitch --trim-mm 3`). The reference design has one trim per seven objects
  because its travel runs are hidden under later stitching.
- Every object starts with a tie-in and ends with a tie-off so trims do not unravel.

## 6. Fabric rules

| Fabric | Change |
|---|---|
| Knit, jersey, pique | cut-away stabilizer, ballpoint needle, more underlay, more pull compensation, lighter density |
| Towel, fleece, velvet | water-soluble topping, heavier underlay, avoid thin lines and small text |
| Denim, canvas | standard settings, sharp 90/14 needle |
| Cap | sew centre-out and bottom-up, max about 55 mm tall, short stitches |
| Leather, vinyl | few holes: open density, no dense underlay, longer stitches |
| Silk, satin fabric | lighter density, fine 65/9 needle, tear-away plus spray |

`emb new` prints the stabilizer and needle for the fabric chosen.

## 7. Reading the preview

| You see | Cause | Fix |
|---|---|---|
| Fabric showing between two colours | no underlap, or pull | raise `expand_mm` on the lower shape |
| Letters closed up | too small or too bold for the height | bigger letters, lighter font, `emb text --spacing 5` |
| Ragged satin edges | column too narrow or outline too noisy | `--detail low`, or convert to bean stitch |
| Long loose stitches | satin over 7 mm | fill, or split satin |
| A hard dark patch on the density map | stacked layers | delete or cut away the lower object |
| Stripes of confetti | too many colours from a photo | fewer `--colors`, bigger `--min-area-mm2` |
