# Day 1 Track B report (2026-12-23)

Note: sections 3-10 record the earlier work; section 11 supersedes their recommendation and next steps.


## 1. Goal
Use BM25, Louvain and KMeans as project methods to organize sensor logs into a table for later analysis.

## 2. Data
- 24,747 log lines: INFO 24,155, WARNING 385, ERROR 92, CRITICAL 115.
- 29 distinct message types once numbers are removed.
- Output grid: 6 stations x 14 days x 144 ten-minute steps = 12,096 rows.
- BM25 settings throughout: k1 = 1.5, b = 0.75.

## 3. Approaches evaluated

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

## 6. Findings
- The logs are very regular, so plain parsing reads the numbers. The algorithms only add summaries of which messages appeared.
- Grouping by shared wording is not the same as grouping by meaning.
- Routine lines dominate every line-level or window-level result.
- A high silhouette is not proof of quality: 96% of windows are in state 0.
- window_state is not an alarm: 150 of 515 windows with a WARNING, ERROR or CRITICAL line (29%) are in state 0. Keep the level and family counts.
- At the time of the initial v3 analysis, Track B columns had not been tested for predictive value; the later comparison is in section 11.

## 7. Limitations
- 63 windows hold readings filled using later data (column has_interpolated).
- The families use a threshold chosen with our own labels, and were built from message types across all 14 days.
- k = 10 was the largest value tried, so it is not a proven number of states.
- The message type list came from Downloads/log_templates.csv, outside the project.
- No script for rebuilding the original v3 window table is included; the separate Track B table builder is documented in section 11.

## 8. Data quality finding
15 lines marked INFO hold impossible values:
- Humidity 999%: lines 1525, 5869, 7356, 8882, 14149, 18031
- Pressure 0.0 hPa: lines 3844, 5316, 6851, 13266, 14545, 17712
- Temperature -99.9 C: lines 7239, 8615, 17759

## 9. Open questions
- Should the analysis unit be log lines or station-time windows?
- What role should Louvain play, and which output columns should the table include?
- Should the 15 lines above be classified as ERROR?

## 10. Earlier next steps (superseded by section 11)
1. Save a script that rebuilds v3 and confirm it matches.
2. Day 2: z-score anomaly detection.
3. Day 3: compare the model with and without the Track B columns.

## 11. Deep analysis (2026-12-24)

### Track B options report: turning the sensor log into a table

Date: 24 December 2026. This section records the options analysis that informed the implementation documented below.

#### 1. Short answer

**Use a hand-written tokenizer, PEG rules and an AST (option A) to build the table.** It matched the answer key in every cell, uses no regular expressions and no extra packages, and made no silent errors on 2,800 deliberately modified lines.

**Do not add BM25, embedding or cluster columns to the prediction table.** They did not help more than randomly shuffled columns did. If project stakeholders want these methods represented, use them only to suggest a label for a new message type.

New words used here:

- **Token**: one piece of a line, such as a number, a word or a comma.
- **PEG**: a list of grammar rules that are tried in order.
- **AST**: the parsed line stored as a small tree of named parts, instead of as text.
- **Silent error**: a wrong value that enters the table with no warning. This is the worst kind of failure.

#### 2. What Days 2-4 need

| Need | Used by | Source |
|---|---|---|
| One row per station every 10 minutes, no steps missing (12,096 rows) | "3 rows later" must mean "30 minutes later" | the project brief (Day 1 "Regular grid"), `src/sentinel/features.py:26` |
| `timestamp`, `station` | every day | `src/sentinel/cleaning.py:97-101` |
| `temp_c`, `humidity_pct`, `pressure_hpa`, `wind_kmh`, `rain_mm` | Day 2 z-scores | `src/sentinel/anomalies.py:27-36, 68` |
| `cloud_top_c`, `lightning` | Day 3 features, the hand rule, Day 4 alert text | `src/sentinel/features.py:18`, `model.py:76`, `alerts.py:66` |
| `missing_reading` | Day 1 table and cleaning counts | `src/sentinel/cleaning.py:101, 131` |
| Station names in west-to-east order | Day 3 "storm to the west" feature | `src/sentinel/features.py:80-94` |
| A **line-level** table with `level`, `source`, `message`, `timestamp`, `location` | Day 2 and 4 comparison with the old alarms | `src/sentinel/anomalies.py:110-113`, `pipeline.py:90` |
| Counts of lines per level | Day 4 report | `src/sentinel/pipeline.py:55-57, 123` |

