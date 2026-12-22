"""The final HTML report (one self-contained file). Provided for you - no TODOs."""
from __future__ import annotations

import html
import re
from datetime import datetime

import pandas as pd

from .config import ALERT_THRESHOLD, HORIZON_MINUTES, Z_THRESHOLD


def notes_to_html(markdown_text: str) -> str:
    """A tiny Markdown converter for analyst_notes.md (# headings, - bullets, paragraphs, <!-- comments -->)."""
    text = re.sub(r"<!--.*?-->", "", markdown_text, flags=re.S)
    blocks, bullets, paragraph = [], [], []

    def flush() -> None:
        if paragraph:
            blocks.append(f"<p>{html.escape(' '.join(paragraph))}</p>")
            paragraph.clear()
        if bullets:
            blocks.append("<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in bullets) + "</ul>")
            bullets.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("#"):
            flush()
            blocks.append(f"<h3>{html.escape(line.lstrip('#').strip())}</h3>")
        elif line.startswith(("- ", "* ")):
            if paragraph:
                blocks.append(f"<p>{html.escape(' '.join(paragraph))}</p>")
                paragraph.clear()
            bullets.append(line[2:].strip())
        else:
            paragraph.append(line)
    flush()
    return "\n".join(blocks)


def table(frame: pd.DataFrame, formats: dict | None = None) -> str:
    """A DataFrame as an HTML table (values escaped, optional format per column)."""
    formats = formats or {}
    head = "".join(f"<th>{html.escape(str(column))}</th>" for column in frame.columns)
    body = []
    for row in frame.itertuples(index=False):
        cells = []
        for column, value in zip(frame.columns, row):
            if value is None or (isinstance(value, float) and pd.isna(value)) or value is pd.NaT:
                text = "-"
            elif column in formats:
                text = formats[column](value)
            elif isinstance(value, pd.Timestamp):
                text = f"{value:%d/%m %H:%M}"
            elif isinstance(value, float):
                text = f"{value:.2f}"
            else:
                text = str(value)
            cells.append(f"<td>{html.escape(text)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return f"<div class='wrap'><table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def build_report(context: dict) -> str:
    """Assemble the report from the numbers and charts the pipeline collected."""
    s = context["summary"]
    cards = [
        ("Log lines", f"{s['log_lines']:,}", f"{s['errors']} ERROR, {s['criticals']} CRITICAL"),
        ("Data fixed", s["data_fixed"], "duplicates, impossible and stuck values"),
        ("Anomaly episodes", s["episodes"], f"|z| >= {Z_THRESHOLD:g} on 1-14 Nov"),
        ("Test episodes warned", f"{s['warned']}/{s['test_episodes']}", f"at least 10 min before the start"),
        ("Median warning time", f"{s['median_lead']:.0f} min" if pd.notna(s["median_lead"]) else "-", f"target: {HORIZON_MINUTES} min"),
        ("Random Forest", f"F1 {s['rf_f1']:.2f}", f"precision {s['rf_precision']:.2f}, recall {s['rf_recall']:.2f}"),
        ("Alerts", s["alerts"], f"{s['early_true']}/{s['early']} early warnings came true"),
    ]
    card_html = "".join(f"<div class='card'><div class='label'>{html.escape(label)}</div><div class='value'>{html.escape(str(value))}</div>"
                        f"<div class='hint'>{html.escape(hint)}</div></div>" for label, value, hint in cards)
    notes = context.get("notes_html") or "<p class='muted'>Write your findings in analyst_notes.md and run the pipeline again.</p>"
    generated = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SG Weather Sentinel - anomaly and early-warning report</title>
<style>
body{{margin:0;font:15px/1.6 system-ui,-apple-system,"Segoe UI",sans-serif;color:#17283f;background:#eef2f7}}
header{{background:linear-gradient(135deg,#0b2545,#13315c);color:#fff;padding:28px max(24px,calc((100vw - 1200px)/2))}}
header h1{{margin:0 0 6px;font-size:1.8rem}} header p{{margin:2px 0;color:#d6e4f5}}
main{{max-width:1200px;margin:0 auto;padding:18px 24px 48px}}
section{{background:#fff;border:1px solid #d9e2ec;border-radius:12px;padding:20px 24px;margin-bottom:16px}}
h2{{margin-top:0;color:#0b2545}} .muted{{color:#5b6b7f}}
.notice{{background:#fff7dc;border-left:4px solid #d39b0a;padding:10px 14px;border-radius:6px}}
.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-top:12px}}
.card{{background:#f6f9fc;border:1px solid #d9e2ec;border-radius:10px;padding:10px 12px}}
.card .label{{font-size:.75rem;text-transform:uppercase;letter-spacing:.05em;color:#5b6b7f}}
.card .value{{font-size:1.5rem;font-weight:700}} .card .hint{{font-size:.78rem;color:#5b6b7f}}
.wrap{{overflow-x:auto}} table{{border-collapse:collapse;width:100%;font-size:.88rem}}
th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid #e2e8f0;vertical-align:top}} th{{background:#f1f5f9}}
.formula{{font-family:Consolas,monospace;background:#eef6f4;border:1px solid #b9dfd3;border-radius:6px;padding:10px 14px;white-space:pre-wrap}}
</style></head><body>
<header><h1>SG Weather Sentinel - anomaly and early-warning report</h1>
<p>Six simulated monitoring stations, Tuas (west) to Changi (east) &middot; 1-14 November 2026 &middot; readings every 10 minutes</p>
<p>Generated {generated} &middot; alert threshold {context['threshold']:.2f} &middot; mode: {html.escape(context['mode'])}</p></header>
<main>
<section><p class="notice"><strong>Training exercise.</strong> All readings, log lines and alerts are simulated for a bootcamp.
They are not official weather data or warnings (NEA, MSS or DSTA).</p><div class="cards">{card_html}</div></section>
<section><h2>Where and when: anomaly episodes</h2><p class="muted">Each bar is an episode found with the z-score. Squall lines appear as staircases: Tuas first, Changi last.</p>{context['timeline_html']}</section>
<section><h2>Station dashboard</h2><p class="muted">Choose a station in the menu. Zoom by dragging; double-click to reset.</p>{context['dashboard_html']}</section>
<section><h2>Early warnings on the test days (11-14 Nov)</h2>
<p>Each row is an anomaly episode on the test days. <em>Lead time</em> = minutes between the model's first warning and the start
(the model may warn up to {HORIZON_MINUTES} minutes ahead). <em>Old alarm</em> = minutes between the start and the first WARNING/CRITICAL
line of the stations' old threshold system (negative = before the start).</p>
{table(context['lead_table'])}</section>
<section><h2>Model comparison (test days)</h2>{table(context['model_table'])}
<p class="muted">Threshold {context['threshold']:.2f}: the lowest threshold that kept precision at or above 0.75 on the validation days (8-10 Nov).</p>
<h3>What the Random Forest looks at</h3>{table(context['importance_table'])}</section>
<section><h2>Alerts</h2><p>{html.escape(context['alert_summary'])}</p>{table(context['alert_table'])}</section>
<section><h2>Analyst notes</h2>{notes}</section>
<section><h2>Method</h2><div class="formula">Z-score          z = (x - mean of the station in 1-10 Nov) / standard deviation of the station in 1-10 Nov
Anomaly          any of temperature, humidity, pressure, wind, rain with |z| >= {Z_THRESHOLD:g}
Target           1 if the station has an anomaly in the next {HORIZON_MINUTES} minutes, else 0 (rows already in an anomaly are left out)
Model            Random Forest, 300 trees, class_weight="balanced"; trained on 1-10 Nov, tested on 11-14 Nov
Alert            EARLY WARNING when probability >= {context['threshold']:.2f}; ANOMALY at the first anomalous reading; 60-minute cooldown</div>
<h3>Limitations</h3><ul>
<li>A z-score on raw values ignores the daily cycle: the hot afternoons of 4 and 11 Nov (35-36 C) were not flagged, although the old system raised CRITICAL heat alarms.</li>
<li>The model only knows the kinds of weather it saw in training (10 days). New situations can be missed.</li>
<li>Some early warnings come more than 30 minutes ahead or for clouds that never reach the station: they count as false alarms here.</li>
<li>Missing data (the 3-hour Paya Lebar outage) cannot be scored or warned.</li></ul></section>
</main></body></html>
"""
