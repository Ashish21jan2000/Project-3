"""Prototypes C and D: discover the message types first, then read values from the "slots" (number positions). No regular expressions.

C. Drain-style miner (own version; drain3 is not installed): same source + same length + same first word,
   then >= 40% equal tokens (Drain's published default 0.4) -> same type. A slot is named by the words before its ':'.
D. Exact wording types + a LOCAL LLM asked ONCE per type which column each slot is (the "extraction schema").
"""
import json
import time
import urllib.request
from datetime import datetime

from common import READING_COLUMNS, READING_NAMES, record, reject

SIMILARITY = 0.4


def is_number(text):
    try:
        float(text)
        return text[-1].isdigit() and "e" not in text.lower() and "_" not in text and "n" not in text.lower()
    except ValueError:
        return False


def words(message):
    out = []
    for piece in message.split():
        tail = ""
        while len(piece) > 1 and piece[-1] in ",:.":
            tail, piece = piece[-1] + tail, piece[:-1]
        out.append(piece)
        out.extend(tail)
    return out


def split_line(line):
    """Fixed positions for the header, text search for the tail (plain str.split - no grammar)."""
    head = line.split(None, 5)
    if len(head) < 6 or head[4] != ":":
        raise ValueError("header has the wrong shape")
    source, rest = head[5].split(None, 1)
    message, tail = rest.rsplit(". Loc : ", 1)
    place, lat, lon = tail.split(",")[0], tail.split("Lat: ")[1].split()[0], tail.split("Log : ")[1].split()[0]
    return dict(seq=int(head[0]), timestamp=datetime.strptime(head[1] + " " + head[2], "%d/%m/%Y %H:%M:%S"),
                level=head[3], source=source, message=message, location=place, lat=float(lat), lon=float(lon))


class DrainMiner:
    name = "C. Template miner (Drain-style)"

    def __init__(self):
        self.groups, self.learning = {}, False

    def fit(self, lines):
        self.learning = True
        self.parse(lines)
        self.learning = False
        return self

    def templates(self):
        return [(key[0], " ".join(t)) for key, group in self.groups.items() for t in group]

    def lookup(self, source, tokens):
        masked = ["<n>" if is_number(t) else t for t in tokens]
        group = self.groups.setdefault((source, len(tokens), masked[0]), [])
        best, score = None, -1.0
        for template in group:
            same = sum(a == b for a, b in zip(template, masked)) / len(masked)
            if same > score:
                best, score = template, same
        if best is not None and score >= SIMILARITY:
            exact = all(a == b or a == "<*>" for a, b in zip(best, masked))
            if self.learning:
                best[:] = [a if a == b else "<*>" for a, b in zip(best, masked)]
            return best, exact
        if self.learning:
            group.append(masked)
        return masked, self.learning

    def parse(self, lines):
        rows = []
        for line in lines:
            try:
                row = record(**split_line(line.strip()))
            except (ValueError, IndexError) as error:
                rows.append(reject(str(error)))
                continue
            tokens = words(row["message"])
            template, known = self.lookup(row["source"], tokens)
            row["message_type"] = f"{row['source']} | {' '.join(template)}"
            if not known:
                row.update(status="flagged", issue="wording differs from every learned type")
            if tokens[0] == "recorded":
                for i, token in enumerate(tokens):
                    if token == ":" and i + 1 < len(tokens) and is_number(tokens[i + 1]):
                        for name in (tokens[i - 1], " ".join(tokens[max(i - 2, 0):i])):
                            if name in READING_NAMES:
                                row[READING_NAMES[name]] = float(tokens[i + 1])
            rows.append(row)
        return rows


MODEL = "llama3.2:latest"
PROMPT = """You label number slots in a weather-station log message. Slots are written <1>, <2>, ...
Allowed labels: temp_c, humidity_pct, pressure_hpa, wind_kmh, rain_mm, cloud_top_c, lightning, other.
Use "other" if a slot is not one of those measurements (for example a duration or a distance).
Message: {message}
Answer with JSON only: an object with one key per slot number and the label as value."""


def ask(prompt, seed=42, schema="json"):
    body = {"model": MODEL, "prompt": prompt, "stream": False, "format": schema, "keep_alive": "5m",
            "options": {"temperature": 0, "seed": seed, "num_predict": 400}}
    request = urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.load(response)["response"]


def ask_schema(wording, seed=42):
    numbered, k = [], 0
    for token in wording:
        if token == "<n>":
            k += 1
            token = f"<{k}>"
        numbered.append(token)
    if not k:
        return []
    keys = [str(i + 1) for i in range(k)]
    schema = {"type": "object", "required": keys, "properties": {key: {"type": "string", "enum": READING_COLUMNS + ["other"]} for key in keys}}
    answer = json.loads(ask(PROMPT.format(message=" ".join(numbered)), seed, schema))
    return [answer.get(key) for key in keys]


class LlmSchema:
    name = "D. Exact types + local LLM schema"

    def __init__(self):
        self.schemas, self.known, self.calls, self.llm_seconds = {}, set(), 0, 0.0

    def fit(self, lines):
        self.parse(lines)
        self.known = set(self.schemas)
        return self

    def parse(self, lines):
        rows = []
        for line in lines:
            try:
                row = record(**split_line(line.strip()))
            except (ValueError, IndexError) as error:
                rows.append(reject(str(error)))
                continue
            tokens = words(row["message"])
            wording = tuple("<n>" if is_number(t) else t for t in tokens)
            key = (row["source"], wording)
            if key not in self.schemas:
                start = time.perf_counter()
                self.schemas[key] = ask_schema(wording)
                self.llm_seconds += time.perf_counter() - start
                self.calls += 1
                if self.calls % 25 == 0:
                    print('  LLM calls so far', self.calls, round(self.llm_seconds), 's', flush=True)
            row["message_type"] = f"{row['source']} | {' '.join(wording)}"
            if self.known and key not in self.known:
                row.update(status="flagged", issue="new message type; LLM schema not reviewed")
            if tokens[0] == "recorded":
                numbers = [float(t) for t in tokens if is_number(t)]
                for column, value in zip(self.schemas[key], numbers):
                    if column in READING_COLUMNS:
                        row[column] = value
            rows.append(row)
        return rows
