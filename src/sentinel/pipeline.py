"""The complete pipeline. Provided for you - it calls the functions YOU write in the other modules.

    python run_pipeline.py                     dry run: alerts go to outputs/alerts_outbox.txt (nothing is sent)
    python run_pipeline.py --live              also send the first MAX_LIVE_ALERTS alerts by Gmail and WhatsApp (.env needed)
    python run_pipeline.py --test-alert        build ONE test alert (add --live to really send it)
    python run_pipeline.py --threshold 0.5     try another alert threshold

Outputs (outputs/):  report.html, clean_readings.csv, anomaly_readings.csv, episodes.csv, predictions.csv,
                     metrics.json, early_warning_model.joblib, alerts.csv, alerts_outbox.txt, alerts_log.txt
Pipeline log:        logs/sentinel_pipeline_log.txt  (same line format as the sensor log)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from . import __version__, alerts, anomalies, charts, cleaning, features, log_parser, model, report
from .config import ALERT_THRESHOLD, MAX_LIVE_ALERTS, PROJECT_ROOT, TRAIN_END
from .sentinel_log import close_logging, setup_logging

logger = logging.getLogger("sentinel.pipeline")


def build_replay(flagged: pd.DataFrame, test: pd.DataFrame, probabilities: np.ndarray) -> pd.DataFrame:
    """All test-day rows (also those already in an anomaly) with the model's probability and its reasons."""
    replay = flagged.loc[flagged["timestamp"] >= TRAIN_END, ["timestamp", "station", "is_anomaly", "anomaly_reason", "max_abs_z"]]
    scored = test[["timestamp", "station"]].assign(probability=probabilities,
                                                    signals=test.apply(alerts.describe_signals, axis=1))
    replay = replay.merge(scored, on=["timestamp", "station"], how="left")
    replay["signals"] = replay["signals"].fillna("")
    return replay.sort_values(["timestamp", "station"]).reset_index(drop=True)


