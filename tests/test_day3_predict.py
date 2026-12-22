"""Day 3 tests - features, target and the Random Forest early-warning model.

Run only these tests:   python -m pytest tests/test_day3_predict.py -v
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier

from sentinel import config, features, model


def one_station(values: dict, station: str = "Tuas") -> pd.DataFrame:
    steps = len(next(iter(values.values())))
    frame = pd.DataFrame({"timestamp": pd.date_range("2026-11-01 12:00", periods=steps, freq="10min"), "station": station})
    for column in config.READING_COLUMNS:
        frame[column] = values.get(column, [0.0] * steps)
    frame["is_anomaly"] = values.get("is_anomaly", [False] * steps)
    return frame


def test_make_target_looks_30_minutes_ahead():
    flagged = one_station({"is_anomaly": [False, False, False, False, True, True, False, False]})
    target = features.make_target(flagged)
    assert target.tolist() == [False, True, True, True, True, False, False, False]


def test_make_target_never_mixes_stations():
    first = one_station({"is_anomaly": [False, False, False]}, "Tuas")
    second = one_station({"is_anomaly": [True, False, False]}, "Changi")
    target = features.make_target(pd.concat([first, second], ignore_index=True))
    assert target.tolist() == [False] * 6, "Tuas must not see Changi's anomaly"


def test_make_features_changes_sums_and_time():
    flagged = one_station({
        "temp_c": [30.0, 30.5, 31.0, 31.5, 28.0],
        "cloud_top_c": [10.0, 0.0, -20.0, -40.0, -60.0],
        "lightning": [0.0, 1.0, 2.0, 3.0, 4.0],
        "rain_mm": [1.0, 0.0, 0.0, 2.0, 3.0],
    })
    result = features.make_features(flagged)
    assert np.isnan(result["temp_change_30m"].iloc[2]), "no reading 30 minutes before the third row"
    assert result["temp_change_30m"].iloc[3] == pytest.approx(1.5)
    assert result["cloud_top_change_30m"].iloc[4] == pytest.approx(-60.0)
    assert result["lightning_30m"].tolist() == [0.0, 1.0, 3.0, 6.0, 9.0]
    assert result["rain_60m"].iloc[4] == pytest.approx(6.0)
    assert result["hour_sin"].iloc[0] == pytest.approx(0.0, abs=1e-9) and result["hour_cos"].iloc[0] == pytest.approx(-1.0)


def test_make_features_uses_only_the_past():
    values = {"temp_c": [30.0, 30.5, 31.0, 31.5, 28.0, 27.0], "lightning": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0]}
    before = features.make_features(one_station(values))
    values["temp_c"][-1], values["lightning"][-1] = 99.0, 99.0
    after = features.make_features(one_station(values))
    pd.testing.assert_frame_equal(before.iloc[:-1], after.iloc[:-1], obj="changing the LAST reading changed earlier features")


def test_add_upstream_feature_looks_west_in_the_last_hour():
    times = pd.date_range("2026-11-02 05:00", periods=10, freq="10min")
    flagged = pd.DataFrame([{"timestamp": time, "station": station, "is_anomaly": station == "Tuas" and step == 2}
                            for step, time in enumerate(times) for station in config.STATIONS])
    result = features.add_upstream_feature(flagged, pd.DataFrame(index=flagged.index))
    upstream = flagged.assign(value=result["upstream_anomaly_60m"]).pivot(index="timestamp", columns="station", values="value")
    assert upstream["Tuas"].eq(0.0).all(), "nothing is west of Tuas"
    assert upstream["Changi"].tolist() == [0, 0, 1, 1, 1, 1, 1, 1, 0, 0], "Tuas at 05:20 counts until 06:10"
    assert upstream["Jurong West"].tolist() == upstream["Changi"].tolist()


def test_time_split_never_shuffles():
    dataset = pd.DataFrame({"timestamp": pd.to_datetime(["2026-11-10 23:50", "2026-11-11 00:00", "2026-11-12 08:00"])})
    train, test = model.time_split(dataset)
    assert train["timestamp"].max() < config.TRAIN_END <= test["timestamp"].min()
    assert (len(train), len(test)) == (1, 2)


def test_train_random_forest_settings():
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=200), "b": rng.normal(size=200)})
    y = (X["a"] > 1).astype(int)
    forest = model.train_random_forest(X, y)
    assert isinstance(forest, RandomForestClassifier)
    assert (forest.n_estimators, forest.min_samples_leaf, forest.class_weight) == (300, 3, "balanced")
    assert forest.predict_proba(pd.DataFrame({"a": [3.0, -3.0], "b": [0.0, 0.0]}))[:, 1].round().tolist() == [1.0, 0.0]


def test_evaluate_counts_and_scores():
    result = model.evaluate([1, 1, 0, 0, 0], [0.9, 0.2, 0.6, 0.1, 0.05], threshold=0.5)
    assert (result["tp"], result["fp"], result["fn"], result["tn"], result["warnings"]) == (1, 1, 1, 2, 2)
    assert result["precision"] == pytest.approx(0.5) and result["recall"] == pytest.approx(0.5)
    assert result["f1"] == pytest.approx(0.5)
    assert result["roc_auc"] == pytest.approx(5 / 6)
    assert set(result) >= {"average_precision"}


def test_early_warning_model_on_the_real_data(flagged_checkpoint):
    dataset = features.build_dataset(flagged_checkpoint)
    train, test = model.time_split(dataset)
    assert (len(dataset), len(train), len(test)) == (10820, 8144, 2676)
    assert (int(train["target"].sum()), int(test["target"].sum())) == (102, 54)
    forest = model.train_random_forest(train[features.FEATURE_COLUMNS], train["target"])
    scores = model.evaluate(test["target"], forest.predict_proba(test[features.FEATURE_COLUMNS])[:, 1])
    assert scores["roc_auc"] > 0.95, "the satellite clues should make the storms easy to rank"
    assert scores["recall"] > 0.8
