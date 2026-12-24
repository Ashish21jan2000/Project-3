"""Does any message-derived column help predict a Day 2 anomaly 10-30 minutes ahead?

No future data: gaps are NOT filled (the project's fill_short_gaps looks ahead), a stuck probe is masked only from its 12th equal
reading on, and a log line stamped after step t (all event lines are) is first usable at step t+10 min.
Everything (z-score normal values, message types, groups, model) is fitted on training days only.
"""
import sys

from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

from common import *
from p_a_peg_ast import PegAst
from run_grouping import bm25, embed, type_words
from sentinel import config

SEEDS = range(10)
KEYS = ["station", "timestamp"]


def causal_grid(table):
    readings = table[table[READING_COLUMNS].notna().any(axis=1)].rename(columns={"location": "station"})
    readings = readings[["timestamp", "station", "source", *READING_COLUMNS]].reset_index(drop=True)
    readings = cleaning.mark_invalid_values(cleaning.remove_duplicates(readings))
    grid = cleaning.make_grid(readings)
    seen = grid[grid["temp_c"].notna()]
    change = seen.groupby("station")["temp_c"].transform(lambda s: s.ne(s.shift()).cumsum())
    run = seen.groupby([seen["station"], change]).cumcount() + 1
    grid.loc[run.index[run >= config.STUCK_MIN_READINGS], "temp_c"] = np.nan
    return grid


def flag(grid, until):
    past = grid[grid["timestamp"] < until].groupby("station")[config.GROUND_COLUMNS]
    mean, sd = past.mean(), past.std()
    z = pd.DataFrame({c: (grid[c] - grid["station"].map(mean[c])) / grid["station"].map(sd[c]) for c in config.GROUND_COLUMNS})
    return z.abs().ge(config.Z_THRESHOLD).any(axis=1)


def base_features(grid):
    g, by = grid, grid.groupby("station")
    x = g[READING_COLUMNS].copy()
    for c, n in {"temp_c": "temp", "humidity_pct": "humidity", "pressure_hpa": "pressure", "wind_kmh": "wind", "cloud_top_c": "cloud_top"}.items():
        x[f"{n}_change_30m"] = g[c] - by[c].shift(3)
    x["lightning_30m"] = by["lightning"].transform(lambda s: s.rolling(3, min_periods=1).sum())
    x["rain_60m"] = by["rain_mm"].transform(lambda s: s.rolling(6, min_periods=1).sum())
    hour = g["timestamp"].dt.hour + g["timestamp"].dt.minute / 60
    x["hour_sin"], x["hour_cos"] = np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24)
    recent = g.pivot(index="timestamp", columns="station", values="now").astype(float).rolling(6, min_periods=1).max()
    west = {s: recent[config.STATIONS[:i]].max(axis=1) if i else recent[s] * 0 for i, s in enumerate(config.STATIONS)}
    x["upstream_anomaly_60m"] = [west[s].at[t] for s, t in zip(g["station"], g["timestamp"])]
    return x


def counts(events, grid, column, prefix):
    """Per station and step: how many lines of each kind arrived in the last 30 minutes."""
    wide = events.groupby(["station", "available", column]).size().unstack(fill_value=0)
    wide = wide.reindex(pd.MultiIndex.from_frame(grid[KEYS].rename(columns={"timestamp": "available"})), fill_value=0)
    wide = wide.groupby(level="station").transform(lambda s: s.rolling(3, min_periods=1).sum())
    return pd.DataFrame(wide.to_numpy(float), index=grid.index, columns=[f"{prefix}{c}" for c in wide.columns])


