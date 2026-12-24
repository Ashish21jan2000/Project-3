# Day 1 questions

## 1. Where are the 15 sentinel lines in the raw log?

File: `data/raw/sg_sensor_logs.txt`. Line numbers match the sequence number at the start of each line.

- Humidity 999% (6 lines): 1525, 5869, 7356, 8882, 14149, 18031
- Pressure 0.0 hPa (6 lines): 3844, 5316, 6851, 13266, 14545, 17712
- Temperature -99.9 C (3 lines): 7239, 8615, 17759

Example, line 1525: `INFO : source_file recorded Temp: 28.0 C, Humidity: 999 %, ...`. The level says normal, but 999% humidity is impossible.

## 2. Why does the level matter?

Each log line has one `level` tag. Code reads it to decide what kind of line it is:
- The old alarm system and Day 2 code treat WARNING and CRITICAL lines as alarms (`src/sentinel/anomalies.py:112`).
- ERROR means a fault: "sensor and network problems" (`data/README.md:26`).
- INFO means a normal line.

Line 1525 tells anyone reading the log that the sensor is fine, when it has failed. None of the 15 lines is WARNING or CRITICAL, so the alarm list is not affected today. Any future code that counts ERROR lines to find sensor faults would miss these 15.

## 3. Does cleaning handle these rows?

Partly.
- `mark_invalid_values` replaces each impossible value with a blank (NaN). This is the "impossible: 15" count.
- The row stays. The other ground measurements in that row are kept.
- The cleaned table has 10 columns: station, time, the seven reading values, and `missing_reading`. The level is not among them.

So the INFO problem stays only in the raw log. The Day 1 table is correct, but it does not carry the level.

## 4. Template-level vs row-level labels

Each of the 29 labels applies to a template. Template 24 covers all 12,045 `source_file` reading lines, including the 15 bad ones.

- **Template-level (agreed):** every line in template 24 gets READING. Simple, one label per template. The 15 bad lines are labelled READING, which is wrong for them.
- **Row-level:** each line gets its own label. The 15 bad lines become SENSOR_FAULT, and the other 12,030 stay READING. This needs a rule, such as "value is outside the valid range". The rule already exists in Day 1 cleaning.

Template-level is the working choice. The 15 lines are about 0.1% of template 24. Raise the question with the instructor.

## 5. Where does each question belong?

- Template-level labels: hand-labelling (Track B step 1). Used as documents in BM25 (step 2).
- Row-level labels and the sentinel rule: mapping labels to lines and aggregating to station × 10-minute windows (later Track B step). The rule comes from Day 1 cleaning.

## 6. Other open points

- Templates 8–11 (critical air pressure, about 1015 hPa): the value is ordinary, but the level is CRITICAL. Ask whether this is a known data issue.
- Template 17 (high temperature 34–34.9 °C, WARNING): not in the WARNING list in `data/README.md:25`. Ask whether it should be WARNING.
- Nothing is pushed. Commits `3195e58` and `765d0c4` are local on `day1-parse-and-clean`.

## 7. Questions for the instructor

1. Are the 15 INFO lines with sentinel values a known issue, or should they be ERROR?
2. Should these 15 lines be labelled SENSOR_FAULT, or is a template-level label acceptable?
3. Are templates 8–11 (CRITICAL at about 1015 hPa) a known data issue?
4. Is template 17 meant to be a WARNING?
5. Does the BM25/KMeans/Louvain requirement count toward Day 1 completion, and what does "register" mean?

