"""Run the complete SG Weather Sentinel pipeline (Day 4).

    python run_pipeline.py                  dry run - alerts are written to outputs/alerts_outbox.txt
    python run_pipeline.py --test-alert     show one test alert (add --live to send it to your phone and inbox)
    python run_pipeline.py --live           send the first 3 alerts by Gmail and WhatsApp (needs .env)
    python run_pipeline.py --help           all options
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from sentinel.pipeline import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