def experiment(table, train_end, test_end, name):
    grid = causal_grid(table)
    grid = grid[grid["timestamp"] < test_end].reset_index(drop=True)
    grid["now"] = flag(grid, train_end)
    future = [grid.groupby("station")["now"].shift(-k, fill_value=False).astype(bool) for k in (1, 2, 3)]
    target = (future[0] | future[1] | future[2]).astype(int)

    events = table[table["status"].ne("rejected")].rename(columns={"location": "station"})
    events = events[~events["message_type"].str.endswith("| readings")].copy()
    events["available"] = events["timestamp"].dt.ceil("10min")
    known = sorted(events.loc[events["available"] < train_end, "message_type"].unique())
    events["type"] = events["message_type"].where(events["message_type"].isin(known), "NEW TYPE")
    docs = [type_words(t) for t in known]
    groups = {}
    for tag, x in (("bm25", bm25(docs)), ("embed", embed([" ".join(d) for d in docs]))):
        groups[tag] = dict(zip(known, KMeans(9, n_init=10, random_state=42).fit_predict(x)))
        events[tag] = events["type"].map(groups[tag]).fillna(-1).astype(int)
    share = events.loc[events["available"] < train_end, "type"].value_counts(normalize=True)
    events["rarity"] = -np.log(events["type"].map(share).fillna(share.min()))

    base = base_features(grid)
    rare = events.groupby(["station", "available"])["rarity"].sum()
    rare = rare.reindex(pd.MultiIndex.from_frame(grid[KEYS]), fill_value=0)
    rare = pd.DataFrame({"rarity_30m": rare.groupby(level=0).transform(lambda s: s.rolling(3, min_periods=1).sum()).to_numpy()}, index=grid.index)
    extra = {"readings only": None, "+ level counts (no algorithm)": counts(events, grid, "level", "level_"),
             "+ message-type counts (PEG/AST or miner)": counts(events, grid, "type", "type_"),
             "+ 9 BM25 groups": counts(events, grid, "bm25", "bm25_"), "+ 9 embedding groups": counts(events, grid, "embed", "embed_"),
             "+ rarity score": rare}
    rng = np.random.default_rng(0)
    typed = extra["+ message-type counts (PEG/AST or miner)"]
    extra["+ shuffled message-type counts (placebo)"] = typed.iloc[rng.permutation(len(typed))].set_index(typed.index)
    extra["message-type counts ONLY"] = typed
    same_step = events.assign(available=events["timestamp"].dt.floor("10min"))
    extra["+ message-type counts, usable within the same step"] = counts(same_step, grid, "type", "now_")

    keep = ~grid["now"] & base.notna().all(axis=1)
    train, test = keep & (grid["timestamp"] < train_end - pd.Timedelta(minutes=30)), keep & (grid["timestamp"] >= train_end)
    test_rows = grid.loc[test, KEYS]
    start = grid["now"] & ~grid.groupby("station")["now"].shift(1, fill_value=False).astype(bool) & (grid["timestamp"] >= train_end)
    last = grid[grid["now"]].groupby("station")["timestamp"].diff()
    start &= ~(last.reindex(grid.index) <= pd.Timedelta(minutes=20))
    episodes = grid.loc[start, KEYS]
    print(f"{name}: train {int(train.sum())} rows ({int(target[train].sum())} positive), test {int(test.sum())} rows ({int(target[test].sum())} positive), "
          f"{len(episodes)} test episodes; {len(known)} event types learned, {int((events.loc[events.available >= train_end, 'type'] == 'NEW TYPE').sum())} test lines of a new type", flush=True)
    rows, curves = [], {}
    for label, add in extra.items():
        x = add if label.endswith("ONLY") else base if add is None else base.join(add)
        x = x.astype(float)
        for seed in SEEDS:
            model = RandomForestClassifier(300, min_samples_leaf=3, class_weight="balanced", random_state=seed, n_jobs=-1)
            p = model.fit(x[train], target[train]).predict_proba(x[test])[:, 1]
            curves.setdefault(label, []).append(p)
            hit = test_rows[p >= config.ALERT_THRESHOLD]
            warned = sum(((hit["station"] == e.station) & hit["timestamp"].between(e.timestamp - pd.Timedelta(minutes=30), e.timestamp, inclusive="left")).any()
                         for e in episodes.itertuples())
            row = {"split": name, "features": label, "seed": seed, "columns": x.shape[1], "average_precision": average_precision_score(target[test], p),
                   "roc_auc": roc_auc_score(target[test], p), "f1_at_0.30": f1_score(target[test], p >= config.ALERT_THRESHOLD), "episodes_warned": warned}
            for k in (1, 2, 3):
                row[f"ap_t+{k}0"] = average_precision_score(future[k - 1][test], p)
            rows.append(row)
    # Uncertainty from having few storms: resample 6-hour blocks of time (all stations together), using the seed-average forecast.
    block = ((test_rows["timestamp"] - train_end) // pd.Timedelta(hours=6)).to_numpy()
    y, base_p = target[test].to_numpy(), np.mean(curves["readings only"], axis=0)
    picks = [np.concatenate([np.flatnonzero(block == b) for b in rng.choice(np.unique(block), len(np.unique(block)))]) for _ in range(1000)]
    picks = [i for i in picks if 0 < y[i].sum() < len(i)]
    ranges = []
    for label in extra:
        p = np.mean(curves[label], axis=0)
        gain = [average_precision_score(y[i], p[i]) - average_precision_score(y[i], base_p[i]) for i in picks]
        ranges.append({"split": name, "features": label, "ap_gain_low": np.quantile(gain, .025), "ap_gain_high": np.quantile(gain, .975)})
    return rows, ranges


if __name__ == "__main__":
    table = to_table(PegAst().fit(raw_lines()).parse(raw_lines()))
    grid = causal_grid(table)
    check = load_checkpoint("day2_flagged_readings").sort_values(KEYS).reset_index(drop=True)
    mine = flag(grid.sort_values(KEYS).reset_index(drop=True), config.TRAIN_END)
    print("Day 2 flags that differ from the checkpoint because gaps are not filled:", int((mine != check["is_anomaly"]).sum()), "of", len(check))
    day = pd.Timestamp
    rows, ranges = [], []
    for a, b, n in ((day("2026-11-11"), day("2026-11-15"), "train 1-10, test 11-14 Nov"), (day("2026-11-08"), day("2026-11-11"), "train 1-7, test 8-10 Nov")):
        r, g = experiment(table, a, b, n)
        rows += r
        ranges += g
    raw = pd.DataFrame(rows)
    raw.to_csv(WORK / "results_prediction_seeds.csv", index=False)
    s = raw.groupby(["split", "features"], sort=False).agg(columns=("columns", "first"), ap=("average_precision", "mean"), ap_sd=("average_precision", "std"),
                                                          roc_auc=("roc_auc", "mean"), f1=("f1_at_0.30", "mean"), warned=("episodes_warned", "mean"),
                                                          ap_t10=("ap_t+10", "mean"), ap_t20=("ap_t+20", "mean"), ap_t30=("ap_t+30", "mean")).reset_index()
    wide = raw.pivot(index=["split", "seed"], columns="features", values="average_precision")
    s["seeds_better_than_base"] = [int((wide.loc[a, b] > wide.loc[a, "readings only"]).sum()) for a, b in zip(s["split"], s["features"])]
    s = s.merge(pd.DataFrame(ranges), on=["split", "features"])
    s.round(4).to_csv(WORK / "results_prediction.csv", index=False)
    print(s.round(3).to_string(index=False))
