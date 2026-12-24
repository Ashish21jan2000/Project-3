"""Hand-written tokenizer and PEG-style parser for the Track B sensor log."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sentinel.config import READING_COLUMNS, READING_NAMES

LINE_COLUMNS = [
    "line_number",
    "seq",
    "timestamp",
    "level",
    "source",
    "message_type",
    "message",
    "location",
    "lat",
    "lon",
    *READING_COLUMNS,
    "status",
    "issue",
    "raw_line",
]
LEVELS = {"INFO", "WARNING", "ERROR", "CRITICAL"}
NUMERIC_COLUMNS = {"lat", "lon", *READING_COLUMNS}


@dataclass(frozen=True, slots=True)
class Token:
    kind: str
    text: str
    start: int
    end: int


@dataclass(slots=True)
class Reading:
    name: str
    value: float
    unit: str


@dataclass(slots=True)
class Readings:
    items: list[Reading]


@dataclass(slots=True)
class Event:
    pass


@dataclass(slots=True)
class LogLine:
    seq: int
    timestamp: datetime
    level: str
    source: str
    message: str
    location: str | None
    lat: float | None
    lon: float | None
    body: Readings | Event


class ParseError(ValueError):
    """A line that does not conform to the expected log grammar."""


def tokenize(line: str) -> list[Token]:
    """Split text into numbers, words and symbols without regular expressions."""
    tokens: list[Token] = []
    position = 0
    while position < len(line):
        character = line[position]
        start = position
        if character.isspace():
            position += 1
            continue
        if character.isdecimal() or (
            character == "-"
            and position + 1 < len(line)
            and line[position + 1].isdecimal()
        ):
            position += 1
            while position < len(line) and line[position].isdecimal():
                position += 1
            if (
                position + 1 < len(line)
                and line[position] == "."
                and line[position + 1].isdecimal()
            ):
                position += 1
                while position < len(line) and line[position].isdecimal():
                    position += 1
            kind = "NUMBER"
        elif character.isalpha() or character == "_":
            position += 1
            while position < len(line) and (
                line[position].isalnum() or line[position] in "_-"
            ):
                position += 1
            kind = "WORD"
        else:
            position += 1
            kind = "SYMBOL"
        tokens.append(Token(kind, line[start:position], start, position))
    return tokens


def message_signature(source: str, message: str) -> str:
    """Canonical wording key: retain words and punctuation; replace numbers by <n>."""
    wording = " ".join(
        "<n>" if token.kind == "NUMBER" or token.text.upper() == "NUM" else token.text
        for token in tokenize(message.rstrip().removesuffix("."))
    )
    return f"{source} | {wording}"


class _Parser:
    def __init__(self, line: str) -> None:
        self.line = line.strip()
        self.tokens = tokenize(self.line)
        self.position = 0

    def peek(self, offset: int = 0) -> Token:
        index = self.position + offset
        if index < len(self.tokens):
            return self.tokens[index]
        return Token("END", "", len(self.line), len(self.line))

    def fail(self, expected: str) -> None:
        token = self.peek()
        raise ParseError(
            f"column {token.start + 1}: expected {expected}, "
            f"found '{token.text or 'end of line'}'"
        )

    def take(self, kind: str | None = None, text: str | None = None) -> Token:
        token = self.peek()
        if (
            token.kind == "END"
            or (kind is not None and token.kind != kind)
            or (text is not None and token.text != text)
        ):
            self.fail(text or kind or "token")
        self.position += 1
        return token

    def match(self, text: str) -> bool:
        if self.peek().text == text:
            self.position += 1
            return True
        return False

    def _header(self) -> tuple[int, datetime, str, str]:
        sequence = int(self.take("NUMBER").text)
        day = int(self.take("NUMBER").text)
        self.take(text="/")
        month = int(self.take("NUMBER").text)
        self.take(text="/")
        year = int(self.take("NUMBER").text)
        hour = int(self.take("NUMBER").text)
        self.take(text=":")
        minute = int(self.take("NUMBER").text)
        self.take(text=":")
        second = int(self.take("NUMBER").text)
        try:
            timestamp = datetime(year, month, day, hour, minute, second)
        except ValueError as error:
            raise ParseError(f"invalid date or time: {error}") from None
        level = self.take("WORD").text
        if level not in LEVELS:
            raise ParseError(f"unknown level '{level}'")
        self.take(text=":")
        source = self.take("WORD").text
        return sequence, timestamp, level, source

    def _is_tail_start(self) -> bool:
        return (
            self.peek().text == "."
            and self.peek(1).text in {"Loc", "Lat", "Log"}
            and self.peek(2).text == ":"
        )

    def _reading(self) -> Reading:
        name: list[str] = []
        while self.peek().kind == "WORD":
            name.append(self.take().text)
        if not name:
            self.fail("reading name")
        self.take(text=":")
        value = float(self.take("NUMBER").text)
        units: list[str] = []
        while (
            self.peek().kind != "END"
            and self.peek().text != ","
            and not self._is_tail_start()
        ):
            units.append(self.take().text)
        return Reading(" ".join(name), value, "".join(units))

    def _body(self) -> tuple[Readings | Event, str]:
        start = self.peek().start
        if self.peek().text != "recorded":
            while self.peek().kind != "END" and not self._is_tail_start():
                self.position += 1
            if self.position == 0 or self._is_tail_start():
                if self.peek().start == start:
                    self.fail("message text")
            return Event(), self.line[start : self.peek().start].rstrip()

        self.take(text="recorded")
        readings = [self._reading()]
        while self.match(","):
            readings.append(self._reading())
        end = self.peek().start
        return Readings(readings), self.line[start:end].rstrip()

    def _tail(self) -> tuple[str | None, float | None, float | None]:
        self.take(text=".")
        values: dict[str, str | float] = {}
        while self.peek().kind != "END":
            field = self.take("WORD").text
            if field in values:
                raise ParseError(f"field '{field}' appears more than once")
            self.take(text=":")
            if field == "Loc":
                place: list[str] = []
                while self.peek().kind == "WORD" and self.peek().text not in {
                    "Lat",
                    "Log",
                }:
                    place.append(self.take().text)
                if not place:
                    self.fail("location name")
                values[field] = " ".join(place)
            elif field in {"Lat", "Log"}:
                values[field] = float(self.take("NUMBER").text)
                self.take(text="deg")
                direction = self.take("WORD").text
                if direction not in ({"N", "S"} if field == "Lat" else {"E", "W"}):
                    raise ParseError(f"invalid direction for {field}")
            else:
                raise ParseError(f"unknown location field '{field}'")
            self.match(",")
        return values.get("Loc"), values.get("Lat"), values.get("Log")

    def parse(self) -> LogLine:
        sequence, timestamp, level, source = self._header()
        body, message = self._body()
        location, latitude, longitude = self._tail()
        return LogLine(
            sequence,
            timestamp,
            level,
            source,
            message,
            location,
            latitude,
            longitude,
            body,
        )


def parse_line(
    line: str,
    line_number: int = 1,
    known_types: set[str] | None = None,
) -> dict:
    """Parse one input line, preserving every malformed input as a rejected row."""
    row = {
        column: None
        for column in LINE_COLUMNS
        if column not in {"line_number", "status", "issue", "raw_line"}
    }
    row.update(line_number=line_number, status="ok", issue="", raw_line=line.rstrip("\r\n"))
    try:
        parsed = _Parser(line).parse()
    except (ParseError, OverflowError) as error:
        row.update(status="rejected", issue=str(error))
        return row

    row.update(
        seq=parsed.seq,
        timestamp=parsed.timestamp,
        level=parsed.level,
        source=parsed.source,
        message_type=message_signature(parsed.source, parsed.message),
        message=parsed.message,
        location=parsed.location,
        lat=parsed.lat,
        lon=parsed.lon,
    )
    issues: list[str] = []
    if parsed.location is None or parsed.lat is None or parsed.lon is None:
        issues.append("missing location, latitude or longitude")

    if isinstance(parsed.body, Readings):
        seen: set[str] = set()
        expected = (
            {"temp_c", "humidity_pct", "pressure_hpa", "wind_kmh", "rain_mm"}
            if parsed.source == "source_file"
            else {"cloud_top_c", "lightning"}
            if parsed.source == "gsat_data_file"
            else set()
        )
        units = {
            "Temp": "C",
            "Humidity": "%",
            "Pressure": "hPa",
            "Wind": "km/h",
            "Rain": "mm",
            "Cloud top": "C",
            "Lightning": "strikes",
        }
        for reading in parsed.body.items:
            column = READING_NAMES.get(reading.name)
            if column is None:
                issues.append(f"unknown reading '{reading.name}'")
            elif column in seen:
                issues.append(f"duplicate reading '{reading.name}'")
            elif reading.unit != units[reading.name]:
                issues.append(
                    f"{reading.name}: unit '{reading.unit}' instead of "
                    f"'{units[reading.name]}'"
                )
            else:
                row[column] = reading.value
            if column is not None:
                seen.add(column)
        issues.extend(f"missing reading '{name}'" for name in sorted(expected - seen))

    if known_types is not None and row["message_type"] not in known_types:
        issues.append("new message type; review before adding to known_types.csv")
    if issues:
        row.update(status="flagged", issue="; ".join(issues))
    return row


def parse_lines(
    lines: list[str], known_types: set[str] | None = None
) -> list[dict]:
    """Parse all lines without dropping input; rejected rows retain their source text."""
    return [
        parse_line(line, line_number, known_types)
        for line_number, line in enumerate(lines, start=1)
        if line.strip()
    ]
