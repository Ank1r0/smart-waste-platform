# Message contract

**Status:** v1.0 (2026-12-10), step 0.
How bins and trucks send data to the platform. How the data is stored after ingest is in [data-model.md](data-model.md).

---

## 1. Conventions

- **Format:** JSON only, UTF-8 (decided 2026-12-10). No binary payload.
- **Field names:** `snake_case`.
- **Times:** ISO 8601 in UTC with `Z`, to the second: `2026-12-10T07:42:11Z`.
- **Units:** litres (int), grams (int), volts, dBm, percent (int).

---

## 2. MQTT setup

- **Protocol and broker:** MQTT 3.1.1, the most common version on bin boards, with Mosquitto as the broker.
- **Client IDs:** `bin-{device_id}` for bins, `ingest-{n}` for the ingest service.
- **Persistent session:** the ingest service subscribes with QoS 1 and a persistent session (clean session off). If it restarts, the broker keeps its messages until it is back.
- **No retained messages:** a retained drop-off would be delivered again to every new subscriber.
- **Subscriptions:** the ingest service subscribes to `town/+/bin/+/dropoff` and `town/+/bin/+/status`.

| Topic | Direction | QoS | When |
|---|---|---|---|
| `town/{town_id}/bin/{device_id}/dropoff` | bin → server | 1 | Every opening |
| `town/{town_id}/bin/{device_id}/status` | bin → server | 0 | Every `status_interval_min` (default 60), and on events |
| `town/{town_id}/bin/{device_id}/cmd` | server → bin | 1 | Commands (extra) |
| `town/{town_id}/bin/{device_id}/ack` | bin → server | 1 | Answer to a command (extra) |

**Why two QoS levels:**
- **A drop-off is money, so it must never be lost.** QoS 1 delivers at least once. Duplicates can happen and are removed using `seq`.
- **A heartbeat can be lost.** The offline alert only fires after 3 missed heartbeats, so QoS 0 (at most once) is enough, and it costs less on a mobile network.

---

## 3. Drop-off (v1)

One message per opening.

**Volume limiter** (fixed litres per opening):
```json
{"v": 1, "device_id": "B017", "seq": 48213, "card_id": "RF-00A3F1",
 "fraction": "secco", "volume_l": 20, "ts": "2026-12-10T07:42:11Z", "fw": "2.4.1"}
```

**Press container** (weighs each drop-off):
```json
{"v": 1, "device_id": "B042", "seq": 1307, "card_id": "RF-0B12C4",
 "fraction": "secco", "weight_g": 3480, "ts": "2026-12-10T18:05:52Z", "fw": "3.1.0"}
```

| Field | Type | Required | Allowed values | Meaning |
|---|---|---|---|---|
| `v` | int | yes | `1` | Payload version |
| `device_id` | string | yes | `B` + 3 digits | Bin that sent it |
| `seq` | int | yes | ≥ 0 | Drop-off counter of this bin |
| `card_id` | string | yes | `RF-` + 6 hex digits, uppercase | Card used to open the bin |
| `fraction` | string | yes | `secco`, `umido`, `carta`, `plastica`, `vetro` | Waste type of this bin |
| `volume_l` | int | volume bins | 1–200 | Litres of one opening |
| `weight_g` | int | press containers | 1–50,000 | Weight from the scale |
| `ts` | string | yes | UTC ISO 8601 | Time of the opening, by the bin's clock |
| `fw` | string | yes | e.g. `2.4.1` | Firmware version |

**Rules:**
- **Volume or weight:** exactly one of `volume_l` / `weight_g`, matching the bin type.
- **Device ID:** `device_id` in the payload must equal the one in the topic.
- **`seq`:** a per-bin counter for drop-offs. It goes up by 1 per opening and is never reused. Status messages have their own counter.
- **Offline bins:** a bin that was offline sends its saved drop-offs later, in order, with their original `seq` and `ts`.
- **Known risk, not handled in v1:** if a bin's board resets and `seq` starts again from 0, new drop-offs would look like duplicates.

---

## 4. Status (v1)

```json
{"v": 1, "device_id": "B017", "seq": 9921, "fill_pct": 63, "battery_v": 3.71,
 "signal_dbm": -87, "reason": "periodic", "ts": "2026-12-10T08:00:00Z"}
```

| Field | Type | Required | Allowed values | Meaning |
|---|---|---|---|---|
| `v` | int | yes | `1` | Payload version |
| `device_id` | string | yes | `B` + 3 digits | |
| `seq` | int | yes | ≥ 0 | Status counter, separate from drop-offs |
| `fill_pct` | int | yes | 0–100 | How full the bin is |
| `battery_v` | number | yes | 0.00–5.00 | Battery voltage |
| `signal_dbm` | int | yes | −130 to −30 | Mobile signal strength |
| `reason` | string | no (default `periodic`) | `periodic`, `full`, `low_battery`, `boot` | Why it was sent |
| `ts` | string | yes | UTC ISO 8601 | Bin's clock |
| `fw` | string | no | | Firmware version |

