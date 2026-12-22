# Data card - `raw/sg_sensor_logs.txt`

Simulated for training (fixed random seed). Not official NEA/MSS/DSTA data.

* 24,747 lines, 4.2 MB, 1-14 November 2026, Singapore time
* 6 stations, west to east: Tuas (1.32 N, 103.64 E), Jurong West (1.34, 103.71), Bukit Timah (1.33, 103.80),
  Ang Mo Kio (1.37, 103.85), Paya Lebar (1.36, 103.91), Changi (1.36, 103.99)
* Every 10 minutes per station: one `source_file` line and one `gsat_data_file` line

## Line format

```
NNNNNN DD/MM/YYYY HH:MM:SS  LEVEL : <source> <message>. Loc : <station>, Lat: <lat> deg N Log : <lon> deg E
```

| Source | Reading lines (INFO, start with "recorded") | Units |
|---|---|---|
| `source_file` | Temp, Humidity, Pressure, Wind, Rain | C, %, hPa, km/h, mm per 10 min |
| `gsat_data_file` | Cloud top, Lightning | C (colder = taller cloud), strikes within 10 km in 10 min |
| `temp_file` | probe checks and heat alarms | - |

| Level | Used for |
|---|---|
| INFO | readings, daily self-test, "back online" |
| WARNING | old fixed-threshold alarms: heavy rain, strong wind, lightning, cold cloud tops, fast pressure rise, temperature drop, high pressure |
| ERROR | sensor and network problems: invalid values, packet lost, station offline, satellite delayed, stuck probe |
| CRITICAL | old alarms for dangerous weather: rain >= 12 mm, gust >= 55 km/h, temperature >= 35 C, pressure >= 1015 hPa |

## Things to discover

Thunderstorms, squall lines crossing the island, hot afternoons, a high-pressure belt, clouds that never rain -
and data problems: duplicate lines, impossible values, lost packets, a 3-hour outage, satellite gaps and a stuck probe.

## Checkpoints (`checkpoints/`)

| File | Content |
|---|---|
| `day1_clean_readings.csv` | clean grid, one row per station every 10 minutes |
| `day2_flagged_readings.csv` | + z-scores, `is_anomaly`, `anomaly_reason` |
| `day3_replay.csv` | test days with the reference model's probability (for Day 4) |
