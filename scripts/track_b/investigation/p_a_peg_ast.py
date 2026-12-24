"""Prototype A: hand-written tokenizer -> PEG rules -> AST -> table row. NO regular expressions, no extra packages.

GRAMMAR (PEG: "/" means "try the left side first", "!" means "must not follow")
    Line     <- Seq Date Time Level ':' Source Body Tail END
    Body     <- Readings / Event
    Readings <- 'recorded' Reading (',' Reading)*
    Reading  <- Name ':' NUMBER Unit
    Event    <- !'recorded' (!TailStart ANY)+
    Tail     <- '.' Field (','? Field)*          # any order
    Field    <- 'Loc' ':' Place / 'Lat' ':' NUMBER 'deg' ('N'/'S') / 'Log' ':' NUMBER 'deg' ('E'/'W')
"""
from dataclasses import dataclass
from datetime import datetime

from common import EXPECTED, READING_NAMES, UNITS, record, reject

LEVELS = {"INFO", "WARNING", "ERROR", "CRITICAL"}


# ---------- 1. tokenizer ----------
@dataclass(frozen=True, slots=True)
class Token:
    kind: str   # NUMBER, WORD or SYMBOL
    text: str
    start: int
    end: int


def tokenize(line):
    tokens, i, n = [], 0, len(line)
    while i < n:
        ch, start = line[i], i
        if ch.isspace():
            i += 1
            continue
        minus = ch == "-" and i + 1 < n and line[i + 1].isdecimal() and (i == 0 or line[i - 1].isspace())
        if ch.isdecimal() or minus:
            i += 1
            while i < n and line[i].isdecimal():
                i += 1
            if i + 1 < n and line[i] == "." and line[i + 1].isdecimal():
                i += 1
                while i < n and line[i].isdecimal():
                    i += 1
            kind = "NUMBER"
        elif ch.isalpha() or ch == "_":
            i += 1
            while i < n and (line[i].isalnum() or line[i] == "_" or (line[i] == "-" and i + 1 < n and line[i + 1].isalnum())):
                i += 1
            kind = "WORD"
        else:
            i += 1
            kind = "SYMBOL"
        tokens.append(Token(kind, line[start:i], start, i))
    return tokens


# ---------- 2. AST nodes ----------
@dataclass(slots=True)
class Reading:
    name: str
    value: float
    unit: str


@dataclass(slots=True)
class Readings:
    items: list


@dataclass(slots=True)
class Event:
    signature: str      # wording with numbers replaced by <n>  = the message type
    values: list


@dataclass(slots=True)
class LogLine:
    seq: int
    timestamp: datetime
    level: str
    source: str
    body: object
    message: str
    place: dict


# ---------- 3. PEG rules (one method per grammar rule) ----------
class ParseError(Exception):
    pass


