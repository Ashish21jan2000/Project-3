"""Paths, stations and settings shared by the notebooks, the tests and the pipeline.

Provided for you - there are no TODOs in this file.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

# This file lives in <project>/src/sentinel/, so parents[2] is the project folder.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_LOG_FILE = DATA_DIR / "raw" / "sg_sensor_logs.txt"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
OUTPUT_DIR = PROJECT_ROOT / "outputs"
LOG_DIR = PROJECT_ROOT / "logs"
ENV_FILE = PROJECT_ROOT / ".env"

# Monitoring stations from WEST to EAST. The order matters: storms often cross Singapore from the west.
STATIONS = ["Tuas", "Jurong West", "Bukit Timah", "Ang Mo Kio", "Paya Lebar", "Changi"]
STATION_COORDS = {
    "Tuas": (1.32, 103.64),
    "Jurong West": (1.34, 103.71),
    "Bukit Timah": (1.33, 103.80),
    "Ang Mo Kio": (1.37, 103.85),
    "Paya Lebar": (1.36, 103.91),
    "Changi": (1.36, 103.99),
    "Singapore": (1.35, 103.82),  # used for lines that are not about one station
}

# Name in the log text -> column name in our tables.
READING_NAMES = {
    "Temp": "temp_c",
    "Humidity": "humidity_pct",
    "Pressure": "pressure_hpa",
    "Wind": "wind_kmh",
    "Rain": "rain_mm",
    "Cloud top": "cloud_top_c",
    "Lightning": "lightning",
}
READING_COLUMNS = list(READING_NAMES.values())
GROUND_COLUMNS = ["temp_c", "humidity_pct", "pressure_hpa", "wind_kmh", "rain_mm"]  # what people on the ground feel
SATELLITE_COLUMNS = ["cloud_top_c", "lightning"]                                   # the clues from space

# Anything outside these ranges is a sensor error, not weather.
VALID_RANGES = {
    "temp_c": (15, 40),
    "humidity_pct": (30, 100),
    "pressure_hpa": (980, 1040),
    "wind_kmh": (0, 150),
    "rain_mm": (0, 100),
    "cloud_top_c": (-90, 40),
    "lightning": (0, 500),
}

STEP_MINUTES = 10           # one reading every 10 minutes
STUCK_MIN_READINGS = 12     # the same temperature 12 times in a row (2 hours) = stuck probe
GAP_FILL_LIMIT = 2          # fill at most 2 missing readings (20 minutes) in a row

TRAIN_END = pd.Timestamp("2026-11-11 00:00")  # 1-10 Nov = history (training); 11-14 Nov = test
Z_THRESHOLD = 3.0           # |z| >= 3 is an anomaly
HORIZON_MINUTES = 30        # warn this many minutes ahead
ALERT_THRESHOLD = 0.3       # early warning when P(anomaly within 30 min) >= this (chosen on validation days, Day 3)
ALERT_COOLDOWN_MINUTES = 60 # never repeat the same alert for the same station within an hour
MAX_LIVE_ALERTS = 3         # live mode: send at most this many real messages per run


def load_checkpoint(name: str) -> pd.DataFrame:
    """Load a reference result from data/checkpoints/ (used when an earlier day is not finished yet).

    name: "day1_clean_readings", "day2_flagged_readings" or "day3_replay"
    """
    frame = pd.read_csv(CHECKPOINT_DIR / f"{name}.csv", parse_dates=["timestamp"])
    for column in ("anomaly_reason", "signals"):
        if column in frame.columns:
            frame[column] = frame[column].fillna("")
    return frame
