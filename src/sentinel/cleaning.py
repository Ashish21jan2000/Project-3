"""Day 1 - Clean the readings.

The raw log contains the problems that real sensor networks have:
  * the same reading line sent twice                    -> remove_duplicates
  * impossible values: Pressure 0.0, Humidity 999 ...   -> mark_invalid_values
  * a temperature probe stuck on one value for hours    -> mark_stuck_sensor
  * readings that never arrived (packet lost, outage)   -> make_grid makes every gap visible
  * station and satellite readings on separate lines    -> make_grid puts them in one row

TODO (Day 1): remove_duplicates, mark_invalid_values, mark_stuck_sensor, make_grid
Provided:     fill_short_gaps, clean_readings
"""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from .config import GAP_FILL_LIMIT, GROUND_COLUMNS, READING_COLUMNS, STATIONS, STEP_MINUTES, STUCK_MIN_READINGS, VALID_RANGES

logger = logging.getLogger(__name__)


def remove_duplicates(readings: pd.DataFrame) -> pd.DataFrame:
    """Keep only the FIRST copy of every (timestamp, station, source) reading."""
    # HINT: readings.drop_duplicates(subset=["timestamp", "station", "source"], keep="first").reset_index(drop=True)
    return readings.drop_duplicates(subset=["timestamp", "station", "source"], keep="first").reset_index(drop=True)


def mark_invalid_values(readings: pd.DataFrame) -> pd.DataFrame:
    """Replace values outside VALID_RANGES with NaN (pandas' marker for "missing").

    Pressure 0.0 hPa, Humidity 999 % and Temp -99.9 C are sensor errors, not weather.
    Work on a copy - do not change the DataFrame you were given. Values that are already NaN stay NaN.
    """
    # HINT 1: cleaned = readings.copy()
    # HINT 2: for column, (low, high) in VALID_RANGES.items():
    #             outside = (cleaned[column] < low) | (cleaned[column] > high)
    #             cleaned.loc[outside, column] = np.nan
    # HINT 3: return cleaned
    # YOUR CODE HERE
    cleaned = readings.copy()
    for column, (low, high) in VALID_RANGES.items():
        outside = (cleaned[column] < low) | (cleaned[column] > high)
        cleaned.loc[outside, column] = np.nan
    return cleaned

def mark_stuck_sensor(readings: pd.DataFrame, column: str = "temp_c", min_run: int = STUCK_MIN_READINGS) -> pd.DataFrame:
    """Replace values with NaN where a sensor repeats EXACTLY the same value `min_run` or more times in a row.

    Real temperatures change a little every 10 minutes; a probe that is stuck does not.
    Check each station separately, in time order, using only the rows that have a value in `column`.

    Example with min_run=3:  26.1, 26.4, 26.4, 26.4, 26.2  ->  26.1, NaN, NaN, NaN, 26.2
    """
    # HINT 1: cleaned = readings.copy()
    #         rows = cleaned[cleaned[column].notna()].sort_values("timestamp")
    # HINT 2: for station, group in rows.groupby("station"):
    #             values = group[column]
    #             new_run = values.ne(values.shift())          # True where the value changes
    #             run_id = new_run.cumsum()                    # 1, 2, 2, 2, ... one number per run
    #             run_length = values.groupby(run_id).transform("size")
    #             stuck_index = group.index[run_length >= min_run]
    #             cleaned.loc[stuck_index, column] = np.nan
    # HINT 3: return cleaned
    cleaned = readings.copy()
    rows = cleaned[cleaned[column].notna()].sort_values("timestamp")
    for station, group in rows.groupby("station"):
        values = group[column]
        new_run = values.ne(values.shift())
        run_id = new_run.cumsum()
        run_length = values.groupby(run_id).transform("size")
        stuck_index = group.index[run_length >= min_run]
        cleaned.loc[stuck_index, column] = np.nan
    return cleaned

