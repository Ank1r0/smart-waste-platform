# Smart Waste Platform — simple version

A small learning project for a junior Python / data role: **ingest smart-bin messages into MongoDB, then bill households with SQL in PostgreSQL.**
Started 2026-12-11. The first, bigger plan and the data generator are in git history (commit `165b6ae`).

---

## 1. Scope

| In | Out (maybe later) |
|---|---|
| Drop-off messages from street bins | Heartbeats, MQTT broker, API, monitoring |
| 3 faults: duplicate, broken JSON, unknown card | Late messages, wrong clocks, outages, blocked cards, bad values |
| Tariff for residual waste (`secco`), households paying per unit | Businesses, per-kg billing, other waste types |

## 2. Input data (on this computer only, not in git)

| Folder | What |
|---|---|
| `data/generated/clean-42/` | 30 days from 2 Nov 2026, no faults. **Start here** |
| `data/generated/simple-42/` | The same 30 days with the 3 faults |
| `data/generated/seed-42/` | All 8 fault types (not needed now) |

In each folder:
- `stream/messages.jsonl`: **the input**, one message per line
- `town/households.jsonl`, `town/cards.jsonl`, `town/devices.jsonl`: lookups
- `faults.jsonl` and `truth/dropoffs.jsonl`: the answer key, to check your result

To get the generator back: `git checkout 165b6ae -- src tests pyproject.toml uv.lock`.

## 3. Drop-off message (the input)

One line of `messages.jsonl`. Skip lines whose topic ends with `/status`.
```json
{"publish_at": "2026-11-02T06:00:33.4Z", "topic": "town/T01/bin/B017/dropoff", "qos": 1,
 "payload": "{\"v\":1,\"device_id\":\"B017\",\"seq\":48213,\"card_id\":\"RF-00A3F1\",\"fraction\":\"secco\",\"volume_l\":20,\"ts\":\"2026-11-02T06:00:32Z\",\"fw\":\"2.4.1\"}"}
```

| Payload field | Meaning |
|---|---|
| `device_id`, `seq` | Which bin, and its drop-off counter. Together they are unique |
| `card_id` | Card used to open the bin |
| `fraction` | Waste type: `secco`, `umido`, `carta`, `plastica`, `vetro` |
| `volume_l` or `weight_g` | Litres per opening, or grams for press containers |
| `ts` | Time of the drop-off (UTC) |

## 4. The 3 faults

| Fault | What it looks like | What to do |
|---|---|---|
| Duplicate | The same payload arrives twice | Store it once: `_id = "B017:48213"` |
| Broken JSON | The payload is cut off | Save it to `dead_letter` |
| Unknown card | `card_id` is not in `cards` | Store it with `household_id: null`, `billable: false` |

## 5. MongoDB collections

| Collection | Content |
|---|---|
| `raw_messages` | Every message as received |
| `dropoffs` | `_id`, `device_id`, `seq`, `card_id`, `household_id` (or null), `fraction`, `volume_l` / `weight_g`, `ts`, `billable` |
| `dead_letter` | `payload`, `error`, `received_at` |
| `households`, `cards`, `devices` | Loaded from `town/` |

## 6. Tariff (Sandrigo 2025, residual waste)

| Members | Fixed €/m² | Variable € per year | Minimum residual units per year |
|---|---|---|---|
| 1 | 0.342737 | 38.56 | 2 |
| 2 | 0.399860 | 61.77 | 3 |
| 3 | 0.440662 | 72.58 | 4 |
| 4 | 0.473304 | 92.08 | 5 |
| 5 | 0.505946 | 108.77 | 6 |
| 6+ | 0.530427 | 120.02 | 7 |

- **One unit = 120 L of residual waste = €5.64.** A 20 L opening is 1/6 of a unit (€0.94).
- Second homes are billed as 1 member.
- **Each month:** 1/12 of the fixed part, 1/12 of the variable part, 1/12 of the minimum, plus units above the yearly minimum.

## 7. PostgreSQL tables

| Table | Content |
|---|---|
| `tariff_classes` | `members`, `fixed_eur_m2`, `variable_eur`, `min_units` (the table above) |
| `monthly_usage` | `household_id`, `month`, `litres`: the MongoDB aggregation result |
| `bill_lines` | `household_id`, `month`, `component`, `amount_eur` |

## 8. Golden test

3 members, 80 m², 9 units (1,080 L) in a year:

| Part | Amount |
|---|---|
| Fixed: 80 × 0.440662 | €35.25 |
| Variable | €72.58 |
| Minimum: 4 × €5.64 | €22.56 |
| Extra: 5 × €5.64 | €28.20 |
| **Total** (the 12 monthly bills add up to this) | **€158.59** |

## 9. Plan

| Day | What |
|---|---|
| 1 | Refresh Python, MongoDB and SQL. Docker: PostgreSQL + MongoDB |
| 2 | Ingest `clean-42` into MongoDB, then handle the 3 faults with `simple-42` |
| 3 | MongoDB aggregation → `monthly_usage` → tariff in SQL, in 3 steps: units × price, + fixed and variable, + minimum |
| 4 | Buffer, README, practise explaining it |

**Done when:**
- every drop-off from `clean-42` is in MongoDB
- with `simple-42`, the counts match `faults.jsonl`
- the golden test passes
