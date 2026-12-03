#!/usr/bin/env bash
# Installs the embroidery-master toolchain. Safe to re-run: finished steps are skipped.
#
#   setup.sh                 install everything, then copy the skills to ~/.claude/skills
#   setup.sh --no-skills     install the tools only
#   setup.sh --force         rebuild from scratch
#
# What it installs (all pinned to commits that were read before first use):
#   Ink/Stitch v3.2.2 from source, run headless      github.com/inkstitch/inkstitch
#   Ink/Stitch's pyembroidery fork                   github.com/inkstitch/pyembroidery
#   inkex (Inkscape extensions library)              gitlab.com/inkscape/extensions
#   cli-anything-inkstitch 0.1.3                     github.com/bobbymarko/cli-anything-inkstitch
#   pyembroidery 1.5.1, vtracer, uharfbuzz, ...      PyPI
# Nothing is fetched from anywhere else, and nothing runs with network access afterwards.
set -euo pipefail

INKSTITCH_TAG=v3.2.2
INKSTITCH_COMMIT=c49776a6fa63453942bbb6ca67c1d2aba8ef5a64
PYEMB_FORK_COMMIT=13e94dbfc4a3b7de93ce2e771bf8ccf22e3551cb
INKEX_COMMIT=1792934a09046fdef8aab20d05aad9c47f825bf5
CLI_COMMIT=ef4656510da762a52497e3c267088c7d00296b47

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$HERE")"
FORCE=0; SKILLS=1
for a in "$@"; do
  case "$a" in
    --force) FORCE=1 ;;
    --no-skills) SKILLS=0 ;;
    -h|--help) sed -n 2,14p "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: $a" >&2; exit 2 ;;
  esac
done

if [ -n "${EMB_PREFIX:-}" ]; then PREFIX="$EMB_PREFIX"
elif [ -w /opt ] || [ "$(id -u)" = 0 ]; then PREFIX=/opt/embroidery-master
else PREFIX="$HOME/.local/share/embroidery-master"; fi
if [ -w /usr/local/bin ]; then BIN_LINKS=/usr/local/bin; else BIN_LINKS="$HOME/.local/bin"; fi
PY="${EMB_PYTHON:-python3}"

say()  { printf '\n== %s\n' "$*"; }
fail() { printf 'setup failed: %s\n' "$*" >&2; exit 1; }

"$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || fail "Python 3.10 or newer is required"
command -v git >/dev/null || fail "git is required"
[ "$FORCE" = 1 ] && rm -rf "$PREFIX"
mkdir -p "$PREFIX/src" "$PREFIX/bin" "$BIN_LINKS"

# Fetch one exact commit into a fresh directory, without the rest of the history.
fetch_commit() {  # url commit dest
  local url="$1" commit="$2" dest="$3"
  if [ -d "$dest/.git" ] && [ "$(git -C "$dest" rev-parse HEAD 2>/dev/null)" = "$commit" ]; then return 0; fi
  rm -rf "$dest"; mkdir -p "$dest"
  git -C "$dest" init -q
  git -C "$dest" remote add origin "$url"
  local n
  for n in 1 2 3 4; do
    if GIT_LFS_SKIP_SMUDGE=1 git -C "$dest" fetch -q --depth 1 origin "$commit"; then
      git -C "$dest" -c advice.detachedHead=false checkout -q FETCH_HEAD
      [ "$(git -C "$dest" rev-parse HEAD)" = "$commit" ] || fail "$url: got a different commit than $commit"
      return 0
    fi
    sleep $((n * 3))
  done
  fail "could not fetch $url. If this is a Claude Code cloud session, the repository may need to be reachable through the session's git access."
}

say "Ink/Stitch $INKSTITCH_TAG source"
fetch_commit https://github.com/inkstitch/inkstitch "$INKSTITCH_COMMIT" "$PREFIX/src/inkstitch"
fetch_commit https://github.com/inkstitch/pyembroidery "$PYEMB_FORK_COMMIT" "$PREFIX/src/inkstitch/pyembroidery"

say "inkex library"
fetch_commit https://gitlab.com/inkscape/extensions.git "$INKEX_COMMIT" "$PREFIX/src/inkex-extensions"
# inkex's package metadata does not parse with current pip, so the package folder is used directly.
mkdir -p "$PREFIX/pylib"
rm -rf "$PREFIX/pylib/inkex" "$PREFIX/pylib/wx"
cp -r "$PREFIX/src/inkex-extensions/inkex" "$PREFIX/pylib/inkex"
cp -r "$HERE/wx_stub/wx" "$PREFIX/pylib/wx"