def make_grid(readings: pd.DataFrame) -> pd.DataFrame:
    """One row per station for EVERY 10-minute step from the first to the last timestamp.

    1. Combine the station line (Temp ... Rain) and the satellite line (Cloud top, Lightning) of the same
       timestamp and station into ONE row.
    2. Add the rows that are missing completely (packet lost, station offline) - their values are NaN.
    3. Add a True/False column `missing_reading`: True when none of the GROUND_COLUMNS has a value.

    Return the columns: timestamp, station, the 7 READING_COLUMNS, missing_reading - sorted by station and timestamp.
    """
    # HINT 1: groupby(...).first() keeps the first non-missing value of every column, so the station line and
    #         the satellite line become one row:
    #         combined = readings.groupby(["timestamp", "station"])[READING_COLUMNS].first()
    # HINT 2: every (timestamp, station) pair that SHOULD exist:
    #         steps = pd.date_range(readings["timestamp"].min(), readings["timestamp"].max(), freq=f"{STEP_MINUTES}min")
    #         full_index = pd.MultiIndex.from_product([steps, STATIONS], names=["timestamp", "station"])
    # HINT 3: grid = combined.reindex(full_index).reset_index()     (reindex adds the missing rows as NaN)
    # HINT 4: grid["missing_reading"] = grid[GROUND_COLUMNS].isna().all(axis=1)
    #         return grid.sort_values(["station", "timestamp"]).reset_index(drop=True)
    combined = readings.groupby(["timestamp", "station"])[READING_COLUMNS].first()
    steps = pd.date_range(readings["timestamp"].min(), readings["timestamp"].max(), freq=f"{STEP_MINUTES}min")
    full_index = pd.MultiIndex.from_product([steps, STATIONS], names=["timestamp", "station"])
    grid = combined.reindex(full_index).reset_index()
    grid["missing_reading"] = grid[GROUND_COLUMNS].isna().all(axis=1)
    return grid.sort_values(["station", "timestamp"]).reset_index(drop=True)

def fill_short_gaps(grid: pd.DataFrame, limit: int = GAP_FILL_LIMIT) -> pd.DataFrame:
    """Provided: fill gaps of at most `limit` readings by drawing a straight line between the neighbours.
    Longer gaps (e.g. a 3-hour outage) stay completely empty - we never invent hours of data."""

    def fill(series: pd.Series) -> pd.Series:
        missing = series.isna()
        run_length = missing.groupby(missing.ne(missing.shift()).cumsum()).transform("size")
        short_gap = missing & (run_length <= limit)
        return series.where(~short_gap, series.interpolate(limit_area="inside"))

    filled = grid.sort_values(["station", "timestamp"]).copy()
    filled[READING_COLUMNS] = filled.groupby("station")[READING_COLUMNS].transform(fill)
    return filled.reset_index(drop=True)


def clean_readings(readings: pd.DataFrame) -> pd.DataFrame:
    """Provided: run every cleaning step in the right order and log what happened.
    The counts are also stored in clean.attrs["cleaning"] for the report."""
    no_duplicates = remove_duplicates(readings)
    valid = mark_invalid_values(no_duplicates)
    unstuck = mark_stuck_sensor(valid)
    grid = make_grid(unstuck)
    clean = fill_short_gaps(grid)
    counts = {
        "duplicates": len(readings) - len(no_duplicates),
        "impossible": int(valid[READING_COLUMNS].isna().sum().sum() - no_duplicates[READING_COLUMNS].isna().sum().sum()),
        "stuck": int(unstuck["temp_c"].isna().sum() - valid["temp_c"].isna().sum()),
        "missing": int(grid["missing_reading"].sum()),
        "still_missing": int(clean[GROUND_COLUMNS].isna().all(axis=1).sum()),
    }
    logger.info("removed %d duplicate reading lines", counts["duplicates"])
    logger.warning("replaced %d impossible values with NaN", counts["impossible"])
    logger.warning("replaced %d stuck temperature readings with NaN", counts["stuck"])
    logger.warning("%d station readings never arrived; %d filled from their neighbours, %d left empty",
                   counts["missing"], counts["missing"] - counts["still_missing"], counts["still_missing"])
    logger.info("clean table has %d rows (%d stations x %d time steps)", len(clean), clean["station"].nunique(), clean["timestamp"].nunique())
    clean.attrs["cleaning"] = counts
    return clean
