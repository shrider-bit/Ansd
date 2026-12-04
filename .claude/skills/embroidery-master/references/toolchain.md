# Toolchain, pins and security review

`scripts/setup.sh` installs everything under `/opt/embroidery-master` (override with `EMB_PREFIX`) from
exact commits that were read before first use. Re-running is safe; `--no-skills` skips copying skills to
`~/.claude/skills`; `--force` reinstalls.

| Component | Source | Pin | Role |
|---|---|---|---|
| Ink/Stitch 3.2.2 | github.com/inkstitch/inkstitch | `c49776a6fa63453942bbb6ca67c1d2aba8ef5a64` | stitch engine, stitched fonts |
| pyembroidery (Ink/Stitch fork) | github.com/inkstitch/pyembroidery | `13e94dbfc4a3b7de93ce2e771bf8ccf22e3551cb` | file writing inside the engine |
| inkex | gitlab.com/inkscape/extensions | `1792934a09046fdef8aab20d05aad9c47f825bf5` | SVG library the engine needs |
| cli-anything-inkstitch 0.1.3 | github.com/bobbymarko/cli-anything-inkstitch | `ef4656510da762a52497e3c267088c7d00296b47` | verified satin planner, engine CLI |
| pyembroidery 1.5.1 | PyPI (EmbroidePy/pyembroidery) | version pin | reading and writing stitch files in the tools |

Ink/Stitch runs headless from source with a small stand-in for wxPython (`scripts/wx_stub`), because the
GUI toolkit is not needed to compute stitches and does not install cleanly on servers. Inkscape is not
required.

## Review record (December 2026)

- **cli-anything-inkstitch**: read in full. No network calls in normal use, no credential access, no
  install hooks. An optional remote "warm engine" exists and is left off. Installed from the reviewed
  git commit, not from the older PyPI wheel.
- **inkstitch**: official project, tagged release source. Its optional update check and print server are
  never started by the extensions used here (`output`, `zip`, `batch_lettering`, `jump_to_trim`).
- **inkex**: official Inkscape extensions library.
- **pyembroidery**: pure Python, file parsing only.
- **CripWal/InkStitchMCP**: reviewed, safe, **not installed**. It only finds Inkscape and Ink/Stitch in
  macOS application paths, requires Inkscape, its "vectorization" is merged pixel rectangles from an
  image of at most 160 px, its installer registers with Codex only, and it contains no skills. `emb image`
  and `emb stitch` cover its purpose.

Bundled fonts are under the SIL Open Font License; each folder in `assets/fonts` has its `OFL.txt`.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `emb: command not found` | run `scripts/setup.sh` (cloud containers start empty) |
| `emb doctor` says NOT ready | read the failing row; usually a blocked host. Needs github.com, gitlab.com, pypi.org, files.pythonhosted.org |
| GitHub tarball downloads return 403 | expected behind some proxies; setup uses `git fetch` by commit instead |
| "Ink/Stitch wrote no files" | an object has no area or is outside the page: `emb info`, then delete it |
| Export is slow | large fills at 0.22 mm spacing; nothing is wrong. A 200 mm design can take a minute |
| Satin planner left fills | the shape has no clear stroke structure; accept the fill or restyle it as bean stitch |
