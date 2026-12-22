# SG Weather Sentinel - student project (4-day bootcamp)

Read a Singapore sensor log, find anomalies with the **z-score**, predict them **30 minutes early** with a
**Random Forest**, and send **WhatsApp and Gmail alerts**.

**Start here: open [`bootcamp.html`](bootcamp.html) in your browser** (4-day plan, formulas, checkpoints, rubric).

> All data is simulated for training - not official weather data or warnings.

## Quick start (15 minutes)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1                 # macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
python check_progress.py                   # shows your next TODO
jupyter lab                                # open notebooks/day1_parse_and_clean.ipynb
```

## The four days

| Day | Notebook | You write in `src/sentinel/` |
|---|---|---|
| 1 | `day1_parse_and_clean.ipynb` | `log_parser.py`, `cleaning.py` |
| 2 | `day2_zscore_anomalies.ipynb` | `anomalies.py` |
| 3 | `day3_predict_30min.ipynb` | `features.py`, `model.py` |
| 4 | `day4_alerts_and_report.ipynb` | `alerts.py` |

## Commands

| Command | What it does |
|---|---|
| `python check_progress.py` | progress per day and the next TODO |
| `python -m pytest tests/test_day2_zscore.py -v` | one day's tests with details |
| `python run_pipeline.py` | everything, dry run - report in `outputs/report.html` |
| `python run_pipeline.py --test-alert --live` | send ONE test alert to your phone and inbox (needs `.env`) |
| `python run_pipeline.py --live` | send the first 3 alerts by WhatsApp and Gmail |

For live alerts copy `.env.example` to `.env` and fill in your own Gmail App Password and Twilio sandbox details.
**Never share or commit `.env`.**

## Folder

```
bootcamp.html           the 4-day guide
data/raw/sg_sensor_logs.txt   the log you analyse (4.2 MB)
data/README.md          data card
data/checkpoints/       catch-up files (loaded automatically by the notebooks)
notebooks/              day 1-4
src/sentinel/           the package you build (TODOs inside)
tests/                  tests per day
analyst_notes.md        your findings - included in the report
outputs/, logs/         created by run_pipeline.py
```
