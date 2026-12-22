"""Day 4 - Alerts by e-mail (Gmail) and WhatsApp (Twilio).

Two kinds of alert:
  EARLY WARNING  the model expects an anomaly at a station within 30 minutes (probability >= ALERT_THRESHOLD)
  ANOMALY        the z-score detector sees an anomaly now (the first reading of an episode)

Safety first: by default NOTHING is sent (dry run) - alerts are written to outputs/alerts_outbox.txt.
Live sending needs your own credentials in a .env file (never share or commit it) and sends at most
MAX_LIVE_ALERTS messages per run. Only send to phones and inboxes that agreed to receive them.

TODO (Day 4): should_send, build_alerts, format_alert, send_gmail, send_whatsapp
Provided:     load_settings, missing_live_settings, describe_signals, dispatch_alerts, score_alerts
"""
from __future__ import annotations

import logging
import os
import smtplib
import time
from email.message import EmailMessage
from pathlib import Path

import pandas as pd
import requests

from .config import (ALERT_COOLDOWN_MINUTES, ALERT_THRESHOLD, ENV_FILE, HORIZON_MINUTES, MAX_LIVE_ALERTS,
                     STATION_COORDS)
from .sentinel_log import format_line

logger = logging.getLogger("sentinel.alert_service")

ALERT_COLUMNS = ["time", "station", "kind", "probability", "detail"]
GMAIL_HOST, GMAIL_PORT = "smtp.gmail.com", 465
TWILIO_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
LIVE_KEYS = ["GMAIL_ADDRESS", "GMAIL_APP_PASSWORD", "ALERT_EMAIL_TO",
             "TWILIO_ACCOUNT_SID", "TWILIO_AUTH_TOKEN", "TWILIO_WHATSAPP_FROM", "WHATSAPP_TO"]


# ---------------------------------------------------------------------------------------------
# Provided helpers
# ---------------------------------------------------------------------------------------------
def load_settings(env_file: str | Path = ENV_FILE) -> dict[str, str]:
    """Provided: read KEY=VALUE lines from the .env file; real environment variables win."""
    settings = {"ALERT_MODE": "dry_run", "TWILIO_WHATSAPP_FROM": "whatsapp:+14155238886"}
    path = Path(env_file)
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip()] = value.strip().strip('"').strip("'")
    for key in [*LIVE_KEYS, "ALERT_MODE"]:
        if os.environ.get(key):
            settings[key] = os.environ[key]
    for key in ("TWILIO_WHATSAPP_FROM", "WHATSAPP_TO"):
        if settings.get(key) and not settings[key].startswith("whatsapp:"):
            settings[key] = "whatsapp:" + settings[key]
    return settings


def missing_live_settings(settings: dict[str, str]) -> list[str]:
    """Provided: the settings that live mode needs but that are empty or still the example values."""
    return [key for key in LIVE_KEYS if not settings.get(key) or "your" in settings[key].lower() or "xxxx" in settings[key].lower()]


def describe_signals(row) -> str:
    """Provided: plain-English reasons for an early warning, from the features of one row."""
    signals = []
    if row.get("cloud_top_change_30m", 0) <= -15:
        signals.append(f"cloud tops cooled {abs(row['cloud_top_change_30m']):.0f} C in 30 min")
    if row.get("lightning_30m", 0) >= 1:
        strikes = int(row["lightning_30m"])
        signals.append(f"{strikes} lightning strike{'' if strikes == 1 else 's'} in 30 min")
    if row.get("upstream_anomaly_60m", 0) >= 1:
        signals.append("storm already reported at a station to the west")
    if row.get("pressure_change_30m", 0) >= 0.6:
        signals.append(f"pressure rising {row['pressure_change_30m']:.1f} hPa in 30 min")
    if row.get("wind_change_30m", 0) >= 5:
        signals.append(f"wind picking up {row['wind_change_30m']:.0f} km/h in 30 min")
    return "; ".join(signals) or "unusual combination of readings"


# ---------------------------------------------------------------------------------------------
# TODOs
# ---------------------------------------------------------------------------------------------
def should_send(last_sent: dict, station: str, kind: str, when: pd.Timestamp,
                cooldown_minutes: int = ALERT_COOLDOWN_MINUTES) -> bool:
    """Alert fatigue is real: never send the same KIND of alert for the same STATION twice within
    `cooldown_minutes`.

    `last_sent` remembers when each (station, kind) was last sent, e.g. {("Changi", "ANOMALY"): Timestamp(...)}.
    If sending is allowed: record `when` in last_sent and return True. Otherwise return False (and change nothing).
    """
    # HINT 1: key = (station, kind)
    #         previous = last_sent.get(key)          (None when it was never sent)
    # HINT 2: if previous is not None and when - previous < pd.Timedelta(minutes=cooldown_minutes):
    #             return False
    # HINT 3: last_sent[key] = when
    #         return True
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement should_send() in src/sentinel/alerts.py - follow the HINT comments, then run: python check_progress.py")


