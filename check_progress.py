"""Show which bootcamp TODOs you have finished.

    python check_progress.py            every day
    python check_progress.py --day 2    only Day 2

Runs the tests in tests/ quietly, prints one progress bar per day and your next TODO.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent
TESTS_DIR = PROJECT_ROOT / "tests"
DAYS = {
    1: ("test_day1_parse_and_clean.py", "Parse the log & clean"),
    2: ("test_day2_zscore.py", "Z-score anomalies"),
    3: ("test_day3_predict.py", "30-minute early warning (ML)"),
    4: ("test_day4_alerts.py", "WhatsApp & Gmail alerts"),
}


class ResultCollector:
    """pytest plugin that remembers whether each test passed and why it failed."""

    def __init__(self) -> None:
        self.results: dict[str, tuple[bool, str]] = {}

    def pytest_runtest_logreport(self, report) -> None:
        if report.when == "call" or (report.when == "setup" and report.failed):
            self.results[report.nodeid] = (report.passed, "" if report.passed else first_reason(report.longreprtext))


def first_reason(text: str) -> str:
    todo = re.search(r"NotImplementedError: (.+)", text)
    if todo:
        return todo.group(1).strip()
    error_lines = [line[1:].strip() for line in text.splitlines() if line.startswith("E ")]
    return error_lines[0] if error_lines else "test failed - run it with: python -m pytest -x -v"


def main() -> int:
    parser = argparse.ArgumentParser(description="Show which bootcamp TODOs are finished.")
    parser.add_argument("--day", type=int, choices=sorted(DAYS), help="check one day only")
    args = parser.parse_args()
    days = [args.day] if args.day else sorted(DAYS)

    collector = ResultCollector()
    test_files = [str(TESTS_DIR / DAYS[day][0]) for day in days]
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        pytest.main([*test_files, "-q", "--tb=short", "--no-header", "-p", "no:cacheprovider"], plugins=[collector])

    print("\nSG Weather Sentinel bootcamp - progress")
    print("=" * 66)
    first_failure: tuple[str, str] | None = None
    todos_by_day: dict[int, list[str]] = {}
    for day in days:
        file_name, title = DAYS[day]
        results = [(nodeid, ok, reason) for nodeid, (ok, reason) in collector.results.items()
                   if nodeid.split("::")[0].endswith(file_name)]
        passed = sum(1 for _, ok, _ in results if ok)
        total = len(results)
        filled = round(10 * passed / total) if total else 0
        status = "done" if total and passed == total else ""
        print(f"Day {day}  {title:<34} [{'#' * filled}{'-' * (10 - filled)}] {passed:>3}/{total:<3} {status}")
        for nodeid, ok, reason in results:
            if not ok:
                first_failure = first_failure or (nodeid, reason)
                todos = todos_by_day.setdefault(day, [])
                if reason.startswith("TODO") and reason not in todos:
                    todos.append(reason)
    print("=" * 66)

    if not collector.results:
        print("No tests were found - are you in the project folder?")
        return 1
    if first_failure is None:
        print("All tests pass. Run `python run_pipeline.py` to build your report and alerts.")
        return 0
    nodeid, reason = first_failure
    print(f"Next: {reason}")
    print(f"      (first failing test: {nodeid})")
    current_day = next((day for day in days if day in todos_by_day), None)
    if current_day is not None and len(todos_by_day[current_day]) > 1:
        print(f"\nStill to do for Day {current_day} ({len(todos_by_day[current_day])} functions):")
        for todo in todos_by_day[current_day]:
            print(f"  - {todo.split(' - ')[0]}")
    print("\nTip: run one test with details:  python -m pytest -x -v " + nodeid)
    return 1


if __name__ == "__main__":
    sys.exit(main())
