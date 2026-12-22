"""Day 3 - Turn the readings into a machine-learning table for a 30-minute early warning.

For every station and every 10-minute step t we ask:
    "Will this station have an anomaly in the next 30 minutes (t+10, t+20 or t+30)?"   -> the TARGET (0 or 1)
and describe what we know AT time t (never later!)                                    -> the FEATURES

TODO (Day 3): make_target, make_features, add_upstream_feature
Provided:     FEATURE_COLUMNS, build_dataset
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import HORIZON_MINUTES, READING_COLUMNS, STATIONS, STEP_MINUTES

FEATURE_COLUMNS = [
    *READING_COLUMNS,
    "temp_change_30m", "humidity_change_30m", "pressure_change_30m", "wind_change_30m",
    "cloud_top_change_30m", "lightning_30m", "rain_60m",
    "hour_sin", "hour_cos",
    "upstream_anomaly_60m",
]


def make_target(flagged: pd.DataFrame, horizon_minutes: int = HORIZON_MINUTES) -> pd.Series:
    """True when the SAME station has an anomaly at any of the next horizon_minutes / 10 readings.

    `flagged` has one row per station every 10 minutes (the grid from Day 1) with an `is_anomaly` column.
    The result has the same index as `flagged`. The last readings of a station have no future: use False.

    Example (one station, horizon 30 min = 3 steps):
        is_anomaly  F F F F T T F F
        target      F T T T T F F F
    """
    steps = horizon_minutes // STEP_MINUTES
    ordered = flagged.sort_values(["station", "timestamp"])
    # HINT 1: shift(-k) moves every value k rows UP, so each row sees the value k steps in the future.
    #         Inside groupby("station") the shift never mixes two stations:
    #         future = ordered.groupby("station")["is_anomaly"].shift(-k, fill_value=False)
    # HINT 2: start with target = pd.Series(False, index=ordered.index)
    #         and combine k = 1 ... steps with "or":   target = target | future.astype(bool)
    # HINT 3: return target.reindex(flagged.index)      (same row order as the input)
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement make_target() in src/sentinel/features.py - follow the HINT comments, then run: python check_progress.py")


def make_features(flagged: pd.DataFrame) -> pd.DataFrame:
    """Features known at time t - one row per row of `flagged`, same index.

      the 7 READING_COLUMNS                  the readings now
      <name>_change_30m                      value now minus value 30 minutes ago (3 readings back), for
                                             temp_c, humidity_pct, pressure_hpa, wind_kmh and cloud_top_c
                                             -> columns temp_change_30m, humidity_change_30m, pressure_change_30m,
                                                wind_change_30m, cloud_top_change_30m
      lightning_30m                          lightning strikes in the last 30 minutes (this reading + 2 before)
      rain_60m                               rain in the last 60 minutes (this reading + 5 before)
      hour_sin, hour_cos                     the time of day as a circle: sin/cos(2 * pi * hour / 24)

    Compute every change and sum per station (groupby) so that two stations are never mixed.
    (upstream_anomaly_60m is added separately by add_upstream_feature.)
    """
    ordered = flagged.sort_values(["station", "timestamp"])
    by_station = ordered.groupby("station")
    changes = {"temp_c": "temp_change_30m", "humidity_pct": "humidity_change_30m", "pressure_hpa": "pressure_change_30m",
               "wind_kmh": "wind_change_30m", "cloud_top_c": "cloud_top_change_30m"}
    # HINT 1: features = ordered[READING_COLUMNS].copy()
    # HINT 2: for column, name in changes.items():
    #             features[name] = ordered[column] - by_station[column].shift(3)
    # HINT 3: rolling sums per station:
    #         features["lightning_30m"] = by_station["lightning"].transform(lambda s: s.rolling(3, min_periods=1).sum())
    #         features["rain_60m"] = by_station["rain_mm"].transform(lambda s: s.rolling(6, min_periods=1).sum())
    # HINT 4: hour = ordered["timestamp"].dt.hour + ordered["timestamp"].dt.minute / 60
    #         features["hour_sin"] = np.sin(2 * np.pi * hour / 24)      (and hour_cos with np.cos)
    # HINT 5: return features.reindex(flagged.index)
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement make_features() in src/sentinel/features.py - follow the HINT comments, then run: python check_progress.py")


def add_upstream_feature(flagged: pd.DataFrame, features: pd.DataFrame, window_minutes: int = 60) -> pd.DataFrame:
    """Add `upstream_anomaly_60m`: 1.0 when ANY station WEST of this one (earlier in STATIONS) had an
    anomaly in the last `window_minutes` (this reading and the ones before it), else 0.0.
    Tuas is the most western station, so its value is always 0.0.

    Why? Squall lines cross Singapore from west to east: when Tuas is hit, Changi is often next.
    """
    steps = window_minutes // STEP_MINUTES
    # HINT 1: a table with one column per station and one row per time step:
    #         wide = flagged.pivot(index="timestamp", columns="station", values="is_anomaly").astype(float)
    # HINT 2: anomaly in the last hour (this reading and the 5 before):
    #         recent = wide.rolling(steps, min_periods=1).max()
    # HINT 3: upstream = pd.DataFrame(0.0, index=wide.index, columns=wide.columns)
    #         for position, station in enumerate(STATIONS):
    #             west = STATIONS[:position]
    #             if west:
    #                 upstream[station] = recent[west].max(axis=1)
    # HINT 4: look up each row's (timestamp, station) in the table:
    #         values = upstream.stack()                     (a Series indexed by (timestamp, station))
    #         keys = pd.MultiIndex.from_frame(flagged[["timestamp", "station"]])
    #         result = features.copy()
    #         result["upstream_anomaly_60m"] = values.reindex(keys).to_numpy()
    #         return result
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement add_upstream_feature() in src/sentinel/features.py - follow the HINT comments, then run: python check_progress.py")


def build_dataset(flagged: pd.DataFrame) -> pd.DataFrame:
    """Provided: one table for machine learning.

    Keeps timestamp, station and is_anomaly for reference, adds FEATURE_COLUMNS and `target`, and drops
      * rows where the station is ALREADY in an anomaly (we want warnings before it starts), and
      * rows with a missing feature (e.g. during the 3-hour outage).
    """
    features = add_upstream_feature(flagged, make_features(flagged))
    dataset = flagged[["timestamp", "station", "is_anomaly"]].join(features[FEATURE_COLUMNS])
    dataset["target"] = make_target(flagged).astype(int)
    dataset = dataset[~dataset["is_anomaly"]].dropna(subset=FEATURE_COLUMNS)
    return dataset.sort_values(["timestamp", "station"]).reset_index(drop=True)