**Rule:** status messages are only sent live. They are never saved and sent later. That is what makes them usable for measuring the bin's clock (§7).

---

## 5. Command and ack (extra)

**Command** (server → bin):
```json
{"v": 1, "cmd_id": "0193b0d2-7c1e-7a3b-9f10-2d4e5a6b7c8d", "type": "whitelist_update",
 "whitelist_version": 12, "card_ids": ["RF-00A3F1", "RF-0B12C4"]}
```

**Ack** (bin → server):
```json
{"v": 1, "cmd_id": "0193b0d2-7c1e-7a3b-9f10-2d4e5a6b7c8d", "device_id": "B017",
 "result": "ok", "ts": "2026-12-10T09:15:03Z"}
```

- `result` is `ok` or `error`. When it is `error`, an `error` field gives the reason.
- The full card list is about 3,700 cards, roughly 45 KB per message. That is fine for v1. Real systems send only the changes.

---

## 6. Truck file (CSV, model B, extra)

- **File name:** `{truck_id}_{YYYYMMDD}_{shift}.csv`, where the shift is `M` (morning) or `P` (afternoon). Example: `TR03_20261210_M.csv`.
- **Format:** UTF-8, comma separator, dot for decimals, header row. Real Italian exports often use `;` and decimal commas, so the parser has a setting for that.
- **Columns:** `truck_id, ts, tag_id, fraction, weight_kg, lat, lon`. `weight_kg` is empty if the truck has no scale.

```csv
truck_id,ts,tag_id,fraction,weight_kg,lat,lon
TR03,2026-12-10T06:12:40Z,TG-1F09C2,secco,14.2,45.6591,11.6006
TR03,2026-12-10T06:13:05Z,TG-0A77B1,secco,,45.6593,11.6011
```

- **Idempotent:** each row is keyed by file name + a hash of the row, so uploading the same file twice adds nothing.

---

## 7. Validation: what happens to each message

Every message is saved in `raw_messages` first. Then the checks run in this order:

| # | Check | If it fails | Result |
|---|---|---|---|
| 1 | Valid UTF-8 JSON | `invalid_json` | dead_letter |
| 2 | Known `v` | `unknown_version` | dead_letter |
| 3 | Fields, types and ranges match this contract | `schema_error` | dead_letter |
| 4 | Topic `device_id` = payload `device_id` | `topic_mismatch` | dead_letter |
| 5 | `device_id` exists | `unknown_device` | dead_letter |
| 6 | (`device_id`, `seq`) not seen before | duplicate | Skipped, duplicate count + 1 |
| 7 | Card is known and active | `unknown_card` / `blocked_card` | Stored, flagged, `billable: false` |
| 8 | Time checks (below) | `clock_drift` / `late` | Stored, flagged |

**Time rules:**
- **Clock offset:** status messages are sent live, so `ts_received − ts` on a status message is the bin's clock error. The processor saves it in `devices.clock_offset_s`. If it is over **5 minutes**, a `clock_drift` alert opens.
- **Event time of a drop-off:** `ts = ts_device + clock_offset_s`. Drop-offs from a bin with a clock error get the `clock_drift` flag.
- **Late:** a drop-off that arrives more than **1 hour** after its event time gets the `late` flag.
  - It still counts in the month it happened.
  - If that month was already billed, the month is re-run (data model §6, `bill_runs.data_until`).

---

## 8. Faults, with examples

The faults the generator injects (SPEC §7), and what the platform must do with each:

| Fault | Example | Expected result |
|---|---|---|
| Duplicate (QoS 1 resend) | The same drop-off with `seq` 48213 arrives twice | Stored once, duplicate count + 1 |
| Late message | `ts` 07:42, received at 11:05 the same day | Stored with `late`, counted on 10 Dec |
| Malformed payload | `{"v": 1, "device_id": "B017", "seq": 482` (cut off) | dead_letter, `invalid_json` |
| Bad values | `"volume_l": -20` or `"fraction": "metallo"` | dead_letter, `schema_error` |
| Unknown card | `"card_id": "RF-FFFFFF"`, not in `cards` | Stored, `unknown_card`, not billable |
| Wrong clock | Status `ts` 09:00:00Z received at 08:00:00Z: the bin is 1 hour fast | Offset −3600 s, `clock_drift` alert. That bin's drop-offs are moved back 1 hour |
| Bin offline | No status from `B023` for 3 × 60 min | `offline` alert. It closes at the next status |
| Low battery / full bin | `battery_v` under the threshold, `fill_pct` ≥ 90 | `low_battery` / `full` alert |
| Duplicate truck file | `TR03_20261210_M.csv` uploaded twice | The second upload adds 0 rows |

---

## 9. Versioning

- **`v` changes only for breaking changes:** removing or renaming a field, or changing a type or unit.
- **Adding an optional field keeps the same `v`.** Unknown fields are accepted and ignored, but stay in `raw_messages`.
- **During a migration** the decoder accepts both the old and the new version.
- **A message with an unknown `v`** goes to dead_letter as `unknown_version`.