So two tables are needed: one row per **log line**, and one row per **station and 10-minute step**. No file in Days 2-4 asks for a message group, cluster or embedding column.

#### 3. Earlier results re-verified

| Claim | Result |
|---|---|
| 24,747 lines, 29 message types, 12,096 grid rows | Confirmed |
| 15 INFO lines hold impossible values | Confirmed |
| v3 table: 515 windows with a WARNING, ERROR or CRITICAL line, 150 of them in state 0 | Confirmed |
| Regex parser + Day 1 cleaning reproduces the checkpoint | Confirmed. 17 cells differ by less than 0.000000000001 (rounding noise) |
| 1,033 anomalous readings | Confirmed in the checkpoint |

New findings:

- **The existing regex parser crashes on an impossible date** (such as 32/13/2026), so one bad line stops the whole load. It also drops unmatched lines without saying so.
- **Alarm lines repeat the reading.** For the five alarm kinds I checked (310 lines), the number in the alarm equals the reading at the same step every time. This is why alarm-based columns add so little.
- **A new station would vanish.** `make_grid` only keeps the six stations in `config.py`. In a test with Changi renamed to Woodlands, every parser read the lines correctly, but Woodlands was missing from the grid and Changi became 2,016 empty rows. No parser can fix this.
- **The Day 1 table contains some future data.** `fill_short_gaps` draws a line to the *next* reading, so 63 rows use a later value.

#### 4. Screening all the options

| Option | Decision | Reason |
|---|---|---|
| 1. Tokenizer + PEG + AST | **Prototyped (A)** | Fixed format, exact, and meets the parsing goal |
| 2. Grammar library (Lark) | **Prototyped (B)** | Same idea with less code. Lark uses regex internally |
| 3. Template mining | **Prototyped (C)**, own version | Finds message types by itself. Drain3 is not installed |
| 4. BM25 / embeddings | **Tested as grouping only** | They measure how similar texts are. They cannot read a value |
| 5a. Local LLM on every line | Sampled 20 lines, rejected | 0 of 20 lines fully right, 13 s per line, roughly 89 hours for the log (estimate) |
| 5b. Local LLM once per message type | **Prototyped (D)**, custom hybrid | Only 29 questions instead of 24,747 |
| 6. DuckDB / pandas string functions | Not prototyped | Fixed-position splitting has the same weakness as C with moved fields, and does not directly address the parsing or message-exploration goals |
| Other grammar tools | Not tested | pyparsing is installed but would duplicate B. parsimonious and TatSu are not installed |

#### 5. Measured comparison

"Cells" means 24,747 lines x 15 columns, compared with the regex parser. "Grid cells" means 12,096 rows x 10 columns, compared with the Day 1 checkpoint after the project's own cleaning.

| | A. Tokenizer + PEG + AST | B. Lark | C. Template miner | D. Types + local LLM |
|---|---|---|---|---|
| Cells matching | 371,205 of 371,205 (100%) | 100% | 100% | 93.5% |
| Wrong lines | 0 | 0 | 0 | **12,006** |
| Unmatched lines | 0 | 0 | 0 | 0 |
| Grid cells matching | 120,960 of 120,960 (100%) | 100% | 100% | 90.0% |
| Message types found | 29 | 29 | 25 (merges the zone names) | 29 |
| Silent errors, 2,800 modified lines | **0** | **0** | **0** | **234** |
| Parse time, whole log | about 2-3 s | about 9-13 s | about 1.4 s | 1.6 s + 47 s of LLM time |
| Code (non-blank lines) | 202 | 72, plus shared parts of A | 145, shared with D | 145, shared with C |
| Extra packages | none | lark (installed) | none | Ollama + a 2 GB model |
| Uses regex? | No | Yes, internally | No | No |
| Fit with project goals | Strong match for hand-written parsing | Matches the grammar goal, but the library performs the parsing | Neither goal directly | Partially supports local message exploration |

**Why D failed:** the model labelled the "Cloud top" slot as `temp_c`. That one wrong answer damaged all 12,006 satellite lines with no warning. It gave the same answer on three further tries, which is expected because randomness was set to zero. A reviewer checking the 29 answers would catch it. The test used one prompt and one small model (llama3.2, 3B), without tuning either.

