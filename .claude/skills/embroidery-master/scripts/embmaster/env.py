"""Where the toolchain lives and how to call it."""
import os
import shutil
import subprocess
from pathlib import Path

SKILL_DIR = Path(os.environ.get("EMB_SKILL_DIR") or Path(__file__).resolve().parents[2])


def prefix():
    """Install folder written by scripts/setup.sh."""
    candidates = [os.environ.get("EMB_PREFIX"), "/opt/embroidery-master",
                  str(Path.home() / ".local/share/embroidery-master")]
    for c in candidates:
        if c and Path(c, "bin").is_dir():
            return Path(c)
    return Path(candidates[1])


def inkstitch_bin():
    for c in (os.environ.get("INKSTITCH_BINARY"), str(prefix() / "bin/inkstitch"), shutil.which("inkstitch")):
        if c and Path(c).exists():
            return c
    return None


def cli_bin():
    for c in (str(prefix() / "bin/cli-anything-inkstitch"), shutil.which("cli-anything-inkstitch")):
        if c and Path(c).exists():
            return c
    return None


def inkstitch_fonts_dir():
    d = prefix() / "src/inkstitch/fonts"
    return d if d.is_dir() else None


def fonts_dir():
    return SKILL_DIR / "assets" / "fonts"


class EngineError(RuntimeError):
    pass


def need_inkstitch():
    b = inkstitch_bin()
    if not b:
        raise EngineError(
            "Ink/Stitch is not installed. Run: bash %s/scripts/setup.sh" % SKILL_DIR)
    return b


def run_inkstitch(args, svg_path, timeout=1800):
    """Run one Ink/Stitch extension on an SVG. Returns stdout bytes."""
    cmd = [need_inkstitch(), *args, str(svg_path)]
    env = dict(os.environ, PYTHONWARNINGS="ignore")
    p = subprocess.run(cmd, capture_output=True, timeout=timeout, env=env)
    err = p.stderr.decode("utf-8", "replace").strip()
    if p.returncode != 0:
        raise EngineError("Ink/Stitch failed (%s):\n%s" % (" ".join(args), err[-3000:]))
    return p.stdout, err


def run_cli(args, timeout=1800, check=True):
    """Run cli-anything-inkstitch. Returns (returncode, stdout, stderr) as text."""
    b = cli_bin()
    if not b:
        raise EngineError("cli-anything-inkstitch is not installed. Run scripts/setup.sh")
    p = subprocess.run([b, *args], capture_output=True, text=True, timeout=timeout,
                       env=dict(os.environ, PYTHONWARNINGS="ignore"))
    if check and p.returncode != 0:
        raise EngineError("cli-anything-inkstitch %s failed:\n%s" % (" ".join(args[:3]), (p.stderr or p.stdout)[-3000:]))
    return p.returncode, p.stdout, p.stderr