def run_pipeline(live: bool = False, threshold: float = ALERT_THRESHOLD, project_root: str | Path = PROJECT_ROOT,
                 console: bool = True) -> dict:
    root = Path(project_root)
    out = root / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    setup_logging(root / "logs" / "sentinel_pipeline_log.txt", console=console)
    started = time.perf_counter()
    settings = alerts.load_settings(root / ".env")
    mode = "LIVE" if live else "dry run"
    logger.info("pipeline %s started in %s mode with alert threshold %.2f", __version__, mode, threshold)
    try:
        # 1. Read and clean ------------------------------------------------------------------
        log = log_parser.load_log(root / "data" / "raw" / "sg_sensor_logs.txt")
        levels = log["level"].value_counts()
        logger.info("loaded %d log lines: %d INFO, %d WARNING, %d ERROR, %d CRITICAL", len(log), levels.get("INFO", 0),
                    levels.get("WARNING", 0), levels.get("ERROR", 0), levels.get("CRITICAL", 0))
        readings = log_parser.extract_readings(log)
        clean = cleaning.clean_readings(readings)

        # 2. Anomalies with the z-score ---------------------------------------------------------
        means, stds = anomalies.compute_baseline(clean)
        flagged = anomalies.flag_anomalies(anomalies.add_zscores(clean, means, stds))
        episodes = anomalies.find_episodes(flagged)
        for episode in episodes.itertuples():
            logger.warning("anomaly episode %d from %s to %s, %s, max |z| %.1f", episode.episode_id,
                           f"{episode.start:%d/%m %H:%M}", f"{episode.end:%d/%m %H:%M}", episode.reasons,
                           episode.max_abs_z, extra={"station": episode.station})
        logger.info("%d anomalous readings in %d episodes", int(flagged["is_anomaly"].sum()), len(episodes))

        # 3. Early-warning model ----------------------------------------------------------------
        dataset = features.build_dataset(flagged)
        train, test = model.time_split(dataset)
        X_train, X_test = train[features.FEATURE_COLUMNS], test[features.FEATURE_COLUMNS]
        forest = model.train_random_forest(X_train, train["target"])
        probabilities = forest.predict_proba(X_test)[:, 1]
        logistic = model.train_logistic_regression(X_train, train["target"])
        candidates = {
            "Random Forest": probabilities,
            "Logistic regression": logistic.predict_proba(X_test)[:, 1],
            "Rule: cloud cooling or lightning": model.rule_baseline(X_test),
        }
        results = {name: model.evaluate(test["target"], values, threshold) for name, values in candidates.items()}
        rf = results["Random Forest"]
        logger.info("random forest trained on %d rows (%d positive); test precision %.2f recall %.2f F1 %.2f ROC-AUC %.3f",
                    len(train), int(train["target"].sum()), rf["precision"], rf["recall"], rf["f1"], rf["roc_auc"])
        test_episodes = episodes[episodes["start"] >= TRAIN_END]
        scored_rows = test[["timestamp", "station"]].assign(probability=probabilities)
        leads = model.warning_lead_times(scored_rows, test_episodes, threshold)
        legacy = anomalies.first_alarm_for_episodes(test_episodes, anomalies.legacy_alarms(log))
        leads = leads.merge(legacy[["episode_id", "alarm_minus_start_min"]], on="episode_id", how="left")
        warned = int(leads["lead_time_min"].notna().sum())
        logger.info("model warned %d of %d test episodes, median %.0f minutes ahead", warned, len(leads),
                    leads["lead_time_min"].median() if warned else float("nan"))

        # 4. Alerts --------------------------------------------------------------------------------
        replay = build_replay(flagged, test, probabilities)
        alert_table = alerts.build_alerts(replay, threshold)
        if live and alerts.missing_live_settings(settings):
            logger.error("live mode needs these .env settings: %s - falling back to dry run",
                         ", ".join(alerts.missing_live_settings(settings)))
            live = False
        delivery = alerts.dispatch_alerts(alert_table, settings, out / "alerts_outbox.txt", out / "alerts_log.txt",
                                          live=live, max_live=MAX_LIVE_ALERTS)
        scored_alerts = alerts.score_alerts(alert_table, flagged)
        early = scored_alerts[scored_alerts["kind"] == "EARLY WARNING"]

        # 5. Outputs -------------------------------------------------------------------------------
        clean.to_csv(out / "clean_readings.csv", index=False)
        flagged[flagged["is_anomaly"]].to_csv(out / "anomaly_readings.csv", index=False)
        episodes.to_csv(out / "episodes.csv", index=False)
        test[["timestamp", "station", "target"]].assign(probability=probabilities.round(4)).to_csv(out / "predictions.csv", index=False)
        scored_alerts.to_csv(out / "alerts.csv", index=False)
        joblib.dump({"model": forest, "features": features.FEATURE_COLUMNS, "threshold": threshold}, out / "early_warning_model.joblib", compress=3)
        (out / "metrics.json").write_text(json.dumps({"threshold": threshold, "models": results,
                                                       "episodes_warned": warned, "test_episodes": int(len(leads))}, indent=2))
        importance = pd.Series(forest.feature_importances_, index=features.FEATURE_COLUMNS).sort_values(ascending=False)
        notes_file = root / "analyst_notes.md"
        context = {
            "threshold": threshold,
            "mode": "live" if live else "dry run (nothing sent)",
            "summary": {
                "log_lines": len(log), "errors": int(levels.get("ERROR", 0)), "criticals": int(levels.get("CRITICAL", 0)),
                "data_fixed": sum(clean.attrs.get("cleaning", {}).get(key, 0) for key in ("duplicates", "impossible", "stuck")),
                "episodes": len(episodes), "warned": warned, "test_episodes": len(leads),
                "median_lead": leads["lead_time_min"].median(),
                "rf_f1": rf["f1"], "rf_precision": rf["precision"], "rf_recall": rf["recall"],
                "alerts": len(alert_table), "early": len(early), "early_true": int(early["came_true"].sum()),
            },
            "timeline_html": charts.episode_timeline(episodes).to_html(full_html=False, include_plotlyjs=True),
            "dashboard_html": charts.station_dashboard(flagged, replay, alert_table, threshold).to_html(full_html=False, include_plotlyjs=False),
            "lead_table": leads.assign(start=leads["start"].dt.strftime("%d/%m %H:%M"))[
                ["episode_id", "station", "start", "readings", "reasons", "lead_time_min", "alarm_minus_start_min"]
            ].rename(columns={"lead_time_min": "lead time (min)", "alarm_minus_start_min": "old alarm (min)"}),
            "model_table": pd.DataFrame([{"model": name, **{key: value for key, value in values.items()
                                          if key in ("precision", "recall", "f1", "roc_auc", "average_precision", "warnings", "tp", "fp", "fn")}}
                                         for name, values in results.items()]),
            "importance_table": importance.head(8).round(3).rename_axis("feature").reset_index(name="importance"),
            "alert_summary": (f"{len(alert_table)} alerts ({len(early)} early warnings, {len(alert_table) - len(early)} anomaly alerts) "
                              f"after a 60-minute cooldown; {int(early['came_true'].sum())} early warnings were followed by an anomaly "
                              f"within 60 minutes. Delivery: {delivery['emails_sent']} e-mails, {delivery['whatsapp_sent']} WhatsApp messages."),
            "alert_table": scored_alerts.assign(time=scored_alerts["time"].dt.strftime("%d/%m %H:%M")),
            "notes_html": report.notes_to_html(notes_file.read_text(encoding="utf-8")) if notes_file.exists() else "",
        }
        (out / "report.html").write_text(report.build_report(context), encoding="utf-8")
        logger.info("report written to outputs/report.html")
        logger.info("pipeline finished in %.1f s: %d episodes, %d of %d test episodes warned, %d alerts",
                    time.perf_counter() - started, len(episodes), warned, len(leads), len(alert_table))
    except NotImplementedError as todo:
        logger.error("pipeline stopped - a TODO is not finished yet: %s", todo)
        raise
    except Exception as error:
        logger.critical("pipeline failed: %s: %s", type(error).__name__, error)
        raise
    finally:
        close_logging()
    return {"episodes": len(episodes), "warned": warned, "test_episodes": len(leads), "alerts": len(alert_table),
            "report": out / "report.html", "log": root / "logs" / "sentinel_pipeline_log.txt", "delivery": delivery}