##### Robustness on modified copies

| Test | Lines | A | B | C | D | Regex (reference) |
|---|---|---|---|---|---|---|
| Readings in another order | 500 | correct | correct | correct, flagged | 252 correct, 248 wrong; all flagged | correct |
| Location fields in another order | 500 | **correct** | **correct** | all rejected | all rejected | all dropped |
| One reading missing | 500 | correct, flagged | correct, flagged | correct, flagged | correct, flagged | correct, no warning |
| New station | 500 | correct | correct | correct | 234 silent errors (cloud top) | correct |
| New message type | 300 | correct, flagged | correct, flagged | correct, flagged | correct, flagged | correct, no warning |
| Malformed (10 kinds x 50) | 500 | none silent | none silent | none silent | none silent | **250 silent errors**, 50 crashes |

"Flagged" means the line is kept, with a note saying what is odd. "Rejected" means it goes to a separate table with the reason and the column number. The regex parser's silent errors were: text instead of a number, a double decimal point, a blank value, two lines glued together, and Fahrenheit stored as Celsius.

Limits of this test:

- The parsers and test cases were developed together, so the robustness results may be optimistic. The parsers were not changed after the robustness results were reviewed.
- After the first run, two *expected answers* (Fahrenheit and glued lines) were corrected because they had scored wrong results as right. The totals for A and B did not benefit.
- C and D rejected moved location fields because of the prototype's simple line splitter, not because of template mining itself.
- A swapped but believable value (28.0 typed as 23.0) cannot be caught by any parser.

#### 6. BM25 and embeddings for grouping

Agreement with the hand labels: 1.0 is perfect, 0 is chance. **The hand labels are our own judgement, not ground truth.** Average of 20 seeds:

| Method | 4 groups | 9 groups | Most similar other type has the same label |
|---|---|---|---|
| BM25 + SVD | 0.07 | 0.22 | 21 of 29 |
| BM25 without SVD | 0.14 | 0.24 | 19 of 29 |
| nomic-embed-text | 0.25 | 0.18 | **23 of 29** |
| nomic-embed-text with its "clustering:" prefix | 0.15 | 0.11 | 21 of 29 |
| Simple rule: use the log level | **0.43** | - | - |
| Simple rule: level + source | - | 0.21 | - |
| Always guess the commonest label | - | - | 15 of 29 |

The `level` column already in the log agrees with our labels better than any 4-group clustering. The embedding model's one useful job is suggesting a label for a new type (23 of 29), but 23 against BM25's 21 is too close to call with 29 types.

#### 7. Do algorithm columns help prediction?

Set-up: random forest with the project's settings, 10 seeds, the Day 3 target (an anomaly at t+10, t+20 or t+30 minutes), split by time. Normal values, message types, groups and the model were fitted on training days only. To avoid future data, gaps were not filled, a stuck probe was hidden only from its 12th equal reading, and a log line was used only from the next 10-minute step. "Average precision" runs from 0 to 1, higher is better.

| Columns used | Test 11-14 Nov (17 storms) | Test 8-10 Nov (10 storms) |
|---|---|---|
| Readings only | 0.906 | 0.967 |
| + level counts | 0.903 | 0.979 |
| + message-type counts | 0.904 | 0.979 |
| + 9 BM25 groups | 0.907 | 0.980 |
| + 9 embedding groups | 0.906 | 0.981 |
| + rarity score | 0.907 | 0.975 |
| **+ shuffled counts (meaningless placebo)** | **0.905** | **0.979** |
| Message-type counts only, no readings | 0.022 | 0.012 |

- On the main test, no column changed the score by more than 0.003. The seed-to-seed spread is about 0.007.
- On the second test, the columns gain about 0.01, but so does the placebo. The gain therefore does not come from their content.
- Using alarm lines in the same step, instead of waiting for the next one, did not help either (0.906 and 0.980).
- At the 0.30 alert level, storms warned on the main test rose from 15.0 of 17 to about 16, but the placebo reached 16.9.

**Conclusion: none of the algorithm-derived columns showed a usable benefit.** With 27 test storms in total, a small real effect could still be hidden.

#### 8. Top 3 options

##### 1. A: Tokenizer + PEG + AST (recommended)
- **For:** exact; no regex; no packages; accepts fields in any order; says which column went wrong; finds the 29 message types as a by-product; matches direction (b).
- **Against:** the most code to understand (about 200 lines); a truly new line layout needs a new rule.

