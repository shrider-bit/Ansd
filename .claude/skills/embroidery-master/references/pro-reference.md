# Measurements from a professional reference file

Source: a purchased wreath-and-teddy design, 182 × 199 mm, made in Wilcom EmbroideryStudio e4.2
(native object file, scaled up from a 4 in master). The design files themselves are not stored
in this repository. Everything below was measured from the decoded stitches (DST/PES), except the
totals, which come from the design information inside the EMB file.

Use these as starting values when digitizing for this project. They describe one digitizer's
style on one design; pull compensation could not be measured from stitches alone.

## Totals

| | |
|---|---|
| Stitches | 32,997 |
| Objects | 236 |
| Thread colors / color stops | 6 / 9 |
| Trims | 33 (about one per 7 objects; the rest is joined by travel runs hidden under later stitching) |
| Longest stitch | 7.0 mm |

## Fills (tatami): bear, muzzle, banner

| Setting | Measured | Ink/Stitch parameter |
|---|---|---|
| Thread-line spacing | one line every 0.22 mm (4.5 lines/mm) | `row_spacing_mm` 0.22 |
| Same spacing, Wilcom-style (between forward rows) | 0.43–0.44 mm | n/a |
| Stitch length | 4.0 mm nominal, varied 3.0–5.0 mm so needle points never line up | `max_stitch_length_mm` 4.0 |
| Underlay | open rows at 90° to the top rows, one line every 1.5 mm, 2.0–2.5 mm stitches | `fill_underlay` true, `fill_underlay_angle` = top + 90, `fill_underlay_row_spacing_mm` 1.5 |
| Angles | bear body near-horizontal (175°), muzzle and banner diagonal (135°) | `angle`; neighbours get different angles |

## Satin: leaves, stems, petals, berries, borders

| Setting | Measured | Ink/Stitch parameter |
|---|---|---|
| Spacing (peak to peak) | 0.43 mm at every width from 1.5 to 7 mm (no change with width) | `zigzag_spacing_mm` 0.43 |
| Typical widths | stems and borders 2.3–2.6 mm; petals and berries 4.5–5 mm | |
| Maximum stitch | 7.0 mm; wider columns are split with a needle point in the middle | `max_stitch_length_mm` 7 |
| Leaves | two satin halves, each slanted toward the centre vein | |
| Underlay, narrow columns (about 2.3 mm) | one centre run, 2.2 mm stitches | `center_walk_underlay` true |
| Underlay, small dots (flower centres, about 4 mm) | none: tie-in, then satin | |

## Runs, ties, order

- Travel and underlay runs: 2.2 mm stitches (most fall between 1.1 and 4.0 mm).
- Tie-in: 4 stitches of 0.5–1.0 mm at the start of each stretch of stitching. Tie-off: 2 stitches of 0.5 mm.
- Order: wreath and banner fill, then the banner's satin border; ear insides; bear body; bear arms
  over the banner; face details; white flowers; blue berries and bow; yellow centres last.
- Borders are stitched after the fill they surround. Small details go on top, last.
