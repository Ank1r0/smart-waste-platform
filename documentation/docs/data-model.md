# Data model

**Status:** v1.0 (2026-12-10), step 0.
This file is the source of truth for entities and fields. [SPEC.md](../SPEC.md) gives the overview. [message-contract.md](message-contract.md) describes the messages that bins and trucks send.

---

## 1. Conventions

**IDs** are strings with a prefix. All of them are random or pseudonymised: no real personal data.

| Entity | Format | Example |
|---|---|---|
| Town | `T` + 2 digits | `T01` |
| Household (any billed user) | `H` + 5 digits | `H00421` |
| Card | `RF-` + 6 hex digits | `RF-00A3F1` |
| Street bin | `B` + 3 digits | `B017` |
| Household bin | `HB` + 5 digits | `HB00421` |
| Bin tag (transponder) | `TG-` + 6 hex digits | `TG-1F09C2` |
| Truck | `TR` + 2 digits | `TR03` |

**Time:**
- Stored in UTC: MongoDB `Date`, PostgreSQL `timestamptz`.
- Billing months use Italian local time (`Europe/Rome`). A drop-off at 23:30 UTC on 31 January is 00:30 on 1 February in Italy, so it goes on the February bill.

**Money:** PostgreSQL `numeric`, Python `Decimal`. Never floats.
- amounts: `numeric(12,2)`
- rates: `numeric(10,6)`

**Units:** litres and grams as integers in MongoDB. Truck files send kg, which are converted to grams on ingest.

**Fractions (waste types):** `secco` (residual), `umido` (organic), `carta` (paper), `plastica` (plastic and cans), `vetro` (glass).

---

## 2. Layers (medallion view)

| Layer | Store | Collections / tables | Rule |
|---|---|---|---|
| **Bronze** (raw) | MongoDB + disk | `raw_messages`, `dead_letter`, truck CSV files as uploaded | Stored exactly as received, never changed. Raw messages are kept 30 days |
| **Silver** (clean) | MongoDB | `dropoffs`, `emptyings`, `device_status`, `alerts`, plus reference data: `towns`, `households`, `cards`, `devices` | Validated, deduplicated, linked to households |
| **Gold** (business) | PostgreSQL | tariff tables, `bill_runs`, `bill_subjects`, `bill_lines`, CSV exports | Money. Can be rebuilt from silver at any time |

**Why two databases:**
- **MongoDB** holds the device events: high volume, and the shape differs by device type.
- **PostgreSQL** holds the money, where strict types, constraints and transactions matter.

---

## 3. Reference data (MongoDB, silver)

### `towns`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | yes | town_id, e.g. `T01` |
| `name` | string | yes | |
| `province` | string | yes | e.g. `VI` |
| `timezone` | string | yes | `Europe/Rome` |

### `households`: every billed user (*utenza*)

Despite the name, this also covers businesses and second homes.

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | yes | household_id, e.g. `H00421` |
| `town_id` | string | yes | |
| `kind` | enum | yes | `domestic`, `second_home`, `non_domestic` |
| `members` | int 1–6 | domestic, second_home | 6 means "6 or more". Second homes are billed as 1 member (Sandrigo rule) |
| `category` | string | non_domestic | Sandrigo category code, e.g. `22` = restaurants, `1.1` = town buildings |
| `area_m2` | decimal > 0 | yes | Floor area, used for the fixed part |
| `zone` | string | yes | Part of town. Each zone has one kind of residual bin |
| `measure_mode` | enum | yes | `unit` or `kg`: how the measured part is billed. Set from the zone's residual bin type |
| `start_date` | date | yes | |
| `end_date` | date or null | no | Null while active |

Indexes: (`town_id`, `kind`), (`town_id`, `zone`).

### `cards`

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | yes | card_id, e.g. `RF-00A3F1` |
| `household_id` | string | yes | A household can have several cards |
| `status` | enum | yes | `active`, `blocked` |
| `issued_at` | Date | yes | |
| `blocked_at` | Date or null | no | |

Index: `household_id`.

### `devices`

One collection for all bin types. Which fields exist depends on the type, which is where MongoDB's flexible schema helps.

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | yes | device_id, e.g. `B017` or `HB00421` |
| `town_id` | string | yes | |
| `type` | enum | yes | `volume_limiter`, `press_container`, `underground`, `household_bin` |
| `fraction` | enum | yes | |
| `capacity_l` | int | yes | Container size |
| `installed_at` | Date | yes | |
| `zone` | string | street bins | |
| `location` | `{lat, lon}` | street bins | |
| `firmware` | string | street bins | |
| `opening_volume_l` | int | `volume_limiter`, `underground` | Litres per opening, e.g. 20 |
| `status_interval_min` | int | street bins | Expected time between heartbeats. Default 60 |
| `last_seen_at` | Date | street bins | Latest-state cache, updated on every status message. The API can list offline or full bins without scanning history |
| `last_status` | object | street bins | Latest `fill_pct`, `battery_v`, `signal_dbm` |
| `clock_offset_s` | int | street bins | Error of the bin's clock in seconds, measured from status messages (message contract §7) |
| `household_id` | string | `household_bin` | Owner |
| `tag_id` | string | `household_bin` | Transponder read by the truck |

