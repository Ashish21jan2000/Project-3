"""Day 3 - Train and judge the 30-minute early-warning model.

TODO (Day 3): time_split, train_random_forest, evaluate
Provided:     train_logistic_regression, rule_baseline, warning_lead_times
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import ALERT_THRESHOLD, HORIZON_MINUTES, TRAIN_END


def time_split(dataset: pd.DataFrame, split_time: pd.Timestamp = TRAIN_END) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split by TIME, never at random: rows before `split_time` train the model, the rest test it.

    (A random split would let the model peek at the future: the readings 10 minutes apart are almost the same.)
    Return (train, test).
    """
    # HINT: train = dataset[dataset["timestamp"] < split_time]
    #       test = dataset[dataset["timestamp"] >= split_time]
    #       return train, test
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement time_split() in src/sentinel/model.py - follow the HINT comments, then run: python check_progress.py")


def train_random_forest(X_train: pd.DataFrame, y_train: pd.Series, random_state: int = 42) -> RandomForestClassifier:
    """Train a RandomForestClassifier and return it.

    Settings: n_estimators=300 trees, min_samples_leaf=3, class_weight="balanced" (anomalies are rare, so
    each one counts more), random_state=random_state (same result every run), n_jobs=-1 (use every CPU core).
    """
    # HINT: model = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, class_weight="balanced",
    #                                      random_state=random_state, n_jobs=-1)
    #       model.fit(X_train, y_train)
    #       return model
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement train_random_forest() in src/sentinel/model.py - follow the HINT comments, then run: python check_progress.py")


def evaluate(y_true, probabilities, threshold: float = ALERT_THRESHOLD) -> dict:
    """How good are the predictions? Return a dictionary with:

      precision, recall, f1   for the warnings  probability >= threshold
      roc_auc                 0.5 = coin flip, 1.0 = perfect ranking
      average_precision       area under the precision-recall curve (better than roc_auc for rare events)
      tp, fp, fn, tn          the four counts of the confusion matrix (as plain ints)
      warnings                number of warnings (tp + fp)

    When there is nothing to divide by, precision/recall/f1 are 0.0 (zero_division=0).
    """
    # HINT 1: y_true = np.asarray(y_true).astype(int)
    #         y_pred = (np.asarray(probabilities) >= threshold).astype(int)
    # HINT 2: precision_score(y_true, y_pred, zero_division=0)  - same for recall_score and f1_score
    #         roc_auc_score(y_true, probabilities)  and  average_precision_score(y_true, probabilities)
    # HINT 3: tp = int(((y_true == 1) & (y_pred == 1)).sum())  - and the same idea for fp, fn, tn
    # YOUR CODE HERE
    raise NotImplementedError("TODO: implement evaluate() in src/sentinel/model.py - follow the HINT comments, then run: python check_progress.py")


def train_logistic_regression(X_train: pd.DataFrame, y_train: pd.Series):
    """Provided: a simpler model to compare with - a straight-line (linear) decision boundary."""
    model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", max_iter=2000))
    model.fit(X_train, y_train)
    return model


def rule_baseline(features: pd.DataFrame) -> np.ndarray:
    """Provided: a hand-written forecaster's rule - warn when the cloud tops cooled by 20 C or more in
    30 minutes, or lightning was seen. Returns 1.0 (warn) or 0.0 like a probability."""
    warn = (features["cloud_top_change_30m"] <= -20) | (features["lightning_30m"] >= 1)
    return warn.astype(float).to_numpy()


def warning_lead_times(scored_rows: pd.DataFrame, episodes: pd.DataFrame, threshold: float = ALERT_THRESHOLD,
                       horizon_minutes: int = HORIZON_MINUTES) -> pd.DataFrame:
    """Provided: for each episode, how many minutes BEFORE its start did the model first warn?

    `scored_rows` needs timestamp, station and probability. A warning counts for an episode when it is in the
    `horizon_minutes` before the start. lead_time_min is NaN when there was no warning (a missed episode).
    """
    rows = []
    for episode in episodes.itertuples():
        before = scored_rows[(scored_rows["station"] == episode.station)
                             & (scored_rows["timestamp"] >= episode.start - pd.Timedelta(minutes=horizon_minutes))
                             & (scored_rows["timestamp"] < episode.start)]
        warned = before[before["probability"] >= threshold]
        first = warned["timestamp"].min() if len(warned) else pd.NaT
        rows.append({"episode_id": episode.episode_id, "first_warning": first,
                     "lead_time_min": (episode.start - first) / pd.Timedelta(minutes=1) if len(warned) else np.nan})
    return episodes.merge(pd.DataFrame(rows), on="episode_id", how="left")