##### 2. B: Lark grammar
- **For:** same accuracy; the grammar is only about 20 lines and reads like documentation.
- **Against:** about four times slower; uses regex internally; error messages are harder to read; less to learn from, because the library does the parsing.

##### 3. C: Template miner
- **For:** needs no grammar; fastest; good at spotting wording it has never seen.
- **Against:** merges some types (25 instead of 29); still needs separate rules to name the values; the prototype fails when location fields move.

D is not in the top 3, because one wrong label silently damaged half the log.

#### 9. Recommendation: the tables

Build option A, then pass its readings through the existing Day 1 cleaning without changes.

**Table 1, `log_lines` (24,747 rows):** `seq`, `timestamp`, `level`, `source`, `message_type`, `message`, `location`, `lat`, `lon`, the seven readings, `status` (ok or flagged), `issue`.

**Table 2, `readings_grid` (12,096 rows, for Days 2-4):** `timestamp`, `station`, `temp_c`, `humidity_pct`, `pressure_hpa`, `wind_kmh`, `rain_mm`, `cloud_top_c`, `lightning`, `missing_reading`. These are exactly the Day 1 columns, so later code works unchanged. The output also includes `was_filled`, which marks the 63 rows that contain an estimated value.

**Table 3, `rejected_lines` (0 rows today):** line number, original text, reason.

**Optional, for direction (a):** a small review list where `nomic-embed-text` suggests a label for any *new* message type and a person confirms it. It must never write values into the tables.

#### 10. What could change the recommendation

- **To B (Lark):** project maintainers prefer a standard library, or the log gains many different layouts.
- **To C (miner):** new logs arrive with hundreds of unknown message types.
- **To D or a larger LLM:** messages become free text written by people. The answers would still need a human check.
- **To adding BM25 or embedding columns:** they beat both "readings only" and the shuffled placebo on more storms than the 27 tested here.

#### 11. Open questions

1. Is the goal of BM25 and embeddings to *build* the table or to *explore* the messages? They cannot extract values.
2. Should the PEG parser be hand-written, or is a library such as Lark acceptable? Does Lark's internal use of regex conflict with the parsing goal?
3. Should the deliverable include both a line-level table and a station-time grid?
4. Should the 15 INFO lines with impossible values be classified as sensor faults?
5. Should an unknown station be added automatically or stop processing with an error? The current cleaning grid silently omits it.
6. Is Day 1 gap filling allowed to use the next reading, given Day 3's "no future data" rule?

#### 12. Not tested

- Real logs from another source, or a live stream. This log is simulated.
- Drain3, parsimonious, TatSu, pyparsing and DuckDB.
- Larger LLMs, other prompts and other embedding models.
- Other prediction models or settings.
- How long a beginner needs to learn each option. The effort scores are based on code size and a qualitative assessment.

#### 13. Reproduce

The investigation scripts and result CSVs are saved under `scripts/track_b/investigation/`. From the repository root, run `& "D:\Anaconda\python.exe" scripts\track_b\investigation\run_benchmark.py`, `& "D:\Anaconda\python.exe" scripts\track_b\investigation\run_grouping.py`, `& "D:\Anaconda\python.exe" scripts\track_b\investigation\run_llm_check.py`, or `& "D:\Anaconda\python.exe" scripts\track_b\investigation\run_prediction.py`; each output path is `%TEMP%\track_b_options`. Ollama must be running for the LLM and embedding checks. `run_grouping.py` also needs `Downloads\log_templates.csv`, which is outside the project.

### 14. TF-IDF compared with BM25

Same 29 message templates and tokenizer, 10-component SVD (`random_state=42`), cosine graph Louvain sweep, and KMeans settings. ARI compares the algorithm assignments with our hand labels (not ground truth).

| Method | Louvain best threshold | Louvain ARI | KMeans k=4 ARI | KMeans k=9 ARI | Pairwise cosine Spearman correlation |
|---|---:|---:|---:|---:|---:|
| BM25 | 0.50 | 0.259054 | -0.015974 | 0.230308 | 0.738692 |
| TF-IDF | 0.40 | 0.347149 | 0.016753 | 0.140055 | 0.738692 |

TF-IDF improves Louvain ARI on this small labelled set (0.259054 to 0.347149), but does not change the earlier conclusion that no clustering-derived column has demonstrated a useful prediction gain.