Indexes: (`town_id`, `type`), `last_seen_at`, `tag_id` (unique, where it exists).

### `whitelists` (extra)

| Field | Type | Required | Notes |
|---|---|---|---|
| `town_id` | string | yes | Unique together with `version` |
| `version` | int | yes | |
| `card_ids` | [string] | yes | Cards allowed to open bins |
| `created_at` | Date | yes | |
| `acks` | `{device_id: Date}` | yes | Which bins confirmed this version |

---

## 4. Bronze (MongoDB)

### `raw_messages`

| Field | Type | Notes |
|---|---|---|
| `_id` | ObjectId | |
| `topic` | string | |
| `payload` | string | Exactly as received, even if it is not valid JSON |
| `received_at` | Date | |

Every MQTT message is saved here first, before any check. TTL index on `received_at`: deleted after 30 days.

### `dead_letter`

| Field | Type | Notes |
|---|---|---|
| `_id` | ObjectId | |
| `source` | enum | `mqtt`, `file` |
| `topic` / `file_name` | string | Where it came from |
| `payload` | string | As received |
| `error_code` | enum | See message contract §7 |
| `error_detail` | string | Human-readable reason |
| `received_at` | Date | |

Index: (`error_code`, `received_at`). No TTL: kept until someone reviews it.

---

## 5. Events (MongoDB, silver)

### `dropoffs`: street-bin openings (model A)

**A regular collection, not a time-series collection.** MongoDB time-series collections don't support unique indexes or writes inside transactions, and you can only update their meta field. Drop-offs are billing data and must be stored exactly once, so they need a unique key.

| Field | Type | Required | Notes |
|---|---|---|---|
| `_id` | string | yes | **Natural key** `"{device_id}:{seq}"`, e.g. `"B017:48213"`. A duplicate insert fails with a duplicate-key error, which the processor counts and skips |
| `device_id` | string | yes | |
| `seq` | int | yes | |
| `town_id` | string | yes | |
| `fraction` | enum | yes | |
| `card_id` | string | yes | |
| `household_id` | string or null | yes | Null when the card is unknown |
| `volume_l` | int | volume bins | Exactly one of `volume_l` / `weight_g` |
| `weight_g` | int | press containers | |
| `ts` | Date | yes | **Event time used for billing:** `ts_device` corrected by the bin's known clock offset |
| `ts_device` | Date | yes | Time as sent by the bin |
| `ts_received` | Date | yes | Time the server received it |
| `flags` | [enum] | yes | Empty when all is fine. Values: `unknown_card`, `blocked_card`, `clock_drift`, `late` |
| `billable` | bool | yes | False for unknown or blocked cards |
| `fw` | string | yes | Firmware version |

Indexes: (`household_id`, `ts`) for billing and household history; (`device_id`, `ts`) for the bin view.

### `device_status`: heartbeats

**A time-series collection** (timeField `ts`, metaField `meta`, granularity minutes). It's a good fit here: many small readings, and a duplicate heartbeat does no harm, so no unique key is needed.

| Field | Type | Notes |
|---|---|---|
| `ts` | Date | Bin's time |
| `meta` | `{device_id, town_id}` | |
| `seq` | int | Status counter |
| `fill_pct` | int 0–100 | |
| `battery_v` | double | |
| `signal_dbm` | int | |
| `reason` | enum | `periodic`, `full`, `low_battery`, `boot` |
| `ts_received` | Date | |

Deleted automatically after 90 days (`expireAfterSeconds`).

### `emptyings`: truck reads of household bins (model B, extra)

| Field | Type | Notes |
|---|---|---|
| `_id` | string | **Natural key** `"{file_name}:{row_hash}"`. Re-uploading a file inserts nothing new |
| `truck_id` | string | |
| `tag_id` | string | |
| `device_id` | string or null | Household bin found from `tag_id` |
| `household_id` | string or null | |
| `fraction` | enum | |
| `weight_g` | int or null | From the truck's `weight_kg`. Null if the truck has no scale |
| `ts` | Date | |
| `location` | `{lat, lon}` | |
| `file_name` | string | |
| `flags` | [enum] | `unknown_tag` |
| `billable` | bool | False for unknown tags |

Index: (`household_id`, `ts`).

### `alerts`

| Field | Type | Notes |
|---|---|---|
| `_id` | ObjectId | |
| `device_id` | string | |
| `town_id` | string | |
| `type` | enum | `offline`, `full`, `low_battery`, `clock_drift` |
| `open` | bool | True until closed |
| `opened_at` | Date | |
| `closed_at` | Date or null | |
| `details` | object | e.g. last `fill_pct`, minutes since the last heartbeat |