class Parser:
    def __init__(self, line):
        self.line, self.tokens, self.pos = line, tokenize(line), 0

    def peek(self, ahead=0):
        i = self.pos + ahead
        return self.tokens[i] if i < len(self.tokens) else Token("END", "", len(self.line), len(self.line))

    def fail(self, wanted):
        token = self.peek()
        raise ParseError(f"column {token.start + 1}: expected {wanted}, found '{token.text or 'end of line'}'")

    def take(self, kind=None, text=None):
        token = self.peek()
        if (kind and token.kind != kind) or (text and token.text != text) or token.kind == "END":
            self.fail(text or kind)
        self.pos += 1
        return token

    def match(self, text):
        if self.peek().text == text:
            self.pos += 1
            return True
        return False

    def line_rule(self):
        seq = int(self.take("NUMBER").text)
        d = [self.take("NUMBER"), self.take(text="/"), self.take("NUMBER"), self.take(text="/"), self.take("NUMBER")]
        t = [self.take("NUMBER"), self.take(text=":"), self.take("NUMBER"), self.take(text=":"), self.take("NUMBER")]
        try:
            stamp = datetime(*(int(d[i].text) for i in (4, 2, 0)), *(int(t[i].text) for i in (0, 2, 4)))
        except ValueError as error:
            raise ParseError(f"impossible date or time: {error}") from None
        level = self.take("WORD").text
        if level not in LEVELS:
            raise ParseError(f"unknown level '{level}'")
        self.take(text=":")
        source = self.take("WORD").text
        first = self.pos
        body = self.readings_rule() if self.peek().text == "recorded" else self.event_rule()
        message = self.line[self.tokens[first].start:self.tokens[self.pos - 1].end]
        place = self.tail_rule()
        if self.peek().kind != "END":
            self.fail("end of line")
        return LogLine(seq, stamp, level, source, body, message, place)

    def readings_rule(self):
        self.take(text="recorded")
        items = [self.reading_rule()]
        while self.match(","):
            items.append(self.reading_rule())
        return Readings(items)

    def reading_rule(self):
        name = [self.take("WORD").text]
        while self.peek().kind == "WORD":
            name.append(self.take().text)
        self.take(text=":")
        value = float(self.take("NUMBER").text)
        unit = ""
        while self.peek().kind != "END" and self.peek().text not in {",", "."}:
            unit += self.take().text
        return Reading(" ".join(name), value, unit)

    def tail_start(self):
        return self.peek().text == "." and self.peek(1).text in {"Loc", "Lat", "Log"} and self.peek(2).text == ":"

    def event_rule(self):
        signature, values = [], []
        while not self.tail_start():
            if self.peek().kind == "END":
                self.fail("'. Loc :'")
            token = self.take()
            signature.append("<n>" if token.kind == "NUMBER" else token.text)
            if token.kind == "NUMBER":
                values.append(float(token.text))
        if not signature:
            self.fail("a message")
        return Event(" ".join(signature), values)

    def tail_rule(self):
        self.take(text=".")
        place = {}
        while self.peek().kind != "END":
            field = self.take("WORD").text
            if field in place:
                raise ParseError(f"field '{field}' appears twice")
            self.take(text=":")
            if field == "Loc":
                start = end = self.take("WORD")
                while self.peek().kind == "WORD" and self.peek().text not in {"Lat", "Log"}:
                    end = self.take()
                place["Loc"] = self.line[start.start:end.end]
            elif field in {"Lat", "Log"}:
                place[field] = float(self.take("NUMBER").text)
                self.take(text="deg")
                if self.take("WORD").text not in ("NS" if field == "Lat" else "EW"):
                    raise ParseError(f"bad direction after {field}")
            else:
                raise ParseError(f"unknown field '{field}'")
            self.match(",")
        return place


# ---------- 4. AST -> row ----------
def lower(node, known_types=None):
    row = record(seq=node.seq, timestamp=node.timestamp, level=node.level, source=node.source, message=node.message,
                 location=node.place.get("Loc"), lat=node.place.get("Lat"), lon=node.place.get("Log"))
    issues = [f"missing {name}" for name in ("Loc", "Lat", "Log") if name not in node.place]
    if isinstance(node.body, Readings):
        row["message_type"] = f"{node.source} | readings"
        seen = set()
        for item in node.body.items:
            column = READING_NAMES.get(item.name)
            if column is None:
                issues.append(f"unknown reading '{item.name}'")
            elif column in seen:
                issues.append(f"reading '{item.name}' twice")
            elif item.unit != UNITS[item.name]:
                issues.append(f"{item.name}: unit '{item.unit}' instead of '{UNITS[item.name]}'")
            else:
                row[column] = item.value
            seen.add(column)
        issues += [f"missing {c}" for c in sorted(EXPECTED.get(node.source, set()) - seen)]
    else:
        row["message_type"] = f"{node.source} | {node.body.signature}"
        if known_types is not None and row["message_type"] not in known_types:
            issues.append("new message type")
    if issues:
        row.update(status="flagged", issue="; ".join(issues))
    return row


class PegAst:
    name = "A. Tokenizer + PEG + AST"

    def fit(self, lines):
        self.known = None
        self.known = {r["message_type"] for r in self.parse(lines) if r["status"] == "ok"}
        return self

    def parse(self, lines):
        rows = []
        for line in lines:
            try:
                rows.append(lower(Parser(line).line_rule(), self.known))
            except ParseError as error:
                rows.append(reject(str(error)))
        return rows
