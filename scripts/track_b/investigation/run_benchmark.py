"""Benchmark: accuracy against the answer key, runtime, and robustness on modified copies with known truth."""
import json
import random
import time

from common import *
from p_a_peg_ast import PegAst
from p_b_lark import LarkGrammar
from p_cd_templates import DrainMiner, LlmSchema


class RegexReference:
    name = "Existing regex parser (answer key, not a candidate)"

    def fit(self, lines):
        return self

    def parse(self, lines):
        return answer_key(lines).to_dict("records")


def swap_readings(line, order):
    head, tail = line.split(" recorded ", 1)
    body, place = tail.rsplit(". Loc : ", 1)
    parts = body.split(", ")
    return f"{head} recorded {', '.join(parts[i] for i in order(len(parts)))}. Loc : {place}"


def scenarios(lines, key):
    """name -> (modified lines, expected table). Fixed seed; written before any robustness result was seen."""
    rng = random.Random(42)
    readings = [i for i, line in enumerate(lines) if " recorded " in line]
    ground = [i for i in readings if " source_file " in lines[i]]
    every = list(range(len(lines)))
    out = {}

    def add(name, index, change, expect=None):
        new, truth = [], key.loc[index].reset_index(drop=True).copy()
        for n, i in enumerate(index):
            line = change(lines[i], n)
            new.append(line)
            if " deg " in line and ". Loc : " in line:
                truth.loc[n, "message"] = line.split(" : ", 1)[1].split(" ", 1)[1].rsplit(". Loc : ", 1)[0]
        if expect:
            expect(truth)
        out[name] = (new, truth)

    add("reordered readings", rng.sample(readings, 500), lambda s, n: swap_readings(s, lambda k: range(k)[::-1]))

    def tail_first(s, n):
        head, place = s.rsplit(". Loc : ", 1)
        station, coords = place.split(", ", 1)
        return f"{head}. {coords}, Loc : {station}"
    index = rng.sample(every, 500)
    add("reordered location fields", index, tail_first)

    names = [c for c in READING_COLUMNS[:5]]

    def drop(s, n):
        return swap_readings(s, lambda k: [i for i in range(k) if i != n % 5])

    def drop_truth(t):
        for n in range(len(t)):
            t.loc[n, names[n % 5]] = np.nan
    add("missing reading field", rng.sample(ground, 500), drop, drop_truth)

    new_names = ["Woodlands", "Pulau Ubin", "Sembawang North-East"]

    def station(s, n):
        head, place = s.rsplit(". Loc : ", 1)
        return f"{head}. Loc : {new_names[n % 3]}, {place.split(', ', 1)[1]}"
    add("new station", rng.sample(every, 500), station, lambda t: t.__setitem__("location", [new_names[n % 3] for n in range(len(t))]))

    fresh = [("INFO", "source_file", "observed haze, PSI 132 in the west zone of Singapore"),
             ("WARNING", "gsat_data_file", "lens heater switched on"),
             ("WARNING", "source_file", "detected dense fog, visibility 0.8 km at 2.5 m height")]

    def new_type(s, n):
        level, source, message = fresh[n % 3]
        return f"{s[:26]}  {level} : {source} {message}. Loc : {s.rsplit('. Loc : ', 1)[1]}"

    def new_type_truth(t):
        t[READING_COLUMNS] = np.nan
        t["level"] = [fresh[n % 3][0] for n in range(len(t))]
        t["source"] = [fresh[n % 3][1] for n in range(len(t))]
    add("new message type", rng.sample(every, 300), new_type, new_type_truth)

    bad = {
        "cut off half-way": lambda s: s[: len(s) // 2],
        "level missing": lambda s: s[:27] + s[27:].split(" : ", 1)[1],
        "text instead of number": lambda s: s.replace(s.split("Temp: ")[1].split(" ")[0], "n/a", 1),
        "double decimal point": lambda s: s.replace("Temp: ", "Temp: 2.", 1),
        "comma missing": lambda s: s.replace(" C, Humidity", " C Humidity", 1),
        "value blank": lambda s: s.split("Humidity: ")[0] + "Humidity:  %, Pressure" + s.split(" %, Pressure", 1)[1],
        "impossible date": lambda s: s[:7] + "32/13/2026" + s[17:],
        "two lines glued": lambda s: s + s,
        "unit changed to F": lambda s: s.replace(" C, Humidity", " F, Humidity", 1),
        "random characters": lambda s: "".join(rng.sample(s, len(s))),
    }
    for name, change in bad.items():
        index = rng.sample(ground, 50)

        def truth_fix(t, name=name, index=index):
            if name == "two lines glued":          # the second line must not vanish into the first one's message
                t["message"] = key.loc[index, "message"].to_numpy()
            if name == "unit changed to F":        # a Fahrenheit number stored as Celsius is an error
                t["temp_c"] = np.nan
        add("malformed: " + name, index, lambda s, n, c=change: c(s), truth_fix)
    return out


def outcome(rows, truth):
    table = to_table(rows)
    right = compare(table, truth).all(axis=1)
    ok = table["status"].eq("ok")
    return {"lines": len(table), "correct_ok": int((right & ok).sum()), "correct_flagged": int((right & ~ok).sum()),
            "wrong_but_caught": int((~right & ~ok).sum()), "silent_error": int((~right & ok).sum()),
            "rejected": int(table["status"].eq("rejected").sum())}


if __name__ == "__main__":
    lines = raw_lines()
    key = answer_key(lines)
    check = load_checkpoint("day1_clean_readings").sort_values(["station", "timestamp"]).reset_index(drop=True)
    cases = scenarios(lines, key)
    clean_rows, robust_rows, parsers = [], [], {}
    for make in (RegexReference, PegAst, LarkGrammar, DrainMiner, LlmSchema):
        parser = make()
        start = time.perf_counter()
        parser.fit(lines)
        fit = time.perf_counter() - start
        runs = []
        for _ in range(3):
            start = time.perf_counter()
            rows = parser.parse(lines)
            runs.append(time.perf_counter() - start)
        table = to_table(rows)
        same = compare(table, key)
        grid = clean_grid(table).sort_values(["station", "timestamp"]).reset_index(drop=True)
        columns = ["timestamp", "station", *READING_COLUMNS, "missing_reading"]
        shape_ok = len(grid) == len(check)
        grid_same = compare(grid, check, columns) if shape_ok else None
        clean_rows.append({"approach": parser.name, "lines": len(table), "cells": same.size, "cells_wrong": int((~same).sum().sum()),
                           "lines_wrong": int((~same.all(axis=1)).sum()), "unmatched": int(table["status"].eq("rejected").sum()),
                           "flagged": int(table["status"].eq("flagged").sum()), "message_types": table["message_type"].nunique(),
                           "grid_rows": len(grid), "grid_cells": len(check) * len(columns),
                           "grid_cells_wrong": int((~grid_same).sum().sum()) if shape_ok else None,
                           "learn_seconds": round(fit, 2), "parse_seconds_median": round(sorted(runs)[1], 2),
                           "llm_calls": getattr(parser, "calls", 0), "wrong_columns": {c: int(v) for c, v in (~same).sum().items() if v}})
        print(json.dumps(clean_rows[-1]), flush=True)
        if isinstance(parser, LlmSchema):
            for (source, wording), schema in parser.schemas.items():
                print("  LLM", source, "|", " ".join(wording), "->", schema)
        for name, (new, truth) in cases.items():
            calls = getattr(parser, "calls", 0)
            result = outcome(parser.parse(new), truth)
            robust_rows.append({"approach": parser.name, "scenario": name, **result, "extra_llm_calls": getattr(parser, "calls", 0) - calls})
        print(pd.DataFrame(robust_rows).query("approach == @parser.name").drop(columns="approach").to_string(index=False), flush=True)
    pd.DataFrame(clean_rows).to_csv(WORK / "results_accuracy.csv", index=False)
    pd.DataFrame(robust_rows).to_csv(WORK / "results_robustness.csv", index=False)