Index: **partial unique index** on (`device_id`, `type`) where `open: true`. A bin can have at most one open alert of each type.

---

## 6. Billing (PostgreSQL, gold)

- **Tariff numbers:** from the Sandrigo 2025 tariff report (see [DATA_SOURCES.md](../DATA_SOURCES.md)).
- **No foreign keys across the two databases:** `household_id` comes from MongoDB.
- **Snapshot:** the tariff job saves a copy of each household's details (`bill_subjects`), so a bill always shows the data it was computed from.

### `tariff_classes`: fixed and normalised variable part

| Column | Type | Notes |
|---|---|---|
| `town_id` | text | PK |
| `year` | int | PK |
| `user_type` | text | PK. `domestic` or `non_domestic` |
| `class_code` | text | PK. Members `1`–`6`, or category `1`, `1.1`, … `30` |
| `fixed_eur_m2` | numeric(10,6) | |
| `variable_eur` | numeric(10,6) | Per household (domestic) or per m² (non-domestic) |
| `variable_basis` | text | `household` or `m2` |

### `measured_prices`: price of one unit or one kg

| Column | Type | Notes |
|---|---|---|
| `town_id`, `year`, `fraction` | text, int, text | |
| `mode` | text | `unit` or `kg` |
| `container_l` | int or null | Container size for `unit` (120, 240, 1,100, …). Null for `kg`. Street-bin openings: decided in step 5 |
| `price_eur` | numeric(10,4) | e.g. €5.64 per 120 L residual emptying; €0.32 per kg (estimated) |

Unique: (`town_id`, `year`, `fraction`, `mode`, `container_l`) with `NULLS NOT DISTINCT` (PostgreSQL 15+).

### `minimums`: yearly minimum

| Column | Type | Notes |
|---|---|---|
| `town_id`, `year`, `fraction`, `user_type` | | PK |
| `basis` | text | PK. `members` (domestic, by household size) or `container_l` (non-domestic, by container size) |
| `basis_value` | int | PK. e.g. members 3 → 4 units; container 1,100 L → 8 units |
| `min_units` | numeric(6,2) | |

For per-kg users: minimum in kg = `min_units` × 17.52 kg (one full 120 L residual bin).

### `bill_runs`

| Column | Type | Notes |
|---|---|---|
| `run_id` | uuid | PK. Time-ordered UUIDv7 (`uuidv7()` in PostgreSQL 18) |
| `town_id` | text | |
| `period` | date | First day of the billed month |
| `status` | text | `running`, `done`, `failed`, `replaced` |
| `started_at`, `finished_at` | timestamptz | |
| `data_until` | timestamptz | Latest `ts_received` included. A late drop-off for this month arriving after it means the month must be re-run |

Partial unique index: one `done` run per (`town_id`, `period`).
**Re-run, in one transaction:** insert the new run's lines, then mark the previous run `replaced`. Old bills stay for audit. Reports read only `done` runs.

### `bill_subjects`: snapshot of each user for a run

| Column | Type | Notes |
|---|---|---|
| `run_id` | uuid | PK, FK → `bill_runs` |
| `household_id` | text | PK |
| `user_type`, `class_code` | text | As used for this bill |
| `area_m2` | numeric(10,2) | |
| `measure_mode` | text | `unit` or `kg` |

A user is billed for a month if they were active on at least one day of it.

### `bill_lines`

| Column | Type | Notes |
|---|---|---|
| `run_id` | uuid | PK, FK → `bill_runs` |
| `household_id` | text | PK |
| `component` | text | PK. `fixed`, `variable`, `minimum`, `extra`, `rounding` |
| `fraction` | text | PK. `all` for `fixed` and `variable` |
| `quantity` | numeric(12,3) | m², households, units or kg, depending on the component |
| `unit_price` | numeric(10,6) | |
| `amount_eur` | numeric(12,2) | |
| `counted_ytd` | numeric(12,3) | Units or kg counted so far this year. Explains the `extra` line |

The rules for each component are in SPEC §2. The golden test is in SPEC §12.

---

## 7. Examples

**A household:**
```json
{"_id": "H00421", "town_id": "T01", "kind": "domestic", "members": 3,
 "area_m2": 80, "zone": "north", "measure_mode": "unit",
 "start_date": "2019-04-01", "end_date": null}
```

**A drop-off after ingest:**
```json
{"_id": "B017:48213", "device_id": "B017", "seq": 48213, "town_id": "T01",
 "fraction": "secco", "card_id": "RF-00A3F1", "household_id": "H00421",
 "volume_l": 20, "ts": "2026-12-10T07:42:11Z", "ts_device": "2026-12-10T07:42:11Z",
 "ts_received": "2026-12-10T07:42:13Z", "flags": [], "billable": true, "fw": "2.4.1"}
```
