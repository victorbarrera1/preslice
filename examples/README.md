# Examples

- `history/`: twelve parts that were already printed. Each STL sits next to the header
  comments of the real G-code that PrusaSlicer 2.7.2 produced for it (0.4 mm nozzle,
  0.2 mm layers, 2 perimeters, 15% infill, PLA). Only the comments are kept, so the folder
  stays small; preslice only reads those comments anyway.
- `parts/`: three new parts to quote.
- `preslice.toml`: the settings of an example shop.

Try it from this folder:

```bash
preslice quote parts                      # rough: no calibration yet
preslice learn history --profile mk4-pla  # learn from the parts already sliced
preslice quote parts --detail             # calibrated, with the cost breakdown
preslice quote parts/knob.stl:10 -f markdown
```

## How close is it?

`python scripts/make_examples.py --check` rebuilds the examples, calibrates on `history/`
and then slices `parts/` for real with PrusaSlicer to compare. None of these three parts
was in the calibration:

| part        | preslice         | PrusaSlicer      | weight | time  |
|-------------|------------------|------------------|-------:|------:|
| knob        | 7.8 g, 33 min    | 7.9 g, 35 min    |  -1.1% | -3.9% |
| pen-cup     | 46.7 g, 241 min  | 49.3 g, 252 min  |  -5.3% | -4.1% |
| phone-stand | 25.9 g, 127 min  | 26.4 g, 129 min  |  -1.9% | -2.1% |

These are simple shapes and one slicer profile. Your own parts, printer and settings will
give their own numbers: `preslice learn` prints them every time you add parts.
