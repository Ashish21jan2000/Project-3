"""Shared pieces: paths, the answer key, and the scoring helpers. The regex parser is used ONLY as answer key."""
import logging
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ["TEMP"]) / "track_b_options"  # new results are written here
WORK.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT / "src"))
from sentinel import cleaning, log_parser  # noqa: E402
from sentinel.config import *  # noqa: E402,F401,F403
from sentinel.config import RAW_LOG_FILE, READING_COLUMNS, READING_NAMES, load_checkpoint  # noqa: E402

LINE_COLUMNS = ["seq", "timestamp", "level", "source", "message", "location", "lat", "lon"]
UNITS = {"Temp": "C", "Humidity": "%", "Pressure": "hPa", "Wind": "km/h", "Rain": "mm", "Cloud top": "C", "Lightning": "strikes"}
EXPECTED = {"source_file": {"temp_c", "humidity_pct", "pressure_hpa", "wind_kmh", "rain_mm"},
            "gsat_data_file": {"cloud_top_c", "lightning"}}


def raw_lines():
    return RAW_LOG_FILE.read_text(encoding="utf-8").splitlines()


def record(**fields):
    """One output row. status: ok | flagged (kept, needs a look) | rejected (kept in a separate table)."""
    row = dict.fromkeys(LINE_COLUMNS + READING_COLUMNS)
    row.update(message_type=None, status="ok", issue="")
    row.update(fields)
    return row


def reject(reason):
    return record(status="rejected", issue=reason)


def to_table(rows):
    frame = pd.DataFrame(rows)
    frame["timestamp"] = pd.to_datetime(frame["timestamp"])
    for column in READING_COLUMNS + ["lat", "lon"]:
        frame[column] = pd.to_numeric(frame[column])
    return frame


def answer_key(lines):
    """Line-level key from the existing regex parser (one row per line, NaN where it finds nothing)."""
    rows = []
    for line in lines:
        try:
            parsed = log_parser.parse_line(line)
        except ValueError:  # load_log() would stop here: one impossible date crashes the whole run
            rows.append(reject("regex parser CRASHED"))
            continue
        rows.append(record(**parsed) if parsed else reject("regex: no match"))
    frame = to_table(rows)
    mask = frame["level"].eq("INFO") & frame["message"].str.startswith("recorded", na=False)
    for name, column in READING_NAMES.items():
        frame.loc[mask, column] = frame.loc[mask, "message"].str.extract(name + r": (-?\d+(?:\.\d+)?)", expand=False).astype(float)
    return frame


def cell_equal(a, b):
    if pd.api.types.is_float_dtype(a) and pd.api.types.is_float_dtype(b):
        return pd.Series(np.isclose(a, b, rtol=0, atol=1e-9, equal_nan=True), index=a.index)
    return a.eq(b) | (a.isna() & b.isna())


def compare(table, key, columns=LINE_COLUMNS + READING_COLUMNS):
    return pd.DataFrame({c: cell_equal(table[c].reset_index(drop=True), key[c].reset_index(drop=True)) for c in columns})


def clean_grid(table):
    """Feed a prototype's rows through the project's own Day 1 cleaning, unchanged."""
    logging.disable(logging.CRITICAL)
    readings = table[table[READING_COLUMNS].notna().any(axis=1)].rename(columns={"location": "station"})
    return cleaning.clean_readings(readings[["timestamp", "station", "source", *READING_COLUMNS]].reset_index(drop=True))
