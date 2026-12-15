"""Record docs/demo.gif from the real output of preslice on the examples.

Usage:  python scripts/demo_gif.py      (needs Pillow and preslice installed)

The examples are copied to a throwaway folder, every command really runs there,
and its output is drawn frame by frame in a fake terminal window.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent

WIDTH, HEIGHT = 1100, 500
MARGIN, LINE, SIZE = 22, 23, 16
BG, FG, PROMPT, GRAY = (24, 26, 33), (230, 232, 238), (126, 211, 133), (140, 146, 160)
ANSI = {
    "31": (240, 113, 120),
    "32": (126, 211, 133),
    "33": (236, 196, 107),
    "35": (200, 150, 240),
    "36": (110, 200, 230),
    "90": (130, 136, 150),
}
FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    "C:/Windows/Fonts/consola.ttf",
]
ESCAPE = re.compile(r"\033\[([0-9;]*)m")
COLUMNS = (WIDTH - 2 * MARGIN) // 10

Span = tuple[str, tuple[int, int, int]]

# (what the viewer sees typed, seconds to hold the output); lines starting with # clear the screen
DEMO = [
    ("# A customer sends three STL files. No slicer, no calibration yet:", 0),
    ("preslice quote parts", 4.5),
    ("# Teach it your printer with jobs you already sliced (STL + G-code):", 0),
    ("preslice learn history --profile mk4-pla", 4.5),
    ("# The same parts, now calibrated: closer, with a narrow range", 0),
    ("preslice quote parts", 4.5),
    ("# Ten knobs, as a quote ready to send:", 0),
    ("preslice quote parts/knob.stl:10 -f markdown", 5),
]


def font() -> ImageFont.ImageFont:
    for path in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, SIZE)
    return ImageFont.load_default()


def spans(line: str) -> list[Span]:
    """Split a line with ANSI color codes into (text, rgb) pieces."""
    out: list[Span] = []
    color = FG
    pos = 0
    for match in ESCAPE.finditer(line):
        if match.start() > pos:
            out.append((line[pos : match.start()], color))
        codes = [c for c in match.group(1).split(";") if c and c != "1"]
        color = ANSI.get(codes[-1], FG) if codes else FG
        pos = match.end()
    if pos < len(line):
        out.append((line[pos:], color))
    return out


def wrap(line: list[Span]) -> list[list[Span]]:
    """Wrap a colored line at COLUMNS characters, on spaces when possible."""
    rows: list[list[Span]] = [[]]
    width = 0
    for text, color in line:
        for word in re.split(r"( +)", text):
            if not word:
                continue
            if width + len(word) > COLUMNS and width and not word.isspace():
                rows.append([])
                width = 0
            if word.isspace() and width == 0 and len(rows) > 1:
                continue
            rows[-1].append((word, color))
            width += len(word)
    return rows


def execute(command: str, cwd: Path, env: dict) -> list[list[Span]]:
    result = subprocess.run(
        command, shell=True, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    text = result.stdout.replace(str(cwd), "~/print-shop")
    rows: list[list[Span]] = []
    for line in text.rstrip("\n").splitlines():
        rows.extend(wrap(spans(line)) if line else [[]])
    return rows


def frame(screen: list[list[Span]], fnt, cursor: bool) -> Image.Image:
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)
    for i, dot in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        draw.ellipse((MARGIN + i * 22, 12, MARGIN + i * 22 + 12, 24), fill=dot)
    visible = screen[-((HEIGHT - 52) // LINE) :]
    y = 44
    x = MARGIN
    for line in visible:
        x = MARGIN
        for text, color in line:
            draw.text((x, y), text, font=fnt, fill=color)
            x += fnt.getlength(text)
        y += LINE
    if cursor and visible:
        draw.rectangle((x + 2, y - LINE + 3, x + 11, y - 3), fill=GRAY)
    return img


def main() -> None:
    shop = Path(tempfile.mkdtemp(prefix="preslice-demo-")) / "print-shop"
    shutil.copytree(ROOT / "examples", shop)
    (shop / "preslice-calibration.json").unlink(missing_ok=True)
    env = dict(os.environ, FORCE_COLOR="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    env.pop("NO_COLOR", None)
    env.pop("PRESLICE_CALIBRATION", None)
    env.pop("PRESLICE_CONFIG", None)

    fnt = font()
    frames: list[Image.Image] = []
    durations: list[int] = []
    screen: list[list[Span]] = []

    def snap(cursor: bool, ms: int) -> None:
        frames.append(frame(screen, fnt, cursor))
        durations.append(ms)

    for shown, hold in DEMO:
        is_comment = shown.startswith("#")
        color = GRAY if is_comment else FG
        if is_comment and screen:
            screen.clear()
        screen.append([("$ ", PROMPT)])
        snap(True, 400)
        step = 3
        for i in range(step, len(shown) + step, step):
            screen[-1] = [("$ ", PROMPT), (shown[:i], color)]
            snap(True, 30)
        snap(True, 300)
        if not is_comment:
            screen.extend(execute(shown, shop, env))
            screen.append([])
            snap(False, int(hold * 1000))
    screen.append([("$ ", PROMPT)])
    snap(True, 2000)
    shutil.rmtree(shop.parent, ignore_errors=True)

    target = ROOT / "docs" / "demo.gif"
    target.parent.mkdir(exist_ok=True)
    palette = [f.quantize(colors=32, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette[0].save(
        target, save_all=True, append_images=palette[1:], duration=durations, loop=0, optimize=True
    )
    print(f"{target} ({target.stat().st_size // 1024} KB, {len(frames)} frames)", file=sys.stderr)


if __name__ == "__main__":
    main()