### 15. Regex, Lark, and BM25 plus embeddings comparison

The figures below are copied from `outputs/track_b_approach_compare.csv`. Field agreement is against the existing regex parser. Route C reuses Route A for extraction; its parse time includes embeddings and grouping, so it is not an extraction-only timing. Parquet sizes are decimal MB.

| Route | Real parse (s) | 40x parse (s) | Real Parquet write (s / MB) | 40x Parquet write (s / MB) | Field agreement | Unmatched (real / 40x) | BM25 groups (ARI; largest share) | Embedding groups (ARI; largest share) |
|---|---:|---:|---:|---:|---|---:|---|---|
| A_regex | 0.684 | 21.827 | 0.441 / 0.489 | 1.036 / 14.569 | 100% in every compared column | 0 / 0 | - | - |
| B_lark | 3.417 | 135.575 | 0.051 / 0.489 | 0.919 / 14.569 | 100% in every compared column | 0 / 0 | - | - |
| C_bm25_embeddings | 1.973 | 28.469 | 0.059 / 0.494 | 1.463 / 14.631 | 100% in every compared column | 0 / 0 | 9 (0.085327; 48.83%) | 9 (0.094573; 48.67%) |

Route C used `nomic-embed-text:latest`. Ollama reported `nomic-embed-text:latest    0a109f422b47    389 MB    100% CPU     2048       llamacpp    About a minute from now` for the real-log embedding run.

### 16. Decision and implementation check

**Decision: build option A (hand-written tokenizer + PEG + AST) plus a label helper.** BM25 and embeddings only suggest labels for new message types; they are not in either table.

The helper leaves one known type out at a time, then asks each method to find its closest of the remaining types. On all 29 held-out types, BM25 selected a type with the same hand label 21/29 times (72.4%); `nomic-embed-text` did so 23/29 times (79.3%). These scores only measure agreement with our own hand labels, not truth. The helper prints suggestions and does not change a table or the known-type catalog.

Build checks: **PASS** - 24,747 input lines; 12,096 grid rows; all 10 Day 1 checkpoint columns match within 1e-9; 63 rows marked `was_filled`; 0 rejected lines. New Track B tests and existing Day 1 parser tests: **PASS**, 19 tests total.

New or changed files for the implementation:
- `scripts/track_b/__init__.py`
- `scripts/track_b/parser.py`
- `scripts/track_b/build.py`
- `scripts/track_b/suggest_label.py`
- `scripts/track_b/known_types.csv`
- `tests/test_track_b.py`
- `scripts/track_b/investigation/` (copied prototype scripts and raw result CSVs)
- `outputs/track_b_log_lines.csv`
- `outputs/track_b_readings_grid.csv`
- `outputs/track_b_rejected_lines.csv`
- `Day 1 Track B report.md` (this section 11 addition)

## Appendix: dated working log

Note: The opening plan below is the original one and was partly superseded.

# Day 1 Track B: observations and plan

Purpose: record what we observe at each step so every point can be checked again later. Add new entries at the bottom under a dated heading. Do not delete old entries; mark them confirmed or disproved instead.

## Steps and logic

Track B turns the raw log into a table that Day 2 can use. Each step feeds the next.

1. **Hand labels (done).** Label each of the 29 templates by hand as WEATHER_EVENT, SENSOR_FAULT, STATION_STATUS, or READING. Logic: an independent human reference for evaluating the algorithms. Output: `outputs/hand_labels.csv`.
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

- Next method is KMeans (step 4), selected as a project method that works differently from Louvain (distance to centres, not links).
- k fixed in advance: k = 4 (number of hand labels) and k = 9 (Louvain's count). Same vectors, same labels, same adjusted Rand index scoring.
- Other methods (agglomerative clustering) only if KMeans is unclear. No method is tried until one matches the labels.
- The table decision (algorithm output vs hand labels) is still open and will not be made until KMeans results are in.

### New open items

- [ ] Step 4: run KMeans with k = 4 and k = 9; record ARI and per-cluster reading.
- [ ] Check template 16's raw-log source file (satellite or station) to test the data-source hypothesis for community 6.
- [ ] Decide how to use algorithm output in the table, after step 4 results: use algorithm groups as-is, use hand labels for uncertain rows, or leave the output for review.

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