say "Python environment for Ink/Stitch"
if [ ! -x "$PREFIX/engine-venv/bin/python" ]; then "$PY" -m venv "$PREFIX/engine-venv"; fi
EPIP="$PREFIX/engine-venv/bin/pip"
if [ ! -f "$PREFIX/engine-venv/.ok" ]; then
  "$EPIP" install -q --upgrade pip
  "$EPIP" install -q -r "$HERE/requirements-engine.txt" \
    || { echo "pinned versions unavailable, using compatible ranges"; "$EPIP" install -q -r "$HERE/requirements-engine-loose.txt"; }
  "$EPIP" install -q "$PREFIX/src/inkstitch/pyembroidery"
  touch "$PREFIX/engine-venv/.ok"
fi

say "cli-anything-inkstitch and tools"
fetch_commit https://github.com/bobbymarko/cli-anything-inkstitch "$CLI_COMMIT" "$PREFIX/src/cli-anything-inkstitch"
if [ ! -x "$PREFIX/venv/bin/python" ]; then "$PY" -m venv "$PREFIX/venv"; fi
TPIP="$PREFIX/venv/bin/pip"
if [ ! -f "$PREFIX/venv/.ok" ]; then
  "$TPIP" install -q --upgrade pip
  "$TPIP" install -q "$PREFIX/src/cli-anything-inkstitch[satin]"
  "$TPIP" install -q -r "$HERE/requirements-tools.txt"
  touch "$PREFIX/venv/.ok"
fi

say "Launchers"
cat > "$PREFIX/bin/inkstitch" <<LAUNCH
#!/bin/bash
# Ink/Stitch $INKSTITCH_TAG, run from source without a display.
export PYTHONPATH="$PREFIX/pylib\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONWARNINGS="\${PYTHONWARNINGS:-ignore}"
exec "$PREFIX/engine-venv/bin/python" "$PREFIX/src/inkstitch/inkstitch.py" "\$@"
LAUNCH
echo "$INKSTITCH_TAG (linux-source) 2025-06-15" > "$PREFIX/bin/VERSION"
cat > "$PREFIX/bin/cli-anything-inkstitch" <<LAUNCH
#!/bin/bash
export INKSTITCH_BINARY="\${INKSTITCH_BINARY:-$PREFIX/bin/inkstitch}"
export INKSTITCH_SOURCE="\${INKSTITCH_SOURCE:-$PREFIX/src/inkstitch}"
export PYTHONWARNINGS="\${PYTHONWARNINGS:-ignore}"
exec "$PREFIX/venv/bin/cli-anything-inkstitch" "\$@"
LAUNCH
cat > "$PREFIX/bin/emb" <<LAUNCH
#!/bin/bash
# embroidery-master tools. The code lives in the skill folder; EMB_SKILL_DIR overrides which copy runs.
export EMB_PREFIX="$PREFIX"
SK="\${EMB_SKILL_DIR:-}"
if [ -z "\$SK" ]; then
  for d in "\$HOME/.claude/skills/embroidery-master" "$SKILL_DIR"; do
    if [ -d "\$d/scripts/embmaster" ]; then SK="\$d"; break; fi
  done
fi
[ -n "\$SK" ] || { echo "emb: the embroidery-master skill folder was not found; set EMB_SKILL_DIR" >&2; exit 1; }
export EMB_SKILL_DIR="\$SK"
export PYTHONPATH="\$SK/scripts\${PYTHONPATH:+:\$PYTHONPATH}"
export PYTHONWARNINGS="\${PYTHONWARNINGS:-ignore}"
exec "$PREFIX/venv/bin/python" -m embmaster "\$@"
LAUNCH
chmod +x "$PREFIX/bin/inkstitch" "$PREFIX/bin/cli-anything-inkstitch" "$PREFIX/bin/emb"
for t in inkstitch cli-anything-inkstitch emb; do ln -sf "$PREFIX/bin/$t" "$BIN_LINKS/$t"; done

say "Stitch parameter list from the Ink/Stitch source"
"$PREFIX/bin/cli-anything-inkstitch" schema extract >/dev/null 2>&1 || echo "note: schema extract did not run; the CLI falls back to its built-in list"

if [ "$SKILLS" = 1 ]; then
  say "Skills -> $HOME/.claude/skills"
  mkdir -p "$HOME/.claude/skills"
  for s in embroidery-master embroidery-digitization cli-anything-inkstitch; do
    src="$(dirname "$SKILL_DIR")/$s"
    dst="$HOME/.claude/skills/$s"
    [ -d "$src" ] || { echo "skip $s (not next to this skill)"; continue; }
    [ "$(cd "$src" && pwd -P)" = "$(mkdir -p "$dst" && cd "$dst" && pwd -P)" ] && continue
    rm -rf "$dst"; cp -r "$src" "$dst"
    echo "installed $s"
  done
fi

say "Check"
"$PREFIX/bin/emb" doctor
case ":$PATH:" in *":$BIN_LINKS:"*) ;; *) echo "note: add $BIN_LINKS to PATH" ;; esac
