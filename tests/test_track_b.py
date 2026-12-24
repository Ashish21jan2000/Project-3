from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.track_b.build import validate_stations
from scripts.track_b.parser import LINE_COLUMNS, parse_line, parse_lines
from sentinel.config import READING_COLUMNS


def sample_line() -> str:
    return (
        "000001 01/11/2026 00:00:00  INFO : source_file recorded "
        "Temp: 26.7 C, Humidity: 91 %, Pressure: 1010.1 hPa, "
        "Wind: 4.2 km/h, Rain: 0.0 mm. Loc : Tuas, "
        "Lat: 1.32 deg N Log : 103.64 deg E"
    )


def test_reordered_reading_and_location_fields_parse():
    line = sample_line()
    before, after = line.split(" recorded ", 1)
    body, tail = after.rsplit(". Loc : ", 1)
    readings = body.split(", ")
    location, coordinates = tail.split(", ", 1)
    lat, lon = coordinates.split(" Log : ", 1)
    reordered_tail = f"{lat} Log : {lon}, Loc : {location}"
    parsed = parse_line(
        f"{before} recorded {', '.join(reversed(readings))}. {reordered_tail}"
    )

    assert parsed["status"] == "ok"
    assert parsed["location"] == "Tuas"
    assert parsed["lat"] == pytest.approx(1.32)
    assert parsed["lon"] == pytest.approx(103.64)
    assert parsed["temp_c"] == pytest.approx(26.7)
    assert parsed["humidity_pct"] == pytest.approx(91)
    assert parsed["pressure_hpa"] == pytest.approx(1010.1)
    assert parsed["wind_kmh"] == pytest.approx(4.2)
    assert parsed["rain_mm"] == pytest.approx(0)


def test_missing_reading_is_kept_and_flagged():
    line = sample_line().replace("Humidity: 91 %, ", "")
    parsed = parse_line(line)

    assert parsed["status"] == "flagged"
    assert "missing reading 'humidity_pct'" in parsed["issue"]
    assert parsed["humidity_pct"] is None
    assert parsed["temp_c"] == pytest.approx(26.7)


@pytest.mark.parametrize(
    "line",
    [
        "not a sensor log line",
        sample_line().replace("Temp: 26.7", "Temp: n/a"),
        sample_line()[:75],
    ],
)
def test_malformed_line_is_rejected_not_dropped(line):
    parsed = parse_line(line, line_number=19)

    assert parsed["status"] == "rejected"
    assert parsed["line_number"] == 19
    assert parsed["raw_line"] == line
    assert parsed["issue"]


def test_impossible_date_is_rejected_without_crashing():
    parsed = parse_line(sample_line().replace("01/11/2026", "32/13/2026"))

    assert parsed["status"] == "rejected"
    assert "invalid date or time" in parsed["issue"]


def test_unknown_station_fails_before_grid_can_drop_it():
    parsed = pd.DataFrame(
        parse_lines([sample_line().replace("Tuas", "Woodlands")]),
        columns=LINE_COLUMNS,
    )

    with pytest.raises(ValueError, match="Unknown station.*Woodlands"):
        validate_stations(parsed)


def test_known_catalog_covers_every_real_log_line():
    known = set(
        pd.read_csv(ROOT / "scripts" / "track_b" / "known_types.csv")[
            "message_type"
        ]
    )
    lines = (ROOT / "data" / "raw" / "sg_sensor_logs.txt").read_text(
        encoding="utf-8"
    ).splitlines()
    parsed = parse_lines(lines, known)

    assert len(parsed) == 24747
    assert all(row["status"] == "ok" for row in parsed)
    assert set(READING_COLUMNS).issubset(parsed[0])

