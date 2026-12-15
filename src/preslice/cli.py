"""Command line: preslice quote | learn | inspect | profiles | init | mcp."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, report
from .config import CONFIG_NAME, TEMPLATE, ConfigError
from .config import load as load_config
from .estimate import Calibration, Settings
from .mesh import MeshError
from .mesh import load as load_mesh
from .quoting import ProfileError, choose_calibration, expand_items, make_report
from .sliced import SlicedError
from .sliced import load as load_sliced
from .store import calibration_path, expand, load_all, pair, sample_from, save_all


def _common(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help=f"settings file (default: the nearest {CONFIG_NAME})")
    p.add_argument("--calibration", help="calibration file (default: preslice-calibration.json next to it)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="preslice",
        description="Quote a 3D print from the STL before you slice it, calibrated to your own printer.",
    )
    parser.add_argument("--version", action="version", version=f"preslice {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    q = sub.add_parser("quote", help="price STL or 3MF files (or folders of them)")
    q.add_argument("files", nargs="+", help="part.stl, part.stl:4 for four copies, or a folder")
    q.add_argument("-q", "--qty", type=int, default=1, help="copies of each part (default 1)")
    q.add_argument("-p", "--profile", help="calibration profile to use")
    q.add_argument("--printer", help="printer from the settings file")
    q.add_argument("-m", "--material", help="material from the settings file (default: the first one)")
    q.add_argument("-f", "--format", choices=["table", "markdown", "json", "csv"], default="table")
    q.add_argument("--detail", action="store_true", help="show the cost breakdown of each part")
    q.add_argument("--title", default="Quote", help="title of the Markdown quote")
    _common(q)

    learn = sub.add_parser("learn", help="calibrate with parts you already sliced (STL + G-code)")
    learn.add_argument("files", nargs="+", help="meshes and their G-code, sliced .gcode.3mf, or folders")
    learn.add_argument("-p", "--profile", required=True, help="name for this printer/material/settings")
    learn.add_argument("-m", "--material", help="material, for slicers that report length (Cura)")
    learn.add_argument("--reset", action="store_true", help="forget the profile's old samples first")
    _common(learn)

    inspect = sub.add_parser("inspect", help="show what preslice reads from a file")
    inspect.add_argument("file")
    _common(inspect)

    profiles = sub.add_parser("profiles", help="list calibration profiles and how accurate they are")
    _common(profiles)

    init = sub.add_parser("init", help=f"write a {CONFIG_NAME} with your shop's costs")
    init.add_argument("--force", action="store_true", help="overwrite an existing file")

    sub.add_parser("mcp", help="run as an MCP server so AI agents can quote parts (needs preslice[mcp])")
    return parser


def _fail(message: str) -> int:
    print(f"preslice: {message}", file=sys.stderr)
    return 1


def cmd_quote(args) -> int:
    cfg = load_config(args.config)
    cals = load_all(calibration_path(args.calibration, cfg.source))
    cal = choose_calibration(cals, args.profile)
    if args.qty < 1:
        return _fail("--qty must be at least 1")
    items = expand_items(args.files, args.qty)
    if not items:
        return _fail("no STL or 3MF files found")
    rep = make_report(items, cfg, cal, args.printer, args.material)
    if args.format == "json":
        sys.stdout.write(report.as_json(rep))
    elif args.format == "csv":
        sys.stdout.write(report.as_csv(rep))
    elif args.format == "markdown":
        sys.stdout.write(report.markdown(rep, args.title))
    else:
        sys.stdout.write(report.table(rep, detail=args.detail))
    if rep.errors and args.format != "table":
        for path, message in rep.errors:
            print(f"preslice: skipped {path}: {message}", file=sys.stderr)
    return 1 if rep.errors else 0


def cmd_learn(args) -> int:
    cfg = load_config(args.config)
    path = calibration_path(args.calibration, cfg.source)
    cals = load_all(path)
    _, material = cfg.material(args.material)
    files = expand(args.files, ("mesh", "sliced", "both"))
    pairing = pair(files)
    if not pairing.pairs:
        return _fail("no mesh + G-code pairs found (part.stl with part.gcode, or a sliced .gcode.3mf)")
    cal = cals.get(args.profile)
    if cal is None or args.reset:
        cal = Calibration(args.profile, Settings(density=material.density))
    problems = 0
    for mesh_path, sliced_path in pairing.pairs:
        try:
            sample = sample_from(mesh_path, sliced_path, material.density)
        except (MeshError, SlicedError, OSError) as exc:
            print(f"skipped {sliced_path.name}: {exc}", file=sys.stderr)
            problems += 1
            continue
        cal.add(sample)
        print(f"  {sample.name:<28} {sample.grams:8.2f} g  {report.duration(sample.seconds / 3600):>9}")
    for f in pairing.unpaired:
        print(f"  no pair for {f.name}", file=sys.stderr)
    if not cal.samples:
        return _fail("nothing to learn from")
    cal.fit()
    cals[args.profile] = cal
    save_all(path, cals)
    print(f"\n{report.accuracy(cal)}")
    print(f"Saved to {path}")
    if len(cal.samples) < 8:
        print("Tip: with 8 or more parts of different shapes preslice fits your printer instead of scaling.")
    return 1 if problems else 0


def cmd_inspect(args) -> int:
    path = Path(args.file)
    shown = False
    try:
        stats = load_mesh(path)
        x, y, z = stats.size_mm
        print(f"{path.name}")
        print(f"  size        {x:.1f} x {y:.1f} x {z:.1f} mm")
        print(f"  volume      {stats.volume_cm3:.2f} cm3")
        print(f"  surface     {stats.area_cm2:.2f} cm2 ({stats.flat_area_mm2 / 100:.2f} flat)")
        print(f"  triangles   {stats.triangles}")
        shown = True
    except MeshError:
        pass
    try:
        result = load_sliced(path)
        if not shown:
            print(f"{path.name}")
        print(f"  sliced by   {result.slicer}")
        print(f"  filament    {result.grams:.2f} g")
        print(f"  print time  {report.duration(result.hours)}")
        shown = True
    except SlicedError:
        pass
    return 0 if shown else _fail(f"{path.name}: not a mesh or sliced file preslice can read")


def cmd_profiles(args) -> int:
    cfg = load_config(args.config)
    path = calibration_path(args.calibration, cfg.source)
    cals = load_all(path)
    if not cals:
        print(f"No calibration profiles in {path}. Create one with `preslice learn`.")
        return 0
    for cal in cals.values():
        print(report.accuracy(cal))
    return 0


def cmd_init(args) -> int:
    path = Path.cwd() / CONFIG_NAME
    if path.exists() and not args.force:
        return _fail(f"{path} already exists (use --force to overwrite)")
    path.write_text(TEMPLATE, encoding="utf-8")
    print(f"Wrote {path}. Put your own prices in it.")
    return 0


def cmd_mcp(args) -> int:
    try:
        from .mcp_server import run
    except ImportError:
        return _fail('the MCP server needs the extra: pip install "preslice[mcp]"')
    run()
    return 0


COMMANDS = {
    "quote": cmd_quote,
    "learn": cmd_learn,
    "inspect": cmd_inspect,
    "profiles": cmd_profiles,
    "init": cmd_init,
    "mcp": cmd_mcp,
}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (ConfigError, ProfileError) as exc:
        return _fail(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
