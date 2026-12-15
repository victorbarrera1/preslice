# preslice

**Quote a 3D print from the STL, before you slice it.** preslice reads the mesh, estimates filament and print time, and turns them into a price with your own costs. It learns your printer from the G-code you already have, so its estimates get close to what your slicer would say, and it tells you how close.

[![ci](https://github.com/victorbarrera1/preslice/actions/workflows/ci.yml/badge.svg)](https://github.com/victorbarrera1/preslice/actions/workflows/ci.yml)
[![license MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20macOS%20%7C%20Windows-lightgrey)

![demo of preslice: a rough quote, learning from sliced parts, then a calibrated quote](docs/demo.gif)

```bash
pipx install "git+https://github.com/victorbarrera1/preslice"
preslice learn old-jobs/ --profile mk4-pla   # STL + G-code pairs you already printed
preslice quote customer-order/ --qty 4       # new STLs, priced in seconds
```

## Why

Someone sends you five STL files and asks "how much?". Today you have two bad options:

- **Slice every file** to get grams and hours, then do the math in a spreadsheet. That's minutes per part, and most quote requests never turn into orders.
- **Guess from the size.** Fast, and wrong by 30% or more, so you either lose money or lose the customer.

Cost calculators exist, but they all start *after* slicing: you paste the grams and hours, or they read finished G-code. Online quote services work from the STL, but they price with their own machines and their own margins, not yours.

preslice sits in the gap: **it prices the STL directly, with a model fitted to your printer and your slicer profile**, learned from parts you already sliced.

## How it works

1. **Measure the mesh.** Volume, flat and side surface area, height and bounding box, straight from the STL or 3MF. No slicer needed.
2. **Learn your printer.** `preslice learn` pairs each STL with the G-code your slicer made for it and reads the filament and time the slicer reported. It fits a small model per profile (printer + material + slicer settings) and checks it by leaving one part out at a time, so the accuracy it prints is the error on parts it hadn't seen.
3. **Quote.** Each new part gets grams and hours from the model, then a price: filament, electricity, printer wear, labor, failed prints and your margin.
4. **Say how sure it is.** Every quote comes with a price range. Parts much bigger or smaller than anything in the calibration get a wider range and are marked with `*`.

| Calibration | What preslice does | Typical error |
|---|---|---|
| none | physical estimate from the mesh and default slicer settings | about 30% |
| 1 to 6 parts | scales that estimate by your printer's own ratio | shown after `learn` |
| 7 parts or more | fits weight (and time, from 8) on the part's surfaces, volume and height | shown after `learn` |

### How close is it?

Calibrated on the twelve parts in [`examples/history`](examples/history), then checked against PrusaSlicer 2.7.2 on three parts that were not in the calibration:

| part        | preslice         | PrusaSlicer      | weight | time  |
|-------------|------------------|------------------|-------:|------:|
| knob        | 7.8 g, 33 min    | 7.9 g, 35 min    |  -1.1% | -3.9% |
| pen-cup     | 46.7 g, 241 min  | 49.3 g, 252 min  |  -5.3% | -4.1% |
| phone-stand | 25.9 g, 127 min  | 26.4 g, 129 min  |  -1.9% | -2.1% |

Before calibration the same pen-cup was estimated at 3h 02m instead of 4h 12m. That gap is the reason calibration exists. Your parts and printer will give their own numbers, and `preslice learn` prints them every time.

## Install

preslice needs Python 3.11 or newer and has no dependencies of its own. It isn't on PyPI yet, so install it from GitHub:

```bash
pipx install "git+https://github.com/victorbarrera1/preslice"
# or, inside a virtual environment
pip install "git+https://github.com/victorbarrera1/preslice"
```

To use it from an AI agent, add the `mcp` extra:

```bash
pipx install "preslice[mcp] @ git+https://github.com/victorbarrera1/preslice"
```

## Quick start

The [`examples`](examples) folder has parts to try it on:

```bash
git clone https://github.com/victorbarrera1/preslice && cd preslice/examples
preslice quote parts                       # rough: no calibration yet
preslice learn history --profile mk4-pla   # learn from twelve parts already sliced
preslice quote parts --detail              # calibrated, with the cost of each part
preslice quote parts/knob.stl:10 -f markdown
```

```text
Part             Qty  Filament  Print time      Cost     Price  Range
knob.stl           1     8.2 g         33m  4.34 USD  6.08 USD  6.05 USD - 6.11 USD
pen-cup.stl        1    49.0 g      4h 01m  6.27 USD  8.77 USD  8.59 USD - 8.96 USD
phone-stand.stl    1    27.2 g      2h 07m  5.22 USD  7.31 USD  7.21 USD - 7.41 USD
Total: 22.16 USD  (range 21.85 USD - 22.48 USD)

mk4 | pla | Calibrated on 12 parts (mk4-pla): weight within 1.7% on average (worst 5.1%), time within 3.0% (worst 6.4%).
```

For your own shop:

```bash
preslice init                                   # writes preslice.toml: edit your costs
preslice learn ~/prints/2026 --profile mk4-pla  # folders of STL + G-code
preslice quote order.3mf bracket.stl:12 -m petg -f markdown > quote.md
```

## Commands

| Command | What it does |
|---|---|
| `preslice quote FILES...` | Prices STL or 3MF files, or folders of them. `part.stl:4` asks for four copies. |
| `preslice learn FILES... -p PROFILE` | Adds STL + G-code pairs to a calibration profile and prints its accuracy. `--reset` starts the profile over. |
| `preslice inspect FILE` | Shows what preslice reads from an STL, 3MF or G-code file. |
| `preslice profiles` | Lists your calibration profiles and how accurate each one is. |
| `preslice init` | Writes a commented `preslice.toml` in the current folder. |
| `preslice mcp` | Runs the MCP server for AI agents (needs the `mcp` extra). |

Useful `quote` options: `-q/--qty` copies of every part, `-p/--profile` the calibration to use, `--printer` and `-m/--material` from your settings, `--detail` for the cost breakdown, `-f table|markdown|json|csv` for the output, `--title` for the Markdown quote.

### Pairing parts with their G-code

`learn` matches each STL with a sliced file of the same name in the same folder: `bracket.stl` with `bracket.gcode`, PrusaSlicer's `bracket_0.2mm_PLA_MK4_1h2m.gcode`, or `bracket.gcode.3mf`. A Bambu Studio or OrcaSlicer `.gcode.3mf` that holds both the model and the result works on its own. Keep one profile per printer, material and slicer preset: a PETG profile on the same printer is a different profile.

### What preslice reads

| File | Read for |
|---|---|
| `.stl` (binary and ASCII) | the part |
| `.3mf` | the part, with components, transforms and every build item |
| `.gcode` from PrusaSlicer, OrcaSlicer, Bambu Studio, Cura, Simplify3D | filament grams and print time |
| `.gcode.3mf` from Bambu Studio or OrcaSlicer | the part, filament grams and print time |

Only the comments at the start and end of a G-code file are read, so large files are fast.

## Settings

`preslice init` writes a `preslice.toml`. preslice uses the nearest one in the current folder or its parents, or the file given with `--config`. The calibration is saved next to it in `preslice-calibration.json` (or in `$PRESLICE_CALIBRATION`).

```toml
[shop]
currency = "USD"
decimals = 2               # 0 for CLP, JPY...
round_to = 0               # round prices up to a multiple, e.g. 100 for CLP; 0 = off
electricity_per_kwh = 0.18
labor_per_hour = 20
setup_minutes = 10         # once per job: slicing, bed prep, starting the print
post_minutes_per_part = 2  # removing, cleaning and packing each part
failure_rate = 0.05        # share of prints you have to redo
markup = 0.40              # price = cost + 40%
minimum_price = 5

[printers.mk4]
power_w = 120              # average draw while printing
price = 800                # what the printer cost you
lifetime_hours = 5000
maintenance_per_hour = 0.05

[materials.pla]
price_per_kg = 20
density = 1.24
waste = 0.05               # purges, spool ends
```

How the price is built, per job:

| Line | Formula |
|---|---|
| Filament | grams x copies x (1 + waste) / 1000 x price per kg |
| Electricity | power in kW x print hours x price per kWh |
| Printer wear | print hours x (printer price / lifetime hours + maintenance per hour) |
| Labor | (setup minutes + post-processing minutes x copies) / 60 x labor per hour |
| Failed prints | (filament + electricity + wear) x failure rate / (1 - failure rate) |
| Price | the larger of cost x (1 + markup) and the minimum price, rounded up |

Unknown keys and impossible values (a negative price, a failure rate of 1) are reported with the file and the key, instead of being ignored.

## Use it from an AI agent (MCP)

`preslice mcp` is an MCP server with three read-only tools:

- `quote_parts(files, quantities, material, printer, profile)`: the same quote as the CLI, as JSON.
- `measure_part(file)`: size, volume and surfaces of an STL or 3MF.
- `shop_settings()`: the currency, printers, materials and calibration profiles it will use.

With Claude Code:

```bash
claude mcp add preslice -- preslice mcp
```

Any other MCP client:

```json
{
  "mcpServers": {
    "preslice": {
      "command": "preslice",
      "args": ["mcp"],
      "env": { "PRESLICE_CONFIG": "/path/to/your/preslice.toml" }
    }
  }
}
```

Then an agent that receives an order by mail can answer "four of these brackets in PETG come to 31.20 USD, ready in about 9 hours" without opening a slicer. The server never writes files, so it can't change your calibration.

## Output formats

- `table` (default): for you, with colors on a terminal.
- `markdown`: a quote to paste into an email or a chat with a customer. It shows prices, not your costs.
- `json`: every number, for scripts.
- `csv`: one line per part, for a spreadsheet.

## Limits

preslice is an estimate, and it says so. Know where it is weaker:

- **Supports are not modeled.** A calibration with parts that need supports absorbs part of that cost, but a single part with heavy supports will be underestimated.
- **One profile, one set of slicer settings.** If you change infill, walls or layer height, learn a new profile.
- **Parts far outside the calibration** (much bigger or smaller) get a wider range and a `*`. Add a part of that size to the profile to fix it.
- **Binary G-code (`.bgcode`) is not read.** Export plain G-code, or use the `.gcode.3mf` file.
- **Only PrusaSlicer's output has been tested against real files.** The other slicers are read from their documented comment formats. If yours doesn't work, please open an issue with the first and last 50 lines of the file.

## Contributing

Bug reports, slicer formats and real calibration results are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
