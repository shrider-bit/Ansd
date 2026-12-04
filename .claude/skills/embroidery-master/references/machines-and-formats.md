# Machines, hoops and formats

`emb hoops` lists every hoop the tools know; `emb hoops --fit 95x120 --brand janome` finds the smallest
ones a design fits. A hoop can also be given as a size: `--hoop 130x180`, `--hoop 5x7in`.

| Format | Machines | Colours in file | Notes |
|---|---|---|---|
| JEF | Janome, Elna, Kenmore | Janome thread numbers | hoop code in the header; written up to 200 x 200 mm |
| PES | Brother, Baby Lock, Bernina (some) | Brother palette | most widely accepted home format |
| DST | Tajima and nearly every commercial machine | none | max 12.1 mm per move; trims are encoded as jumps |
| EXP | Melco, Bernina | none | |
| VP3 | Husqvarna Viking, Pfaff | yes | |
| XXX | Singer | yes | |
| EMB | Wilcom native | n/a | cannot be written; `emb analyze` reads its summary only |

Common Janome hoops: A/F 126 x 110, B/RE20 140 x 200, SQ14 140 x 140, SQ20 200 x 200, SQ23 230 x 230,
RE28 200 x 280, RE36 200 x 360. Brother: 4x4 100 x 100, 5x7 130 x 180, 6x10 160 x 260, 8x12 200 x 300.

Rules of thumb:
- Keep the design at least 5 mm inside the hoop field on every side; `emb validate` reports the margin.
- Stitch count: home machines are comfortable to about 50,000 per design. Sewing time is roughly
  stitches / 600 per minute plus 1-2 minutes per thread change.
- DST and EXP need the colour sheet (`<name>-colors.txt`) at the machine.
- JEF maps every colour to the nearest of 78 Janome threads, so a preview read back from a JEF can show
  slightly different shades than the design. The machine operator chooses the real thread anyway.
- Home machines trim only at explicit trims or (some models) at jumps over a set length. Export keeps a
  trim on every travel of 3 mm or more.
