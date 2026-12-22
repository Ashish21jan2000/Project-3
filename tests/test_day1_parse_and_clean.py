"""Day 1 tests - parse the log file and clean the readings.

Run only these tests:   python -m pytest tests/test_day1_parse_and_clean.py -v
"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from sentinel import cleaning, config, log_parser

READING_LINE = ("000001 01/11/2026 00:00:00  INFO : source_file recorded Temp: 26.7 C, Humidity: 90 %, Pressure: 1010.2 hPa, "
                "Wind: 7.5 km/h, Rain: 0.0 mm. Loc : Tuas, Lat: 1.32 deg N Log : 103.64 deg E")
SATELLITE_LINE = ("000002 01/11/2026 00:00:00  INFO : gsat_data_file recorded Cloud top: -45.2 C, Lightning: 8 strikes. "
                  "Loc : Tuas, Lat: 1.32 deg N Log : 103.64 deg E")
ALARM_LINE = ("019755 12/11/2026 05:40:15  CRITICAL : source_file observed critical wind gust 62 km/h with heavy rain in the "
              "west zone of Singapore. Loc : Jurong West, Lat: 1.34 deg N Log : 103.71 deg E")


def test_parse_line_splits_a_reading_line():
    record = log_parser.parse_line(READING_LINE)
    assert record["seq"] == 1
    assert record["timestamp"] == datetime(2026, 11, 1, 0, 0, 0), "date is day/month/year"
    assert (record["level"], record["source"], record["location"]) == ("INFO", "source_file", "Tuas")
    assert record["message"].startswith("recorded Temp: 26.7 C") and record["message"].endswith("Rain: 0.0 mm")
    assert (record["lat"], record["lon"]) == (1.32, 103.64)


def test_parse_line_splits_an_alarm_line():
    record = log_parser.parse_line(ALARM_LINE)
    assert record["timestamp"] == datetime(2026, 11, 12, 5, 40, 15)
    assert (record["level"], record["location"]) == ("CRITICAL", "Jurong West"), "place names can contain spaces"
    assert record["message"] == "observed critical wind gust 62 km/h with heavy rain in the west zone of Singapore"


def test_parse_line_returns_none_for_other_text():
    for text in ("", "hello", "000001 01/11/2026 00:00:00  INFO : source_file recorded Rain: 0.0 mm"):
        assert log_parser.parse_line(text) is None


def test_load_log_reads_every_line():
    log = log_parser.load_log(config.RAW_LOG_FILE)
    assert list(log.columns) == log_parser.LOG_COLUMNS
    assert len(log) == 24747
    assert log["level"].value_counts().to_dict() == {"INFO": 24155, "WARNING": 385, "CRITICAL": 115, "ERROR": 92}
    assert pd.api.types.is_datetime64_any_dtype(log["timestamp"])


def test_extract_readings_turns_text_into_numbers():
    log = pd.DataFrame([log_parser.parse_line(line) for line in (READING_LINE, SATELLITE_LINE, ALARM_LINE)])
    readings = log_parser.extract_readings(log)
    assert list(readings.columns) == ["timestamp", "station", "source", *config.READING_COLUMNS]
    assert len(readings) == 2, "only INFO lines that start with 'recorded' are readings"
    station_row, satellite_row = readings.iloc[0], readings.iloc[1]
    assert (station_row["temp_c"], station_row["humidity_pct"], station_row["pressure_hpa"]) == (26.7, 90.0, 1010.2)
    assert (station_row["wind_kmh"], station_row["rain_mm"]) == (7.5, 0.0)
    assert np.isnan(station_row["cloud_top_c"]), "values that are not in the line are NaN"
    assert (satellite_row["cloud_top_c"], satellite_row["lightning"]) == (-45.2, 8.0), "negative numbers too"


def test_extract_readings_on_the_real_file():
    readings = log_parser.extract_readings(log_parser.load_log(config.RAW_LOG_FILE))
    assert len(readings) == 24051
    assert set(readings["source"]) == {"source_file", "gsat_data_file"}
    assert set(readings["station"]) == set(config.STATIONS)


def toy_readings() -> pd.DataFrame:
    return pd.DataFrame({
        "timestamp": pd.to_datetime(["2026-11-01 00:00", "2026-11-01 00:00", "2026-11-01 00:10", "2026-11-01 00:00"]),
        "station": ["Tuas", "Tuas", "Tuas", "Tuas"],
        "source": ["source_file", "source_file", "source_file", "gsat_data_file"],
        **{column: [np.nan] * 4 for column in config.READING_COLUMNS},
    })


def test_remove_duplicates_keeps_the_first_copy():
    readings = toy_readings()
    readings["temp_c"] = [26.0, 26.0, 26.1, np.nan]
    result = cleaning.remove_duplicates(readings)
    assert len(result) == 3
    assert result["source"].tolist().count("source_file") == 2


def test_mark_invalid_values_replaces_impossible_values():
    readings = toy_readings().iloc[:3].copy()
    readings["pressure_hpa"] = [1009.5, 0.0, 1010.0]
    readings["humidity_pct"] = [85.0, 999.0, 100.0]
    readings["temp_c"] = [-99.9, 27.0, 40.0]
    cleaned = cleaning.mark_invalid_values(readings)
    assert cleaned["pressure_hpa"].isna().tolist() == [False, True, False]
    assert cleaned["humidity_pct"].isna().tolist() == [False, True, False], "100 % is still valid"
    assert cleaned["temp_c"].isna().tolist() == [True, False, False], "the limits themselves are valid"
    assert readings.loc[1, "pressure_hpa"] == 0.0, "do not change the DataFrame you were given"


def test_mark_stuck_sensor_finds_long_runs_of_the_same_value():
    times = pd.date_range("2026-11-01", periods=6, freq="10min")
    readings = pd.DataFrame({
        "timestamp": list(times) * 2,
        "station": ["Changi"] * 6 + ["Tuas"] * 6,
        "temp_c": [26.1, 26.4, 26.4, 26.4, 26.2, 26.3] + [25.0, 25.0, 25.1, 25.0, 25.0, 25.2],
    })
    result = cleaning.mark_stuck_sensor(readings, column="temp_c", min_run=3)
    assert result["temp_c"].isna().tolist()[:6] == [False, True, True, True, False, False]
    assert not result["temp_c"].iloc[6:].isna().any(), "two short runs are not a stuck sensor"


def test_make_grid_combines_sources_and_shows_missing_readings():
    readings = pd.DataFrame({
        "timestamp": pd.to_datetime(["2026-11-01 00:00", "2026-11-01 00:00", "2026-11-01 00:20"]),
        "station": ["Tuas", "Tuas", "Tuas"],
        "source": ["source_file", "gsat_data_file", "source_file"],
        **{column: [np.nan] * 3 for column in config.READING_COLUMNS},
    })
    readings.loc[0, config.GROUND_COLUMNS] = [26.0, 90.0, 1010.0, 5.0, 0.0]
    readings.loc[1, ["cloud_top_c", "lightning"]] = [10.0, 0.0]
    readings.loc[2, config.GROUND_COLUMNS] = [25.8, 91.0, 1010.1, 4.0, 0.0]
    grid = cleaning.make_grid(readings)
    assert len(grid) == 3 * len(config.STATIONS), "3 time steps x 6 stations"
    assert list(grid.columns) == ["timestamp", "station", *config.READING_COLUMNS, "missing_reading"]
    tuas = grid[grid["station"] == "Tuas"].set_index("timestamp")
    first = tuas.loc[pd.Timestamp("2026-11-01 00:00")]
    assert (first["temp_c"], first["cloud_top_c"]) == (26.0, 10.0), "one row per time and station"
    assert tuas["missing_reading"].tolist() == [False, True, False], "00:10 never arrived"
    assert grid[grid["station"] == "Changi"]["missing_reading"].all()


def test_clean_readings_on_the_real_file():
    clean = cleaning.clean_readings(log_parser.extract_readings(log_parser.load_log(config.RAW_LOG_FILE)))
    assert len(clean) == 12096, "6 stations x 14 days x 144 readings per day"
    assert clean.attrs["cleaning"] == {"duplicates": 15, "impossible": 15, "stuck": 62, "missing": 66, "still_missing": 18}
    for column, (low, high) in config.VALID_RANGES.items():
        assert clean[column].dropna().between(low, high).all(), f"{column} still has impossible values"
