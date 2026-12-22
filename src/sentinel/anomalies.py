"""Day 2 - Find anomalies with the z-score.

    z = (x - mean) / standard deviation

"How many standard deviations is this reading away from what is normal for this station?"
Normal = the mean and standard deviation of each station during the HISTORY period (1-10 Nov, before TRAIN_END).
A reading is an anomaly when ANY of the ground variables (temperature, humidity, pressure, wind, rain) has
|z| >= 3. Neighbouring anomalous readings of one station form an EPISODE.

TODO (Day 2): compute_baseline, add_zscores, flag_anomalies, find_episodes
Provided:     z_column, legacy_alarms, first_alarm_for_episodes
"""
from __future__ import annotations

import pandas as pd

from .config import GROUND_COLUMNS, TRAIN_END, Z_THRESHOLD

EPISODE_COLUMNS = ["episode_id", "station", "start", "end", "readings", "max_abs_z", "reasons"]


def z_column(column: str) -> str:
    """Provided: name of the z-score column, e.g. "temp_c" -> "z_temp_c"."""
    return f"z_{column}"


def compute_baseline(clean: pd.DataFrame, until: pd.Timestamp = TRAIN_END) -> tuple[pd.DataFrame, pd.DataFrame]:
    """What is "normal"? Mean and standard deviation of every GROUND column, per station, using only the
    rows BEFORE `until` (the history period).

    Return (means, stds): two DataFrames with one row per station and one column per GROUND column.
    Use the sample standard deviation (pandas' default, ddof=1). NaN values are skipped automatically.
    """
    # HINT 1: history = clean[clean["timestamp"] < until]
    # HINT 2: means = history.groupby("station")[GROUND_COLUMNS].mean()
    #         stds = history.groupby("station")[GROUND_COLUMNS].std()
    # HINT 3: return means, stds
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement compute_baseline() in src/sentinel/anomalies.py - follow the HINT comments, then run: python check_progress.py")


def add_zscores(clean: pd.DataFrame, means: pd.DataFrame, stds: pd.DataFrame) -> pd.DataFrame:
    """Add one z-score column per GROUND column (names from z_column(), e.g. "z_rain_mm"):

        z = (value - mean of that station) / standard deviation of that station

    Work on a copy. A missing value gives a missing z-score (NaN).
    """
    # HINT 1: scored = clean.copy()
    # HINT 2: .map() looks up each row's station in a Series that is indexed by station:
    #         for column in GROUND_COLUMNS:
    #             mean = scored["station"].map(means[column])
    #             std = scored["station"].map(stds[column])
    #             scored[z_column(column)] = (scored[column] - mean) / std
    # HINT 3: return scored
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement add_zscores() in src/sentinel/anomalies.py - follow the HINT comments, then run: python check_progress.py")


def flag_anomalies(scored: pd.DataFrame, threshold: float = Z_THRESHOLD) -> pd.DataFrame:
    """Add three columns:

      is_anomaly      True when at least one z-score column has |z| >= threshold
      max_abs_z       the largest |z| of the row (NaN when every z-score is missing)
      anomaly_reason  the GROUND columns with |z| >= threshold, joined with ","  e.g. "wind_kmh,rain_mm"
                      ("" for normal rows)
    """
    z_columns = [z_column(column) for column in GROUND_COLUMNS]
    # HINT 1: flagged = scored.copy()
    #         extreme = flagged[z_columns].abs() >= threshold        (a True/False table; NaN gives False)
    # HINT 2: flagged["is_anomaly"] = extreme.any(axis=1)
    #         flagged["max_abs_z"] = flagged[z_columns].abs().max(axis=1)
    # HINT 3: one text per row with the names of the extreme columns:
    #         flagged["anomaly_reason"] = [",".join(column for column, hit in zip(GROUND_COLUMNS, row) if hit)
    #                                      for row in extreme.to_numpy()]
    # HINT 4: return flagged
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement flag_anomalies() in src/sentinel/anomalies.py - follow the HINT comments, then run: python check_progress.py")


def find_episodes(flagged: pd.DataFrame, max_gap_minutes: int = 20) -> pd.DataFrame:
    """Group anomalous readings into episodes: one episode = anomalous readings of ONE station that are at
    most `max_gap_minutes` apart.

    Return one row per episode with the columns in EPISODE_COLUMNS:
      episode_id  1, 2, 3 ... in order of start time
      station, start, end   first and last anomalous reading
      readings    number of anomalous readings
      max_abs_z   largest |z| in the episode
      reasons     every variable that was extreme at least once, sorted and joined with ","  e.g. "rain_mm,wind_kmh"
    """
    anomalies = flagged[flagged["is_anomaly"]].sort_values(["station", "timestamp"]).copy()
    if anomalies.empty:
        return pd.DataFrame(columns=EPISODE_COLUMNS)
    # HINT 1: time since the previous anomalous reading of the same station (NaT for its first one):
    #         gap = anomalies.groupby("station")["timestamp"].diff()
    # HINT 2: a new episode starts at a station's first anomaly or after a long gap; cumsum() numbers them:
    #         anomalies["episode"] = (gap.isna() | (gap > pd.Timedelta(minutes=max_gap_minutes))).cumsum()
    # HINT 3: episodes = anomalies.groupby("episode").agg(
    #             station=("station", "first"), start=("timestamp", "min"), end=("timestamp", "max"),
    #             readings=("timestamp", "size"), max_abs_z=("max_abs_z", "max"),
    #             reasons=("anomaly_reason", lambda texts: ",".join(sorted({name for text in texts for name in text.split(",") if name}))))
    # HINT 4: episodes = episodes.sort_values(["start", "station"]).reset_index(drop=True)
    #         episodes.insert(0, "episode_id", range(1, len(episodes) + 1))
    #         return episodes[EPISODE_COLUMNS]
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement find_episodes() in src/sentinel/anomalies.py - follow the HINT comments, then run: python check_progress.py")


def legacy_alarms(log: pd.DataFrame) -> pd.DataFrame:
    """Provided: the WARNING and CRITICAL weather alarms written by the stations' old fixed-threshold system."""
    alarms = log[log["level"].isin(["WARNING", "CRITICAL"])]
    return alarms.rename(columns={"location": "station"})[["timestamp", "station", "level", "source", "message"]].reset_index(drop=True)


def first_alarm_for_episodes(episodes: pd.DataFrame, alarms: pd.DataFrame, before_minutes: int = 60) -> pd.DataFrame:
    """Provided: for each episode, the first legacy alarm of the same station between `before_minutes`
    before the episode start and its end. `alarm_minus_start_min` < 0 means the alarm came BEFORE the start."""
    rows = []
    for episode in episodes.itertuples():
        window = alarms[(alarms["station"] == episode.station)
                        & alarms["timestamp"].between(episode.start - pd.Timedelta(minutes=before_minutes), episode.end)]
        first = window.sort_values("timestamp").head(1)
        rows.append({
            "episode_id": episode.episode_id,
            "first_alarm": first["timestamp"].iloc[0] if len(first) else pd.NaT,
            "first_alarm_level": first["level"].iloc[0] if len(first) else "",
            "first_alarm_message": first["message"].iloc[0] if len(first) else "",
        })
    matched = episodes.merge(pd.DataFrame(rows), on="episode_id", how="left")
    matched["alarm_minus_start_min"] = (matched["first_alarm"] - matched["start"]) / pd.Timedelta(minutes=1)
    return matched
