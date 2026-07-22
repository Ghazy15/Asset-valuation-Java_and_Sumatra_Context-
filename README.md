# Valuation Pipeline

## Project layout

```
version3/
├── main.py                 # entry point: python main.py
├── requirements.txt
├── src/
│   ├── config.py            # unchanged (paths updated to data/)
│   ├── utils.py              # unchanged
│   ├── geomapping.py         # unchanged
│   ├── asset_mapping.py      # unchanged
│   ├── comparable_prefilter.py  # unchanged
│   ├── valuation.py          # unchanged
│   ├── search.py             # NEW - geo/admin search helpers (was in main.py)
│   ├── type_mapping.py       # NEW - property-type resolution (was in main.py)
│   ├── asset_processor.py    # NEW - single-asset pipeline (was the main.py loop body)
│   ├── pipeline_runner.py    # NEW - orchestrates load -> loop -> export (was __main__ block)
│   ├── excel_report.py       # NEW - Excel/CSV export (was main.py's export block)
│   ├── report_metadata.py    # NEW - COLUMN_UNIT_RENAME / COLUMN_GLOSSARY constants
│   └── logging_setup.py      # NEW - StdoutTee log-file plumbing
├── data/
│   ├── internal_asset.csv    # <- move your internal_asset.csv here
│   └── mapid/                # <- move your mapid/ POI CSVs here
├── output/                   # generated reports land here (as before)
├── .cache/                   # geospatial cache (as before)
└── tests/                    # empty for now, see below
```

## Migration steps (Windows, from your existing `version3` folder)

1. Copy all the files from this delivery into your `version3` folder, overwriting
   `main.py`, `config.py`, `utils.py`, `geomapping.py`, `asset_mapping.py`,
   `comparable_prefilter.py`, and `valuation.py` (the last six now live under `src/`
   — delete the old flat copies at the project root once you've confirmed the new
   ones work).
2. Move your data files:
   ```
   move internal_asset.csv data\internal_asset.csv
   move mapid data\mapid
   ```
3. Delete `__pycache__` (stale bytecode from the old flat layout):
   ```
   rmdir /s /q __pycache__
   ```
4. Delete `.cache` too, since geomapping's cache validity check compares file
   mtimes against `POI_FILES` paths, which changed:
   ```
   rmdir /s /q .cache
   ```
5. Run it exactly as before, from the project root:
   ```
   python main.py
   ```

Nothing about *how* you run it changed — `python main.py` from the project root
still works, `output/` and `.cache/` still land in the same place. Only the
internal module layout and the two data-file locations moved.

## What changed functionally vs. the old main.py

Nothing in the algorithm/logic changed — this was a pure reorganization. Two
small, deliberate hygiene fixes were made along the way (both no-ops for
correct behavior, just quieter/safer code):

- `db_filtered` is now explicitly `.copy()`'d in `asset_processor.py` right after
  the type filter, before new columns are assigned to it. The old code
  assigned into a filtered view of `market_raw` without copying first, which
  pandas tolerates but warns about (`SettingWithCopyWarning`).
- Two unused Excel formats (`currency_fmt`, `num_fmt`) that were defined but
  never referenced in the old report code were dropped.

Everything else — filter thresholds, tier logic, adjustment math, column
names, sheet layout, print/log wording — is byte-for-byte the same, just
moved into smaller files.

## Why main.py was split the way it was

The old `main.py` mixed four concerns in 864 lines: CLI/logging setup, a
~320-line per-asset processing loop, small search/mapping helper functions,
and a ~250-line Excel-formatting block. None of those needed to be in one
file:

- `asset_processor.py` is now independently testable — you can call
  `process_single_asset(idx, row, market_raw, admin_clean_cols)` on one row
  in a unit test without running the whole pipeline or touching Excel.
- `excel_report.py` has zero business logic in it; if you ever want to
  change the report look, you don't have to scroll past the valuation math
  to find it.
- `search.py` / `type_mapping.py` are small, pure, easily unit-testable
  helpers that were previously buried between the logging setup and the
  `__main__` block.
- `pipeline_runner.py` is now just orchestration — load data, loop, export —
  readable top to bottom in under 150 lines.

`main.py` itself is now 12 lines: it just puts `src/` on the path and calls
`run_pipeline()`.

## Suggested next step: tests

`asset_processor.process_single_asset()` and the pure functions in
`search.py`, `valuation.py`, and `comparable_prefilter.py` are now easy to
unit test in isolation (construct a small `do_data` dict + a small
`market_raw` DataFrame, assert on the returned outcome dict) without needing
the full CSVs or geospatial cache. Worth adding a `tests/` suite with
pytest if this pipeline is going to keep evolving.
