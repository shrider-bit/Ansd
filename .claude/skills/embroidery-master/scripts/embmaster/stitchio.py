"""Read any machine embroidery file into plain Python structures (millimetres, y down)."""
import math
from dataclasses import dataclass, field
from pathlib import Path

import pyembroidery as pe

STITCH, JUMP, TRIM, STOP, END, COLOR_CHANGE = pe.STITCH, pe.JUMP, pe.TRIM, pe.STOP, pe.END, pe.COLOR_CHANGE
_MASK = pe.COMMAND_MASK


@dataclass
class Run:
    """Needle points sewn without lifting the thread (between jumps/trims)."""
    points: list                    # [(x_mm, y_mm), ...]
    color: int                      # index into Design.colors
    trimmed_before: bool = False    # a trim command preceded this run
    jump_in_mm: float = 0.0         # travel from the previous run's last point


@dataclass
class Design:
    path: str
    runs: list = field(default_factory=list)
    colors: list = field(default_factory=list)    # [(r, g, b)] per colour block, in sewing order
    thread_names: list = field(default_factory=list)
    stitch_count: int = 0           # needle penetrations (STITCH commands)
    jump_count: int = 0
    trim_count: int = 0
    color_changes: int = 0
    stops: int = 0
    bounds: tuple = (0.0, 0.0, 0.0, 0.0)   # min_x, min_y, max_x, max_y in mm
    raw_commands: int = 0
    extras: dict = field(default_factory=dict)

    @property
    def width(self):
        return self.bounds[2] - self.bounds[0]

    @property
    def height(self):
        return self.bounds[3] - self.bounds[1]

    def blocks(self):
        """Runs grouped by colour block."""
        out = {}
        for r in self.runs:
            out.setdefault(r.color, []).append(r)
        return [out[k] for k in sorted(out)]


def supported_read_extensions():
    return sorted({f["extension"] for f in pe.supported_formats() if "reader" in f})


def supported_write_extensions():
    return sorted({f["extension"] for f in pe.supported_formats() if "writer" in f})


def read_pattern(path):
    path = str(path)
    if not Path(path).is_file():
        raise FileNotFoundError(path)
    pattern = pe.read(path)
    if pattern is None:
        raise ValueError("%s: not a stitch file pyembroidery can read (readable: %s)"
                         % (path, ", ".join(supported_read_extensions())))
    return pattern


def load(path):
    """Parse a stitch file into runs. Works for DST, PES, JEF, VP3, EXP, XXX and the rest of pyembroidery's readers."""
    pattern = read_pattern(path)
    d = Design(path=str(path))
    d.extras = dict(pattern.extras)
    d.raw_commands = len(pattern.stitches)

    threads = list(pattern.threadlist)
    color = 0
    cur = []
    trimmed = False
    last_end = None
    pending_jump = 0.0
    last_pen = None
    moved = False
    xs, ys = [], []

    def close():
        nonlocal cur, trimmed, last_end, pending_jump
        if len(cur) >= 2:
            jump_in = 0.0
            if last_end is not None:
                jump_in = math.dist(last_end, cur[0])
            d.runs.append(Run(points=cur, color=color, trimmed_before=trimmed, jump_in_mm=jump_in))
            last_end = cur[-1]
            trimmed = False
        cur = []

    for x, y, cmd in pattern.stitches:
        c = cmd & _MASK
        pt = (x / 10.0, y / 10.0)
        if c == STITCH:
            # A run holds needle penetrations only. After a jump the first stitch record is the
            # landing penetration: the move that leads to it is travel, not a sewn stitch.
            if not cur and not moved and last_pen is not None:
                cur.append(last_pen)    # thread cut in place, sewing resumes from the same hole
            cur.append(pt)
            last_pen = pt
            moved = False
            d.stitch_count += 1
            xs.append(pt[0]); ys.append(pt[1])
        elif c == JUMP:
            close()
            moved = True
            d.jump_count += 1
        elif c == TRIM:
            close()
            trimmed = True
            d.trim_count += 1
        elif c in (COLOR_CHANGE, STOP):
            close()
            trimmed = True
            if c == COLOR_CHANGE:
                d.color_changes += 1
            else:
                d.stops += 1
            color += 1
        elif c == END:
            close()
            break
    close()

    # A run that starts at the previous point duplicates it; drop zero-length lead-ins.
    for r in d.runs:
        if len(r.points) >= 2 and r.points[0] == r.points[1]:
            r.points = r.points[1:]
    d.runs = [r for r in d.runs if len(r.points) >= 2]

    n_blocks = (max((r.color for r in d.runs), default=0) + 1) if d.runs else 0
    for i in range(n_blocks):
        if i < len(threads):
            t = threads[i]
            d.colors.append((t.get_red(), t.get_green(), t.get_blue()))
            d.thread_names.append(" ".join(str(v) for v in (t.brand, t.catalog_number, t.description) if v))
        else:
            # formats without colour data (DST, EXP): give each block a distinct readable colour
            d.colors.append(_FALLBACK[i % len(_FALLBACK)])
            d.thread_names.append("")
    if xs:
        d.bounds = (min(xs), min(ys), max(xs), max(ys))
    return d


_FALLBACK = [(40, 90, 160), (190, 60, 50), (60, 140, 80), (220, 170, 40), (120, 70, 150), (230, 120, 40),
             (60, 60, 60), (200, 100, 140), (70, 160, 170), (140, 100, 60), (150, 150, 150), (20, 40, 90)]


def stitch_lengths(run):
    p = run.points
    return [math.dist(p[i], p[i + 1]) for i in range(len(p) - 1)]
