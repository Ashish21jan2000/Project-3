"""Day 2 tests - z-scores and anomaly episodes.

Run only these tests:   python -m pytest tests/test_day2_zscore.py -v
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from sentinel import anomalies, config


def toy_clean() -> pd.DataFrame:
    rows = []
    for station, values in (("Tuas", [10.0, 12.0, 14.0, 100.0]), ("Changi", [1.0, 1.0, 4.0, 2.0])):
        for step, value in enumerate(values):
            row = {"timestamp": pd.Timestamp("2026-11-01") + pd.Timedelta(days=step * 4), "station": station}
            row.update({column: value for column in config.GROUND_COLUMNS})
            rows.append(row)
    return pd.DataFrame(rows)


def test_compute_baseline_uses_only_the_history():
    means, stds = anomalies.compute_baseline(toy_clean(), until=pd.Timestamp("2026-11-11"))
    assert means.loc["Tuas", "rain_mm"] == 12.0, "the reading on 13 Nov is after `until` and must be ignored"
    assert stds.loc["Tuas", "rain_mm"] == pytest.approx(2.0), "sample standard deviation of 10, 12, 14"
    assert means.loc["Changi", "temp_c"] == 2.0
    assert list(means.columns) == config.GROUND_COLUMNS


def test_add_zscores_uses_the_formula():
    clean = toy_clean()
    means, stds = anomalies.compute_baseline(clean, until=pd.Timestamp("2026-11-11"))
    scored = anomalies.add_zscores(clean, means, stds)
    tuas = scored[scored["station"] == "Tuas"]
    assert tuas["z_rain_mm"].tolist() == pytest.approx([-1.0, 0.0, 1.0, 44.0]), "(100 - 12) / 2 = 44"
    assert "z_rain_mm" not in clean.columns, "work on a copy"


def test_flag_anomalies_checks_both_directions_and_names_the_reason():
    scored = pd.DataFrame({
        "z_temp_c": [0.5, -3.0, np.nan, 2.9],
        "z_humidity_pct": [0.1, 0.0, np.nan, 0.0],
        "z_pressure_hpa": [0.2, 0.1, np.nan, 0.0],
        "z_wind_kmh": [4.0, 0.0, np.nan, 0.0],
        "z_rain_mm": [5.5, 0.0, np.nan, 0.0],
    })
    flagged = anomalies.flag_anomalies(scored, threshold=3.0)
    assert flagged["is_anomaly"].tolist() == [True, True, False, False], "|z| >= 3; NaN is not an anomaly"
    assert flagged["anomaly_reason"].tolist() == ["wind_kmh,rain_mm", "temp_c", "", ""]
    assert flagged["max_abs_z"].iloc[0] == 5.5 and np.isnan(flagged["max_abs_z"].iloc[2])


def test_find_episodes_groups_neighbouring_readings():
    times = pd.to_datetime(["2026-11-02 05:00", "2026-11-02 05:10", "2026-11-02 05:30", "2026-11-02 06:10", "2026-11-02 05:20"])
    flagged = pd.DataFrame({
        "timestamp": times, "station": ["Tuas", "Tuas", "Tuas", "Tuas", "Changi"],
        "is_anomaly": [True, True, True, True, True],
        "max_abs_z": [4.0, 9.0, 3.5, 3.1, 6.0],
        "anomaly_reason": ["rain_mm", "rain_mm,wind_kmh", "wind_kmh", "pressure_hpa", "rain_mm"],
    })
    episodes = anomalies.find_episodes(flagged, max_gap_minutes=20)
    assert list(episodes.columns) == anomalies.EPISODE_COLUMNS
    assert episodes["episode_id"].tolist() == [1, 2, 3]
    first = episodes.iloc[0]
    assert (first["station"], first["start"], first["end"], first["readings"]) == ("Tuas", times[0], times[2], 3)
    assert first["max_abs_z"] == 9.0 and first["reasons"] == "rain_mm,wind_kmh"
    assert episodes["station"].tolist() == ["Tuas", "Changi", "Tuas"], "sorted by start; 06:10 is a new episode"


def test_z_scores_on_the_real_data(clean_checkpoint):
    means, stds = anomalies.compute_baseline(clean_checkpoint)
    flagged = anomalies.flag_anomalies(anomalies.add_zscores(clean_checkpoint, means, stds))
    episodes = anomalies.find_episodes(flagged)
    assert int(flagged["is_anomaly"].sum()) == 1033
    assert len(episodes) == 52
    first = episodes.iloc[0]
    assert (first["station"], first["start"]) == ("Bukit Timah", pd.Timestamp("2026-11-01 15:20"))
