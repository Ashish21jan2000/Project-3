"""Build the Track B line, cleaned-grid, and rejected-line tables."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from scripts.track_b.parser import LINE_COLUMNS, NUMERIC_COLUMNS, parse_lines
from sentinel import cleaning
from sentinel.config import (
    CHECKPOINT_DIR,
    OUTPUT_DIR,
    RAW_LOG_FILE,
    READING_COLUMNS,
    STATIONS,
)


def validate_stations(parsed: pd.DataFrame) -> None:
    """Fail before cleaning can silently drop a station unknown to config.STATIONS."""
    unknown_stations = sorted(
        set(parsed.loc[parsed["location"].notna(), "location"]) - set(STATIONS)
    )
    if unknown_stations:
        examples = parsed[parsed["location"].isin(unknown_stations)][
            ["line_number", "location"]
        ].head(5)
        details = ", ".join(
            f"line {row.line_number}: {row.location}" for row in examples.itertuples()
        )
        raise ValueError(
            f"Unknown station(s) {unknown_stations!r}; configured stations are "
            f"{STATIONS!r}. {details}"
        )


def build_tables(raw_path: Path = RAW_LOG_FILE) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Parse the source log, reject unsupported stations, then apply Day 1 cleaning."""
    lines = raw_path.read_text(encoding="utf-8").splitlines()
    known_types_path = Path(__file__).with_name("known_types.csv")
    known_types = set(pd.read_csv(known_types_path)["message_type"])
    parsed = pd.DataFrame(parse_lines(lines, known_types), columns=LINE_COLUMNS)
    validate_stations(parsed)

    for column in NUMERIC_COLUMNS:
        parsed[column] = pd.to_numeric(parsed[column], errors="coerce")
    rejected = parsed.loc[parsed["status"].eq("rejected"), [
        "line_number",
        "raw_line",
        "issue",
    ]].rename(columns={"issue": "reason"})

    readings = parsed.loc[
        parsed[READING_COLUMNS].notna().any(axis=1)
        & parsed["location"].notna()
        & parsed["timestamp"].notna(),
        ["timestamp", "location", "source", *READING_COLUMNS],
    ].rename(columns={"location": "station"})
    readings = readings.reset_index(drop=True)
    clean = cleaning.clean_readings(readings)
    before_fill = cleaning.mark_stuck_sensor(
        cleaning.mark_invalid_values(cleaning.remove_duplicates(readings))
    )
    before_fill_grid = cleaning.make_grid(before_fill)
    clean["was_filled"] = (
        before_fill_grid[READING_COLUMNS].isna().to_numpy()
        & clean[READING_COLUMNS].notna().to_numpy()
    ).any(axis=1)

    if len(parsed) != len(lines):
        raise RuntimeError(
            f"Parser returned {len(parsed)} rows for {len(lines)} non-empty input lines"
        )
    return parsed, clean, rejected.reset_index(drop=True)


def main() -> int:
    try:
        log_lines, readings_grid, rejected = build_tables()
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Track B build failed: {error}", file=sys.stderr)
        return 1

    checkpoint = pd.read_csv(
        CHECKPOINT_DIR / "day1_clean_readings.csv", parse_dates=["timestamp"]
    )
    keys = ["timestamp", "station"]
    columns = [
        "timestamp",
        "station",
        *READING_COLUMNS,
        "missing_reading",
    ]
    actual = readings_grid.sort_values(keys).reset_index(drop=True)[columns]
    expected = checkpoint.sort_values(keys).reset_index(drop=True)[columns]
    if len(actual) != 12096 or len(expected) != len(actual):
        print(
            f"Track B build failed: expected 12,096 rows; got {len(actual)}",
            file=sys.stderr,
        )
        return 1
    equal = actual[["station", "missing_reading"]].eq(
        expected[["station", "missing_reading"]]
    )
    for column in READING_COLUMNS:
        equal[column] = np.isclose(
            actual[column].to_numpy(dtype=float),
            expected[column].to_numpy(dtype=float),
            rtol=0,
            atol=1e-9,
            equal_nan=True,
        )
    mismatch = int((~equal).sum().sum())
    if mismatch:
        print(
            f"Track B build failed: {mismatch} Day 1 checkpoint cells differ",
            file=sys.stderr,
        )
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    log_lines.to_csv(OUTPUT_DIR / "track_b_log_lines.csv", index=False)
    readings_grid.to_csv(OUTPUT_DIR / "track_b_readings_grid.csv", index=False)
    rejected.to_csv(OUTPUT_DIR / "track_b_rejected_lines.csv", index=False)

    print(f"PASS: {len(log_lines):,} input lines; {len(readings_grid):,} grid rows")
    print("PASS: all Day 1 checkpoint columns match within 1e-9")
    print(f"PASS: {len(rejected)} rejected lines; {int(readings_grid.was_filled.sum())} rows marked was_filled")
    print(f"Wrote outputs/track_b_log_lines.csv")
    print(f"Wrote outputs/track_b_readings_grid.csv")
    print(f"Wrote outputs/track_b_rejected_lines.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
