# Day 1 Track B report (2026-12-23)

## 1. Goal
Use BM25, Louvain and KMeans (instructor's requirement) to turn the sensor logs into a table for later days.

## 2. Data
- 24,747 log lines: INFO 24,155, WARNING 385, ERROR 92, CRITICAL 115.
- 29 distinct message types once numbers are removed.
- Output grid: 6 stations x 14 days x 144 ten-minute steps = 12,096 rows.
- BM25 settings throughout: k1 = 1.5, b = 0.75.

## 3. What we tried

### 3.1 Hand labels
The 29 message types were labelled WEATHER_EVENT, SENSOR_FAULT, STATION_STATUS or READING. These are our own judgement, not verified truth.

### 3.2 BM25 on the message types
102 terms, reduced by SVD to 10 numbers per message type, keeping 59.3% of the variation.

### 3.3 Louvain on the message types
Thresholds 0.10 to 0.60 tested. Best at 0.50: 9 groups, agreement with our labels 0.26 (adjusted Rand index, 1.0 is perfect). 25 of 29 match their group's majority label.

### 3.4 KMeans on the message types
4 groups: -0.02. 9 groups: 0.23. Silhouette from 2 to 10 groups was highest at 9 (0.38).

### 3.5 v1: every log line, with value bands
268 distinct texts. KMeans (9) put 24,053 lines (97%) in one group. Louvain (threshold 0.50) made 6 groups, the largest with 12,006 lines. Rain and lightning quartiles were all zero.

### 3.6 v2: nearest-neighbour Louvain on lines
Fitted on 1-10 Nov; rain and lightning became zero/non-zero flags. KMeans largest group 35%. Louvain made 121 groups, too many to use. Possible cause (not tested): many identical lines split the graph.

### 3.7 v3: message families and window states (chosen)
- Readings come from the Day 1 clean table.
- Each line is counted under one of the 9 Louvain families from 3.3.
- KMeans groups the 10-minute windows by the message types in them, weighted by BM25, fitted on 1-10 Nov. k = 10 had the highest silhouette (0.98).
- Output: outputs/track_b_windows_v3.csv.

## 4. The nine families
| Family | Message types | Content |
|---|---|---|
| 1 | 1, 17, 18, 23, 29 | Temperature and pressure messages, stuck probe |
| 2 | 2, 15, 24, 25 | Heavy rain, lightning, routine reading, wind gust |
| 3 | 3, 6-11 | Pressure rise, flash-flood rain, critical pressure |
| 4 | 4, 5, 28 | Invalid sensor values |
| 5 | 12, 13, 27 | Connection lost, restored, failed |
| 6 | 14, 16, 20, 21 | Satellite messages |
| 7 | 19 | Health check passed |
| 8 | 22 | Packet loss |
| 9 | 26 | Probe maintenance |

## 5. Window states
| State | Windows | Main extra message |
|---|---|---|
| 0 | 11,629 | None, mostly routine |
| 1 | 84 | Health check passed |
| 2 | 48 | Packet loss |
| 3 | 138 | High-pressure pattern |
| 4 | 52 | Heavy rain |
| 5 | 18 | Satellite data delayed |
| 6 | 47 | Lightning |
| 7 | 36 | High temperature |
| 8 | 18 | Satellite feed restored |
| 9 | 26 | Mostly rapid pressure rise |

## 6. What we infer
- The logs are very regular, so plain parsing reads the numbers. The algorithms only add summaries of which messages appeared.
- Grouping by shared wording is not the same as grouping by meaning.
- Routine lines dominate every line-level or window-level result.
- A high silhouette is not proof of quality: 96% of windows are in state 0.
- window_state is not an alarm: 150 of 515 windows with a WARNING, ERROR or CRITICAL line (29%) are in state 0. Keep the level and family counts.
- We have not tested whether any Track B column improves prediction.

## 7. Limitations
- 63 windows hold readings filled using later data (column has_interpolated).
- The families use a threshold chosen with our own labels, and were built from message types across all 14 days.
- k = 10 was the largest value tried, so it is not a proven number of states.
- The message type list came from Downloads/log_templates.csv, outside the project.
- No script is saved yet, so v3 cannot be rebuilt from the project.

## 8. Data quality finding
15 lines marked INFO hold impossible values:
- Humidity 999%: lines 1525, 5869, 7356, 8882, 14149, 18031
- Pressure 0.0 hPa: lines 3844, 5316, 6851, 13266, 14545, 17712
- Temperature -99.9 C: lines 7239, 8615, 17759

## 9. Open questions for the instructor
- Is the unit log lines or station-time windows?
- Why Louvain, and what output columns are expected?
- Should the 15 lines above be ERROR?

## 10. Next steps
1. Save a script that rebuilds v3 and confirm it matches.
2. Day 2: z-score anomaly detection.
3. Day 3: compare the model with and without the Track B columns.

## Appendix: dated working log

Note: The opening plan below is the original one and was partly superseded.

# Day 1 Track B: observations and plan

Purpose: record what we observe at each step so every point can be checked again later. Add new entries at the bottom under a dated heading. Do not delete old entries; mark them confirmed or disproved instead.

## Steps and logic

Track B turns the raw log into a table that Day 2 can use. Each step feeds the next.

1. **Hand labels (done).** Label each of the 29 templates by hand as WEATHER_EVENT, SENSOR_FAULT, STATION_STATUS, or READING. Logic: a blind human reference that the algorithms are checked against. Output: `outputs/hand_labels.csv`.
2. **BM25 vectors (done).** Turn each template's words into weights (BM25), then compress to 10 numbers per template with SVD. Logic: algorithms need numbers, not text; BM25 weights distinctive words and SVD keeps the main patterns. Output: `outputs/bm25_vectors.csv`, `outputs/bm25_vocabulary.csv`.
3. **Louvain threshold sweep (next).** Connect two templates when their cosine similarity is at least the threshold (0.1 to 0.6), run Louvain communities, and score each result against the hand labels with adjusted Rand index. Logic: the threshold controls how similar templates must be to share a group; we pick the value that best agrees with the hand labels. Output: `outputs/louvain_sweep.csv`.
4. **KMeans comparison.** Cluster the same vectors with KMeans and score against the hand labels the same way. Logic: a second method on the same input, to check whether Louvain's result is a property of the data or of one algorithm. Output: `outputs/kmeans_sweep.csv`.
5. **Choose the method and threshold.** Rule: highest adjusted Rand index; if tied, fewer communities. Logic: a rule set before looking at results avoids picking the answer we like. Output: chosen setting recorded here.
6. **Map lines to clusters.** Assign each raw log line to its template's cluster, then aggregate to station × 10-minute windows using the any_weather_event rule (a window is WEATHER_EVENT if any line in it is). Logic: Day 2 needs one row per station and time, so the algorithm output becomes the table. Output: `outputs/log_labels.csv` with `hand_label` and `louvain_cluster`.
7. **Cross-check counts.** Expect 24,747 lines, 24,051 readings, and 12,096 windows (6 stations × 14 days × 144 steps). Logic: confirms no lines were lost or duplicated in the mapping.

## Step 2 observations (BM25)

- Output: 29 template rows, 10 dimensions, 102 vocabulary terms, no NaN values.
- Settings: k1 = 1.5, b = 0.75, IDF = ln((N - df + 0.5)/(df + 0.5) + 1), N = 29; tokens are lowercased words, `NUM` removed, words under 2 characters dropped; SVD with 10 components, random_state = 42.
- Template 8's nearest are 11 (0.99999994), 9 (0.999414), 10 (0.998111). Expected: all are CRITICAL pressure templates.
- Template 24 (routine station reading, READING) has nearest neighbour template 25 (strong wind gust, WEATHER_EVENT) at 0.915587. The labels differ, so this may be a false match. Note: 0.916 is a high cosine score; the concern is meaning, not size. Hypothesis, not confirmed: shared common words and template length drive it.
- SVD keeps 59.3% of the variation (cumulative explained variance 0.5931); about 41% is lost.
- Neighbour checks show the vectors look sensible overall. They do not prove the groups are right; step 3 is the real test.

## Open items to confirm later

- [x] Step 3: list shared terms and weights for templates 24 and 25 to test the hypothesis above. Confirmed complete; common boilerplate does not dominate.
- [x] Step 3: check whether Louvain groups 24 with 25 at any threshold from 0.1 to 0.6. Confirmed: they group together at every tested threshold.
- [ ] Step 3 or later: check whether 10 SVD components are enough (compare with 15 or 20).
- [ ] Ask the instructor whether `bm25_templates.csv` from the handoff note is required.

## Log entries

<!-- Add a dated entry for each new observation below this line. -->

### 2026-12-23 — Step 3: Louvain sweep and shared terms

- Sweep: thresholds 0.10–0.60 by 0.05; best threshold 0.50, ARI 0.259053543657, with 9 communities. It is the unique highest ARI, so the fewer-communities tie-breaker was not needed.
- Templates 24 and 25 are in the same community at every tested threshold, 0.10 through 0.60, including 0.50.
- Only four tokens are shared: `wind` (2.342364 / 2.839605), `km` (2.025193 / 2.455104), `source` (0.455696 / 0.552431), and `file` (0.015843 / 0.019206). `in` is absent. The `wind` and `km` BM25-weight products account for about 97.9% of the shared-token dot product. Shared lexical overlap is supported, but boilerplate such as `source_file` does not dominate; template-length effects were not isolated.
- Outputs: `outputs/louvain_sweep.csv` and `outputs/t24_t25_shared_terms.csv`.

### 2026-12-23 — Louvain 0.50 per-community label check

- Rebuilt the weighted cosine graph at threshold 0.50. The precheck passed: 9 communities and ARI 0.259053543656965 (the saved sweep value rounded to 0.259053543657).
- Overall majority-label agreement is 25/29 templates (0.862069, or 86.21%).
- C1: templates 1, 17, 18, 23, 29; WEATHER_EVENT 4/5, share 0.80; mixed with SENSOR_FAULT.
- C2: templates 2, 15, 24, 25; WEATHER_EVENT 3/4, share 0.75; mixed with READING.
- C3: templates 3, 6, 7, 8, 9, 10, 11; WEATHER_EVENT 7/7, share 1.00; pure.
- C4: templates 4, 5, 28; SENSOR_FAULT 3/3, share 1.00; pure.
- C5: templates 12, 13, 27; STATION_STATUS 3/3, share 1.00; pure.
- C6: templates 14, 16, 20, 21; STATION_STATUS 2/4, share 0.50; mixed with READING and WEATHER_EVENT, the most mixed community (three labels).
- C7: template 19; STATION_STATUS 1/1, share 1.00; singleton.
- C8: template 22; STATION_STATUS 1/1, share 1.00; singleton.
- C9: template 26; STATION_STATUS 1/1, share 1.00; singleton.
- Output: `outputs/louvain_0.50_communities.csv`.

**Date: 2026-12-23**

### Louvain group interpretation (threshold 0.50, seed 42)

Method: Louvain groups templates by shared wording (cosine similarity links at or above 0.50), not by meaning. Results are judged by reading each group, not by the score alone.

- Clean groups: community 3 (rain and pressure alerts: 3, 6 to 11); community 4 (invalid values: 4, 5, 28); community 5 (connection status: 12, 13, 27). Labels agree on every member.
- Mixed group, community 1 (temperature and pressure readings plus a stuck probe: 1, 17, 18, 23, 29). Template 29 is a sensor fault sitting with readings because of shared temperature wording. Mismatch confirmed by reading.
- Mixed group, community 2 (rain, lightning, wind, routine reading: 2, 15, 24, 25). Template 24 joins because it includes a wind field (wind 0.3 to 54.5 in the raw log). Group is about measured quantities, not only severe weather.
- Mixed group, community 6 (satellite messages: 14, 16, 20, 21). Hypothesis, not yet confirmed: the algorithm groups by data source (satellite wording), while our labels group by meaning. Template 16 is labelled WEATHER_EVENT but uses satellite wording. To check against the raw log source for template 16.
- Leftovers, communities 7, 8, 9 (19, 22, 26). Each is a station-status template with no link at 0.50. Not real categories.
- Summary: 25 of 29 templates (86.2%) match their community's majority label. The 86% figure does not penalise the leftovers or the mixed groups.

### Decision on method order

- Next method is KMeans (step 4), chosen because it is required by the instructor and works differently from Louvain (distance to centres, not links).
- k fixed in advance: k = 4 (number of hand labels) and k = 9 (Louvain's count). Same vectors, same labels, same adjusted Rand index scoring.
- Other methods (agglomerative clustering) only if KMeans is unclear. No method is tried until one matches the labels.
- The table decision (algorithm output vs hand labels) is still open and will not be made until KMeans results are in.

### New open items

- [ ] Step 4: run KMeans with k = 4 and k = 9; record ARI and per-cluster reading.
- [ ] Check template 16's raw-log source file (satellite or station) to test the data-source hypothesis for community 6.
- [ ] Decide how to use algorithm output in the table, after step 4 results (see the options recorded in chat: algorithm groups as-is, hand labels for uncertain rows, or raise with instructor).

### 2026-12-23 — Step 4: KMeans comparison

- Fixed runs used KMeans `n_init=10`, `random_state=42` for each k from 2 through 10. Inertia / silhouette: k=2 508.296721 / 0.224002; k=3 447.132677 / 0.191450; k=4 373.387729 / 0.179783; k=5 319.830221 / 0.237985; k=6 261.733488 / 0.270139; k=7 198.492990 / 0.308085; k=8 151.679984 / 0.340931; k=9 116.298447 / 0.379459; k=10 82.323161 / 0.363534.
- Label scores: k=4 ARI −0.015974 (inertia 373.387729); k=9 ARI 0.230308 (inertia 116.298447). k was not selected by either score: k=4 and k=9 were fixed beforehand.
- Mixed clusters: k=4 cluster 0 has WEATHER_EVENT 7/17 (0.412); cluster 3 ties STATION_STATUS and WEATHER_EVENT at 2/5 each (0.400). At k=9, cluster 2 has WEATHER_EVENT 7/10 (0.700), and cluster 6 has WEATHER_EVENT 2/3 (0.667).
- Louvain community 1 (1, 17, 18, 23, 29) stays together in KMeans cluster 2. Louvain community 2 splits: 2, 24, 25 go to KMeans cluster 2; 15 goes to cluster 6. Louvain community 6 splits: 14, 16 go to cluster 6; 20, 21 go to cluster 8.
- KMeans cluster 2 joins templates from Louvain communities 1, 2, 3, and 5; KMeans cluster 6 joins template 15 from Louvain community 2 with 14 and 16 from community 6. The four Louvain-to-KMeans splits are communities 2, 3, 5, and 6.
- The k scan is descriptive only; silhouette's maximum at k=9 did not choose k. Outputs: `outputs/kmeans_k_scan.csv`, `outputs/kmeans_sweep.csv`, `outputs/kmeans_k4_assignments.csv`, `outputs/kmeans_k9_assignments.csv`, and `outputs/kmeans_cluster_labels.csv`.

### 2026-12-23 — Option 2b line-level window table

- Built texts for all 24,747 parsed lines using normalized message words, a level token, and reading value-band tokens (or `BAND_NONE`). There were 268 distinct texts and 109 BM25 terms. TruncatedSVD used 10 components with `random_state=42` and retained 0.773957 of variance.
- To avoid a full 24,747-node similarity graph, clustered the 268 distinct text vectors and mapped their assignments back to lines. KMeans used k=9, `n_init=10`, `random_state=42`; Louvain used weighted cosine edges at 0.50 with seed 42 and produced 6 communities.
- Quartile cutpoints came from the 8,640 Day 1 clean rows dated Nov 1 through Nov 10: `temp_c` 25.8/27.7/29.9; `humidity_pct` 69/80/91; `pressure_hpa` 1008.8/1009.5/1010.3; `wind_kmh` 4.8/6.7/9.7; `rain_mm` 0/0/0; `cloud_top_c` 5.9/11.6/16.3; `lightning` 0/0/0.
- Output: `outputs/track_b_windows.csv`, 12,096 rows keyed by `station,time`. Key coverage passed; per-window level and source counts agree and total 24,747; per-window Louvain and KMeans counts each total 24,747; the seven reading columns match the Day 1 checkpoint; cutpoint dates passed.
- Cluster totals: Louvain 0–5 = 5,917 / 12,006 / 84 / 6,128 / 579 / 33. KMeans 0–8 = 24,053 / 105 / 100 / 48 / 44 / 262 / 84 / 33 / 18.
- Line-time attribution passed: every line was assigned to the next grid step at or after its timestamp, all 24,747 lines were within the grid, and none was later than its assigned step. The strict whole-table no-future-data check failed: the required copied Day 1 readings include 255 interpolated cells across 63 rows (temp 51, humidity 54, pressure 54, wind 48, rain 48); these interpolations use later observations. Clustering was fitted over the full line corpus as specified.
- Day 3 features and target were not changed.

### 2026-12-23 — Train-only Track B window table v2

- The previous `track_b_windows.csv` used a cosine threshold graph on 268 distinct line texts after SVD: threshold 0.50, cosine edge weights, Louvain seed 42. This v2 uses line-level training vectors instead.
- Split: 17,557 Nov 1–10 training lines and 7,190 Nov 11–14 test lines. Texts use normalized wording, level, and value-band tokens. Quartile cutpoints (Q1/Q2/Q3) from the 8,640 Nov 1–10 clean rows: `temp_c` 25.8/27.7/29.9; `humidity_pct` 69/80/91; `pressure_hpa` 1008.8/1009.5/1010.3; `wind_kmh` 4.8/6.7/9.7; `cloud_top_c` 5.9/11.6/16.3. Rain and lightning use zero/non-zero flags, not quartiles.
- BM25 (`k1=1.5`, `b=0.75`) vocabulary and statistics were fit on training lines only (120 terms); SVD used 10 components and `random_state=42` (explained variance 0.595362). KMeans used k=9, `n_init=10`, `random_state=42`, fit on training lines. Louvain used the union-symmetrized 10-nearest-neighbor cosine graph on the 17,557 training vectors (167,138 weighted edges), seed 42, yielding 121 communities. Test KMeans labels use prediction; test Louvain labels use the nearest training line's community.
- Comparison over all 24,747 labelled lines: KMeans has 9 groups; largest 8,724 (35.25%); top two 49.66%. Louvain has 121 groups; largest 3,207 (12.96%); top two 24.62%.
- Output: `outputs/track_b_windows_v2.csv` (12,096 rows; 63 windows have `has_interpolated=1`) and `outputs/track_b_method_comparison.csv`.
- Checks: PASS — 12,096 grid rows and keys match; level, KMeans, and Louvain totals each equal 24,747 and match per-window line counts; rain/lightning have no quartile-band tokens; all 7,190 Nov 11–14 lines received both labels and none were used for fitting, including reading cleanup for training texts.

### 2026-12-23 — Template-family window table v3

- Mapped all 24,747 lines by normalized `source + message` wording to the 29 rows in `Downloads/log_templates.csv`; the trailing template period was ignored. No lines were unmatched, and per-template line totals matched the template file. Template IDs map to families using `outputs/louvain_0.50_communities.csv`.
- Output: `outputs/track_b_windows_v3.csv`, 12,096 station-time rows. It includes the seven Day 1 readings, level and family counts, `line_count`, `window_state`, and `has_interpolated`. All rows were retained; 63 have `has_interpolated=1`.
- Window-state documents contain template IDs. BM25 used `k1=1.5`, `b=0.75`, with statistics fit on the 8,640 Nov 1–10 windows; KMeans (`n_init=10`, `random_state=42`) was fit on those same windows and assigned all windows. Silhouette was Euclidean: k=2 0.938836; k=3 0.947687; k=4 0.955881; k=5 0.962589; k=6 0.967322; k=7 0.970633; k=8 0.975568; k=9 0.978804; k=10 0.981514. Chosen k=10.
- State sizes (windows); most common templates within state (template ID: line count): state 0, 11,629; 24:11,578, 14:11,557, 10:34. State 1, 84; 14:84, 19:84, 24:84. State 2, 48; 14:48, 22:48, 24:48. State 3, 138; 14:138, 23:138, 24:138. State 4, 52; 2:52, 14:52, 24:52. State 5, 18; 20:18, 24:18 (only two templates present). State 6, 47; 14:47, 15:47, 24:47. State 7, 36; 14:36, 17:36, 24:36. State 8, 18; 14:18, 21:18, 24:18. State 9, 26; 14:26, 24:26, 3:21.
- Checks: PASS — 12,096 rows and keys match the Day 1 grid; reading columns match the checkpoint; family counts and level counts each total 24,747 and equal per-window line counts; no unmatched lines.
