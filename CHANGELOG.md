# Changelog

All notable changes to preslice are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-15

### Added

- Mesh measurements from binary and ASCII STL and from 3MF (components, transforms and every build item): volume, flat and side surface area, height and bounding box.
- Filament and print time read from the comments of PrusaSlicer, OrcaSlicer, Bambu Studio, Cura and Simplify3D G-code, and from Bambu Studio and OrcaSlicer `.gcode.3mf` files.
- A physical estimate of filament and time from the mesh alone, for parts with no calibration.
- Calibration profiles learned from STL + G-code pairs: a ratio with a few parts, a fitted model with seven or more, and the error measured by leaving one part out.
- A price range on every quote, wider for parts outside the calibrated sizes.
- Costs: filament with waste, electricity, printer wear and maintenance, labor, failed prints, markup, minimum price and rounding for currencies with no decimals.
- `preslice.toml` settings with printers and materials, checked for unknown keys and impossible values.
- CLI: `quote`, `learn`, `inspect`, `profiles`, `init` and `mcp`, with table, Markdown, JSON and CSV output.
- An MCP server with read-only `quote_parts`, `measure_part` and `shop_settings` tools (`preslice[mcp]`).
- Examples: twelve parts with their real PrusaSlicer output, and three new parts to quote.
- CI on Python 3.11 to 3.14 on Linux, plus macOS and Windows.

[Unreleased]: https://github.com/victorbarrera1/preslice/compare/v0.1.0...develop
[0.1.0]: https://github.com/victorbarrera1/preslice/releases/tag/v0.1.0
