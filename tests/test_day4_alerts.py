"""Day 4 tests - alerts. No real message is ever sent: the network is replaced by fakes.

Run only these tests:   python -m pytest tests/test_day4_alerts.py -v
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from sentinel import alerts

SETTINGS = {
    "GMAIL_ADDRESS": "team@example.com", "GMAIL_APP_PASSWORD": "abcdefghijklmnop", "ALERT_EMAIL_TO": "duty@example.com",
    "TWILIO_ACCOUNT_SID": "AC123", "TWILIO_AUTH_TOKEN": "secret", "TWILIO_WHATSAPP_FROM": "whatsapp:+14155238886",
    "WHATSAPP_TO": "whatsapp:+6591234567",
}


def test_should_send_respects_the_cooldown():
    last_sent = {}
    start = pd.Timestamp("2026-11-12 05:00")
    assert alerts.should_send(last_sent, "Tuas", "EARLY WARNING", start, cooldown_minutes=60)
    assert last_sent == {("Tuas", "EARLY WARNING"): start}
    assert not alerts.should_send(last_sent, "Tuas", "EARLY WARNING", start + pd.Timedelta(minutes=50), 60)
    assert last_sent[("Tuas", "EARLY WARNING")] == start, "a blocked alert must not reset the clock"
    assert alerts.should_send(last_sent, "Tuas", "ANOMALY", start + pd.Timedelta(minutes=50), 60), "other kind"
    assert alerts.should_send(last_sent, "Changi", "EARLY WARNING", start, 60), "other station"
    assert alerts.should_send(last_sent, "Tuas", "EARLY WARNING", start + pd.Timedelta(minutes=60), 60)


def test_build_alerts_replays_in_time_order():
    times = pd.date_range("2026-11-12 05:00", periods=5, freq="10min")
    replay = pd.DataFrame({
        "timestamp": list(times) * 2,
        "station": ["Tuas"] * 5 + ["Changi"] * 5,
        "is_anomaly": [False, False, False, True, True] + [True, True, False, False, False],
        "anomaly_reason": ["", "", "", "rain_mm", "rain_mm"] + ["wind_kmh", "wind_kmh", "", "", ""],
        "max_abs_z": [0.5, 0.6, 0.7, 6.25, 5.0] + [4.0, 4.0, 1.0, 1.0, 1.0],
        "probability": [0.1, 0.45, 0.8, np.nan, np.nan] + [np.nan, np.nan, 0.2, 0.1, 0.1],
        "signals": ["", "cloud tops cooled 30 C in 30 min", "lightning", "", ""] + [""] * 5,
    })
    result = alerts.build_alerts(replay, threshold=0.3, cooldown_minutes=60)
    assert list(result.columns) == alerts.ALERT_COLUMNS
    assert list(zip(result["station"], result["kind"], result["time"])) == [
        ("Changi", "ANOMALY", times[0]), ("Tuas", "EARLY WARNING", times[1]), ("Tuas", "ANOMALY", times[3])]
    assert result["detail"].iloc[1] == "anomaly expected within 30 min: cloud tops cooled 30 C in 30 min"
    assert result["detail"].iloc[2] == "anomaly now: rain_mm (max |z| 6.2)"
    assert result["probability"].iloc[1] == 0.45 and np.isnan(result["probability"].iloc[2])


def test_format_alert_early_warning():
    alert = {"time": pd.Timestamp("2026-11-12 06:00"), "station": "Changi", "kind": "EARLY WARNING", "probability": 0.874,
             "detail": "anomaly expected within 30 min: cloud tops cooled 52 C in 30 min"}
    subject, body = alerts.format_alert(alert)
    assert subject == "[SG Sentinel] EARLY WARNING - Changi - 12/11/2026 06:00"
    lines = body.splitlines()
    assert lines[0] == "SG Weather Sentinel - EARLY WARNING"
    assert "Station: Changi (Lat 1.36 N, Long 103.99 E)" in lines
    assert "Time: 12/11/2026 06:00" in lines and "Probability: 0.87" in lines
    assert "Details: anomaly expected within 30 min: cloud tops cooled 52 C in 30 min" in lines
    assert lines[-1] == "Training exercise - simulated data, not an official warning."


def test_format_alert_anomaly_has_no_probability():
    alert = {"time": pd.Timestamp("2026-11-12 05:30"), "station": "Tuas", "kind": "ANOMALY", "probability": float("nan"),
             "detail": "anomaly now: wind_kmh,rain_mm (max |z| 8.6)"}
    subject, body = alerts.format_alert(alert)
    assert subject.startswith("[SG Sentinel] ANOMALY - Tuas")
    assert "Probability" not in body


class FakeSMTP:
    """Stands in for smtplib.SMTP_SSL and remembers what happened."""
    calls: dict = {}

    def __init__(self, host, port, timeout=None):
        FakeSMTP.calls = {"host": host, "port": port}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        FakeSMTP.calls["closed"] = True

    def login(self, user, password):
        FakeSMTP.calls["login"] = (user, password)

    def send_message(self, message):
        FakeSMTP.calls["message"] = message


def test_send_gmail_logs_in_with_the_app_password(monkeypatch):
    monkeypatch.setattr(alerts.smtplib, "SMTP_SSL", FakeSMTP)
    alerts.send_gmail("Test subject", "Test body", SETTINGS)
    calls = FakeSMTP.calls
    assert (calls["host"], calls["port"]) == ("smtp.gmail.com", 465)
    assert calls["login"] == ("team@example.com", "abcdefghijklmnop")
    message = calls["message"]
    assert (message["Subject"], message["From"], message["To"]) == ("Test subject", "team@example.com", "duty@example.com")
    assert message.get_content().strip() == "Test body"
    assert calls.get("closed"), "use `with` so the connection is closed"


def test_send_whatsapp_calls_the_twilio_api(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            captured["checked"] = True

        def json(self):
            return {"sid": "SM42"}

    def fake_post(url, data=None, auth=None, timeout=None):
        captured.update(url=url, data=data, auth=auth, timeout=timeout)
        return FakeResponse()

    monkeypatch.setattr(alerts.requests, "post", fake_post)
    assert alerts.send_whatsapp("Storm in 30 min", SETTINGS) == "SM42"
    assert captured["url"] == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    assert captured["data"] == {"From": "whatsapp:+14155238886", "To": "whatsapp:+6591234567", "Body": "Storm in 30 min"}
    assert captured["auth"] == ("AC123", "secret") and captured["timeout"]
    assert captured.get("checked"), "call raise_for_status() so that errors are not silent"


def test_dry_run_sends_nothing_and_writes_the_logs(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("a dry run must not send anything")

    monkeypatch.setattr(alerts, "send_gmail", forbidden)
    monkeypatch.setattr(alerts, "send_whatsapp", forbidden)
    table = pd.DataFrame([{"time": pd.Timestamp("2026-11-12 05:50"), "station": "Changi", "kind": "EARLY WARNING",
                           "probability": 0.48, "detail": "anomaly expected within 30 min: lightning"}])
    summary = alerts.dispatch_alerts(table, SETTINGS, tmp_path / "outbox.txt", tmp_path / "alerts_log.txt", live=False)
    assert summary["emails_sent"] == summary["whatsapp_sent"] == 0
    line = (tmp_path / "alerts_log.txt").read_text(encoding="utf-8").strip()
    assert line.startswith("000001 12/11/2026 05:50:00  WARNING : alert_service EARLY WARNING")
    assert line.endswith(". Loc : Changi, Lat: 1.36 deg N Log : 103.99 deg E"), "same format as the sensor log"