def build_alerts(replay: pd.DataFrame, threshold: float = ALERT_THRESHOLD,
                 cooldown_minutes: int = ALERT_COOLDOWN_MINUTES) -> pd.DataFrame:
    """Replay the test days like a live system and decide which alerts to send.

    `replay` has one row per station every 10 minutes with: timestamp, station, is_anomaly, anomaly_reason,
    max_abs_z, probability (NaN while an anomaly is going on) and signals (text from describe_signals).

    Go through the rows in time order. For each row:
      * ANOMALY        when is_anomaly is True and the PREVIOUS reading of that station was not an anomaly
                       detail = f"anomaly now: {anomaly_reason} (max |z| {max_abs_z:.1f})"
      * EARLY WARNING  otherwise, when probability >= threshold
                       detail = f"anomaly expected within 30 min: {signals}"
    Keep an alert only when should_send() allows it (one `last_sent` dictionary for the whole replay).

    Return a DataFrame with the columns in ALERT_COLUMNS (probability is NaN for ANOMALY alerts).
    """
    ordered = replay.sort_values(["timestamp", "station"])
    previous = ordered.groupby("station")["is_anomaly"].shift(1, fill_value=False).astype(bool)
    # HINT 1: alerts = []  and  last_sent = {}
    # HINT 2: for row, was_anomaly in zip(ordered.itertuples(), previous):
    #             if row.is_anomaly and not was_anomaly:
    #                 kind, probability, detail = "ANOMALY", float("nan"), f"anomaly now: ..."
    #             elif row.probability >= threshold:          (NaN >= 0.3 is False, so ongoing anomalies are skipped)
    #                 kind, probability, detail = "EARLY WARNING", row.probability, f"anomaly expected within 30 min: ..."
    #             else:
    #                 continue
    #             if should_send(last_sent, row.station, kind, row.timestamp, cooldown_minutes):
    #                 alerts.append({"time": row.timestamp, "station": row.station, "kind": kind,
    #                                "probability": probability, "detail": detail})
    # HINT 3: return pd.DataFrame(alerts, columns=ALERT_COLUMNS)
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement build_alerts() in src/sentinel/alerts.py - follow the HINT comments, then run: python check_progress.py")


def format_alert(alert) -> tuple[str, str]:
    """Turn one alert (a row of build_alerts with time, station, kind, probability, detail) into
    (subject, body) for the e-mail. The body is also the WhatsApp text.

    subject:  "[SG Sentinel] EARLY WARNING - Changi - 12/11/2026 06:00"
    body (one item per line):
        SG Weather Sentinel - EARLY WARNING
        Station: Changi (Lat 1.36 N, Long 103.99 E)
        Time: 12/11/2026 06:00
        Probability: 0.87                         <- only for EARLY WARNING (2 decimals)
        Details: anomaly expected within 30 min: cloud tops cooled 52 C in 30 min
        Training exercise - simulated data, not an official warning.
    """
    # HINT 1: time_text = f"{alert['time']:%d/%m/%Y %H:%M}"
    #         lat, lon = STATION_COORDS[alert["station"]]
    # HINT 2: lines = [f"SG Weather Sentinel - {alert['kind']}", f"Station: {alert['station']} (Lat {lat:.2f} N, Long {lon:.2f} E)", ...]
    #         if alert["kind"] == "EARLY WARNING":
    #             lines.append(f"Probability: {alert['probability']:.2f}")
    # HINT 3: return subject, "\n".join(lines)
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement format_alert() in src/sentinel/alerts.py - follow the HINT comments, then run: python check_progress.py")


def send_gmail(subject: str, body: str, settings: dict[str, str]) -> None:
    """Send one e-mail through Gmail's SMTP server (smtp.gmail.com, port 465, SSL).

    settings: GMAIL_ADDRESS (sender), GMAIL_APP_PASSWORD (16-character App Password - NOT your normal
    password), ALERT_EMAIL_TO (receiver).
    """
    # HINT 1: message = EmailMessage()
    #         message["Subject"] = subject
    #         message["From"] = settings["GMAIL_ADDRESS"]
    #         message["To"] = settings["ALERT_EMAIL_TO"]
    #         message.set_content(body)
    # HINT 2: with smtplib.SMTP_SSL(GMAIL_HOST, GMAIL_PORT, timeout=20) as server:
    #             server.login(settings["GMAIL_ADDRESS"], settings["GMAIL_APP_PASSWORD"])
    #             server.send_message(message)
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement send_gmail() in src/sentinel/alerts.py - follow the HINT comments, then run: python check_progress.py")


