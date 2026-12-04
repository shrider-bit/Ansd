# Lettering

`emb text "..." --into design.svg` shapes the text (HarfBuzz, with right-to-left and mixed-direction
handling), then sews it one of two ways. `emb fonts --script arabic` lists what is available.

## Stitched fonts (hand-digitized, best quality)

Ink/Stitch ships fonts that were digitized letter by letter. They have a fixed size range.

| Font | Script | Letter height |
|---|---|---|
| Malika | Arabic | 12-34 mm (the default for Arabic) |
| حاسوب | Arabic | 12-34 mm |
| حاسوب Small | Arabic | 5-7 mm |
| about 100 Latin fonts | Latin | see `emb fonts --kind stitched` |

Ask for a size outside the range and the text is clamped to the nearest allowed size; the result says so.

## Outline fonts (any size, any TTF)

Bundled, all open-licensed (OFL): Amiri, Almarai, Aref Ruqaa, Cairo, El Messiri, Lalezar, Reem Kufi,
Tajawal (Arabic + Latin); Montserrat, Arvo, Pacifico, Dancing Script (Latin). Pass a path to use any
other `.ttf`/`.otf`: `--font /path/font.ttf`.

Each letter outline goes through the verified satin planner. A piece the planner cannot verify stays a
fill and the result reports how many. Joined words (Arabic, script fonts) are planned as one shape, and
letter by letter when that fails.

## Sizes that sew

- Strokes must end up 1 to 7 mm wide. `emb text` prints the stroke width; under 0.9 mm it warns.
- Latin capitals: 6 mm minimum in satin, 8 mm on knit or towel. Under that use a "Small" stitched font.
- Arabic: 8 mm alef height minimum with a bold outline font; 12 mm or more for Malika. Dots and hamza
  are the first thing to disappear, so judge the preview by them.
- Naskh fonts with thin strokes (Amiri Regular) need 14 mm or more. Prefer Tajawal, Cairo, Almarai or
  Lalezar for small text.
- Variable fonts default to weight 700; `--weight 500` thins them when letters close up.

## Options

`--height-mm` letter height (alef or capital), or `--width-mm` to fit a width. `--at x,y` centre.
`--align`, `--spacing` (percent), `--color`, `--style auto|satin|fill`, `--trim none|word|glyph|line`.
`\n` in the text makes a new line.

Tashkeel (harakat) is shaped correctly but is tiny: at under 20 mm letter height leave it out.
Mixed lines such as "أهلاً Ansd 2026" keep numbers and Latin words left-to-right inside the Arabic line.