def send_test_alert(live: bool, project_root: str | Path = PROJECT_ROOT) -> None:
    """Build one example alert; send it when live=True (checks your Gmail and Twilio set-up)."""
    root = Path(project_root)
    settings = alerts.load_settings(root / ".env")
    alert = {"time": pd.Timestamp.now().floor("min"), "station": "Changi", "kind": "EARLY WARNING", "probability": 0.87,
             "detail": "TEST - anomaly expected within 30 min: cloud tops cooled 52 C in 30 min"}
    subject, body = alerts.format_alert(alert)
    print(f"Subject: {subject}\n{body}\n")
    if not live:
        print("Dry run - nothing was sent. Add --live to send this test alert.")
        return
    missing = alerts.missing_live_settings(settings)
    if missing:
        print("Live sending needs these settings in .env: " + ", ".join(missing))
        return
    alerts.send_gmail(subject, body, settings)
    print(f"E-mail sent to {settings['ALERT_EMAIL_TO']}")
    print(f"WhatsApp sent, Twilio message id {alerts.send_whatsapp(body, settings)}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SG Weather Sentinel: anomalies, 30-minute early warnings and alerts.")
    parser.add_argument("--live", action="store_true", help=f"really send alerts (at most {MAX_LIVE_ALERTS}); needs .env")
    parser.add_argument("--threshold", type=float, default=ALERT_THRESHOLD, help=f"alert threshold (default {ALERT_THRESHOLD})")
    parser.add_argument("--test-alert", action="store_true", help="build one test alert (send it with --live) and stop")
    args = parser.parse_args(argv)
    if not 0 < args.threshold < 1:
        parser.error("--threshold must be between 0 and 1")
    try:
        if args.test_alert:
            send_test_alert(args.live)
            return 0
        result = run_pipeline(live=args.live, threshold=args.threshold)
    except NotImplementedError as todo:
        print(f"\nNot finished yet: {todo}\nRun `python check_progress.py` to see which TODOs are left.", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - show a short message; details are in the log
        print(f"\nFailed: {type(error).__name__}: {error}\nSee logs/sentinel_pipeline_log.txt", file=sys.stderr)
        return 1
    print(f"\nDone. {result['episodes']} anomaly episodes; {result['warned']}/{result['test_episodes']} test episodes warned "
          f"in advance; {result['alerts']} alerts.\n  Report: {result['report']}\n  Log:    {result['log']}")
    return 0
