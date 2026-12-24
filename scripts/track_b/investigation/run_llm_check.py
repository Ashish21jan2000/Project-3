"""Two small checks of the local LLM (llama3.2): (1) read whole lines directly, (2) are its once-per-type schemas stable?"""
import time

from common import *
from p_cd_templates import MODEL, PROMPT, ask

FIELDS = ["seq", "level", "source", "location", "lat", "lon", *READING_COLUMNS]
if __name__ == "__main__":
    lines, rng = raw_lines(), np.random.default_rng(42)
    key = answer_key(lines)
    pick = [int(i) for n in ("source_file recorded", "gsat_data_file recorded") for i in rng.choice([i for i, s in enumerate(lines) if n in s], 10, replace=False)]
    kinds = {"seq": "integer", "level": "string", "source": "string", "location": "string"}
    schema = {"type": "object", "required": FIELDS, "properties": {f: {"type": [kinds.get(f, "number"), "null"]} for f in FIELDS}}
    start, right, total, perfect = time.perf_counter(), 0, 0, 0
    for i in pick:
        prompt = f"Extract these fields from the log line as JSON: {', '.join(FIELDS)}. 'Log' is the longitude. Use null when a field is not in the line.\nLine: {lines[i]}"
        try:
            import json
            answer = json.loads(ask(prompt, schema=schema))
        except ValueError:
            answer = {}
        good = 0
        for f in FIELDS:
            want, got = key.at[i, f], answer.get(f, "absent")
            good += (got is None) if pd.isna(want) else (str(got) == str(want) if isinstance(want, str) else isinstance(got, (int, float)) and abs(got - want) < 1e-9)
        right, total, perfect = right + good, total + len(FIELDS), perfect + (good == len(FIELDS))
    seconds = (time.perf_counter() - start) / len(pick)
    print(f"{MODEL} per line: {perfect}/{len(pick)} lines fully right, {right}/{total} cells right, {seconds:.1f} s per line -> about {seconds * len(lines) / 3600:.0f} h for the whole log (extrapolated)")
    for wording in ("recorded Temp : <1> C , Humidity : <2> % , Pressure : <3> hPa , Wind : <4> km/h , Rain : <5> mm", "recorded Cloud top : <1> C , Lightning : <2> strikes"):
        print(wording, [ask(PROMPT.format(message=wording), seed).replace("\n", " ") for seed in (1, 2, 3)])
