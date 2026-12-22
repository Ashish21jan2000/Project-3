"""Write log lines in the SAME simple format as the sensor log. Provided for you - no TODOs.

    000001 22/12/2026 20:28:05  INFO : pipeline loaded 24701 log lines. Loc : Singapore, Lat: 1.35 deg N Log : 103.82 deg E
    <seq>  <date>     <time>    LEVEL : <source> <message>.            Loc : <place>,   Lat: ... deg N Log : ... deg E

* format_line()       builds one line (also used for the alert log).
* setup_logging()     sends every message of the sentinel package to logs/sentinel_pipeline_log.txt in this format.
  Pass a station with  logger.info("...", extra={"station": "Changi"})  to fill in Loc, Lat and Log.
"""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from .config import STATION_COORDS

ROOT_LOGGER = "sentinel"


def format_line(seq: int, when: datetime, level: str, source: str, message: str, station: str = "Singapore") -> str:
    """One log line, e.g. 000007 12/11/2026 05:50:00  WARNING : alert_service ... Loc : Changi, Lat: 1.36 deg N Log : 103.99 deg E"""
    lat, lon = STATION_COORDS.get(station, STATION_COORDS["Singapore"])
    message = message.rstrip(". ")
    return (f"{seq:06d} {when:%d/%m/%Y %H:%M:%S}  {level} : {source} {message}. "
            f"Loc : {station}, Lat: {lat:.2f} deg N Log : {lon:.2f} deg E")


def next_sequence(path: Path) -> int:
    """Continue numbering where an existing log file stopped (1 for a new file)."""
    if not path.exists():
        return 1
    last = ""
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                last = line
    try:
        return int(last.split(" ", 1)[0]) + 1
    except ValueError:
        return 1


class SentinelFormatter(logging.Formatter):
    """logging.Formatter that writes the sensor-log format and numbers the lines."""

    def __init__(self, first_seq: int = 1) -> None:
        super().__init__()
        self.seq = first_seq

    def format(self, record: logging.LogRecord) -> str:
        # The same record goes to every handler (file and screen): number it only once.
        if not hasattr(record, "seq"):
            record.seq = self.seq
            self.seq += 1
        source = record.name.rsplit(".", 1)[-1]
        station = getattr(record, "station", "Singapore")
        return format_line(record.seq, datetime.fromtimestamp(record.created), record.levelname, source,
                           record.getMessage(), station)


def setup_logging(log_file: str | Path, console: bool = True, level: str = "INFO") -> logging.Logger:
    """Send the log messages of every sentinel module to `log_file` (appending) and to the screen."""
    log_file = Path(log_file)
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(ROOT_LOGGER)
    logger.setLevel(level)
    logger.propagate = False
    close_logging()
    formatter = SentinelFormatter(next_sequence(log_file))
    handlers: list[logging.Handler] = [logging.FileHandler(log_file, encoding="utf-8")]
    if console:
        handlers.append(logging.StreamHandler())
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    return logger


def close_logging() -> None:
    logger = logging.getLogger(ROOT_LOGGER)
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