def send_whatsapp(body: str, settings: dict[str, str]) -> str:
    """Send one WhatsApp message with Twilio's REST API and return the message id ("sid").

    POST to TWILIO_URL (fill in the account sid) with
        data = {"From": settings["TWILIO_WHATSAPP_FROM"], "To": settings["WHATSAPP_TO"], "Body": body}
        auth = (account sid, auth token)          <- HTTP basic authentication
    Both numbers look like "whatsapp:+6591234567". Raise an error when Twilio says no (raise_for_status).
    """
    # HINT 1: url = TWILIO_URL.format(sid=settings["TWILIO_ACCOUNT_SID"])
    # HINT 2: response = requests.post(url, data={...}, auth=(settings["TWILIO_ACCOUNT_SID"], settings["TWILIO_AUTH_TOKEN"]), timeout=20)
    # HINT 3: response.raise_for_status()
    #         return response.json()["sid"]
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement send_whatsapp() in src/sentinel/alerts.py - follow the HINT comments, then run: python check_progress.py")


# ---------------------------------------------------------------------------------------------
# Provided: sending, logging and scoring
# ---------------------------------------------------------------------------------------------
def dispatch_alerts(alerts: pd.DataFrame, settings: dict[str, str], outbox_file: str | Path, alert_log_file: str | Path,
                    live: bool = False, max_live: int = MAX_LIVE_ALERTS) -> dict:
    """Provided: write every alert to the outbox and the alert log; in live mode also send the first
    `max_live` alerts by e-mail and WhatsApp. Twilio's sandbox accepts one message every 3 seconds."""
    outbox_file, alert_log_file = Path(outbox_file), Path(alert_log_file)
    outbox_file.parent.mkdir(parents=True, exist_ok=True)
    summary = {"alerts": int(len(alerts)), "emails_sent": 0, "whatsapp_sent": 0, "failures": 0, "live": live}
    outbox_lines, log_lines = [], []
    for seq, alert in enumerate(alerts.to_dict("records"), start=1):
        subject, body = format_alert(alert)
        channels = []
        if live and seq <= max_live:
            try:
                send_gmail(subject, body, settings)
                summary["emails_sent"] += 1
                channels.append("e-mail")
            except Exception as error:  # noqa: BLE001 - report and carry on with the next channel
                summary["failures"] += 1
                logger.error("e-mail failed for %s: %s", alert["station"], type(error).__name__, extra={"station": alert["station"]})
            try:
                sid = send_whatsapp(body, settings)
                summary["whatsapp_sent"] += 1
                channels.append(f"WhatsApp {sid}")
                time.sleep(3)
            except Exception as error:  # noqa: BLE001
                summary["failures"] += 1
                logger.error("WhatsApp failed for %s: %s", alert["station"], type(error).__name__, extra={"station": alert["station"]})
        delivery = "sent by " + " and ".join(channels) if channels else "dry run, written to outbox"
        outbox_lines.append(f"===== {subject} =====\n{body}\n[{delivery}]\n")
        level = "CRITICAL" if alert["kind"] == "ANOMALY" else "WARNING"
        probability = "" if pd.isna(alert["probability"]) else f", probability {alert['probability']:.2f}"
        log_lines.append(format_line(seq, alert["time"], level, "alert_service",
                                     f"{alert['kind']} {alert['detail']}{probability} ({delivery})", alert["station"]))
    outbox_file.write_text("\n".join(outbox_lines), encoding="utf-8")
    alert_log_file.write_text("\n".join(log_lines) + ("\n" if log_lines else ""), encoding="utf-8")
    logger.info("%d alerts written to %s; %d e-mails and %d WhatsApp messages sent; %d failures",
                summary["alerts"], outbox_file.name, summary["emails_sent"], summary["whatsapp_sent"], summary["failures"])
    return summary


def score_alerts(alerts: pd.DataFrame, flagged: pd.DataFrame, within_minutes: int = 60) -> pd.DataFrame:
    """Provided: did each EARLY WARNING come true? True when the station had an anomaly within
    `within_minutes` after the warning. ANOMALY alerts are true by definition."""
    scored = alerts.copy()
    outcomes = []
    for alert in scored.itertuples():
        if alert.kind == "ANOMALY":
            outcomes.append(True)
            continue
        window = flagged[(flagged["station"] == alert.station)
                         & flagged["timestamp"].between(alert.time, alert.time + pd.Timedelta(minutes=within_minutes))]
        outcomes.append(bool(window["is_anomaly"].any()))
    scored["came_true"] = outcomes
    return scored
