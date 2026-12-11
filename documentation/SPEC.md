# Smart Waste Platform — Spec

**Status:** v1.0 (2026-12-10). Decisions are in §16. One small question is left for step 5.
**Data:** synthetic only. Real-world numbers used for calibration are in [DATA_SOURCES.md](DATA_SOURCES.md).

---

## 1. Goal

A learning and portfolio project: an **event-driven IoT telemetry and pay-as-you-throw (PAYT) billing platform**. It is modelled on how Italian smart waste-collection systems work (smart bins, RFID cards, collection trucks, tariff per household). It is close to such systems but is not a copy of any company's product.

Skills it must prove:

| Skill | Where in the project |
|---|---|
| Python backend (APIs, services) | decoder, processor, file ingest, FastAPI |
| MongoDB (beyond CRUD) | natural-key dedupe, time-series heartbeats, indexes, aggregation pipeline, flexible device schema |
| SQL | tariff tables and bill lines in PostgreSQL |
| MQTT / IoT data | simulator → broker → services, plus downlink commands to bins |
| Data correctness | validation, deduplication, late data, dead-letter, idempotent tariff runs |
| Monitoring services | heartbeats, offline and full alerts, `/health`, structured logs |
| DevOps | Dockerfiles, Docker Compose, GitHub Actions (later: Kubernetes, cloud deploy) |

Positioning for general Python jobs: the domain is the example. The patterns (event ingestion, idempotency, usage-based billing, monitoring) are generic. Keep MQTT behind one adapter so it can be swapped for Kafka or RabbitMQ.

---

## 2. Real-world model we imitate

Two collection models exist in Veneto. The simulator supports both.

**A. Street smart bins (event per drop-off)**
- A citizen opens the bin with an **RFID card** (or a phone app over Bluetooth).
- The bin checks the card against a **local allowed list (whitelist)**.
- Each opening is one **drop-off**. It is measured either as a fixed volume (a volume limiter opening, e.g. 20 L) or by weight (a press container with scales).
- The bin's electronic board sends each drop-off to the server over **MQTT** (on a mobile network), plus periodic **status** messages (fill level, battery, signal).
- The server can send **commands back** to the bin (whitelist update, configuration).

**B. Door-to-door household bins (event per emptying)**
- Each household has its own bin (e.g. 120 L for residual waste) with an **RFID transponder**.
- The **collection truck** reads the tag at each emptying (optionally weighs it).
- At the end of the shift the truck **uploads a batch file**. This is the older file/FTP path.

**Tariff (PAYT), simplified from real Veneto tariff reports:**
- **Domestic households:**
  - **Fixed part:** €/m² by household size.
  - **Variable, normalised part:** € per household by household size.
- **Non-domestic users** (businesses, offices, public buildings): the fixed and the variable normalised parts are both €/m², set by business category. A restaurant pays far more per m² than a warehouse.
- **Variable, measured part ("puntuale"):** what the user actually threw away, measured in one of two ways:
  - **Per unit:** a truck emptying or a street-bin opening × price per unit. Bigger containers cost more per unit.
  - **Per kg:** the weight from press containers × price per kg.
  - Each user type has a **yearly minimum** that is always charged, even with no drop-offs.
  - In real life, units above the minimum are billed at year end (*conguaglio*), and a partial year pro-rates the minimum (rounded to a whole number).

**Our billing (decided 2026-12-10): monthly bill lines.** Each month a user gets:
- 1/12 of the fixed part and 1/12 of the variable normalised part
- 1/12 of the yearly minimum
- the units (or kg) above the yearly minimum, counted year-to-date, in the month they happen

Each line is rounded to cents. December takes the rounding difference, so the 12 months add up exactly to the yearly amount. A user who starts or leaves mid-year pays only for the months they were active, and the minimum is pro-rated as in the real rule.

---

## 3. Architecture

```
[Bin simulator ×N] ──MQTT──> [Mosquitto] ──> [Decoder] ──> [Processor] ──> [MongoDB]
[Truck simulator] ──CSV files──> [File ingest] ───────────────────────────┘        │
                                                                                    ├─> [Tariff job] ──> [PostgreSQL] ──> [Metabase]
[FastAPI] <── households, bins, drop-offs, tariffs, exports ────────────────────────┘
    └── POST /whitelist ──MQTT──> back to the bins
[Monitor] ── heartbeats / offline / full / service health ──> alerts (MongoDB) + logs
```

---

## 4. Components: real system → our version → gap it closes

| Real system | Our version | Gap it closes |
|---|---|---|
| Smart bins with an electronic board (volume limiter, press container, underground) | Python simulator with 3 device types that send different fields | MongoDB flexible schema, device data |
| RFID card or app opens the bin | Synthetic households with card IDs; bin checks its stored whitelist | Whitelist logic |
| MQTT over mobile network | Mosquitto broker in Docker | MQTT |
| Truck reads household bin tags, uploads files | Truck simulator writes a CSV per shift into a folder | Batch file ingestion |
| Decode service → queue/processing service → database | Two Python services: decoder + processor | Python backend services |
| Database | MongoDB (drop-offs with a natural key, heartbeats as time-series, devices, households, cards) | Advanced MongoDB |
| Tariff per household | Monthly tariff job → PostgreSQL | SQL, billing correctness |
| Web management platform | FastAPI + Metabase dashboard | Python API, reports |
| Remote configuration | API → MQTT command to bins | Two-way device communication |
| Monitoring | Heartbeats, offline/full alerts, `/health`, logs | Monitoring services |
| Kubernetes | Docker Compose (optional: kind) | DevOps |

---

## 5. Data model

Full model: **[docs/data-model.md](docs/data-model.md)**. It lists every field with its type and unit, where it is stored, keys and indexes, and the bronze/silver/gold layers.

Main entities:
- **Reference data:** towns, households (every billed user), cards, devices, whitelists
- **Events:** drop-offs, heartbeats, truck emptyings, alerts
- **Billing:** tariff tables, bill runs, bill lines

---

## 6. Message contract (MQTT + files)

Full contract: **[docs/message-contract.md](docs/message-contract.md)**. It covers topics and QoS, every payload field, validation order, time rules, one example per fault, and versioning.

Key points:
- JSON only. Topics `town/{town_id}/bin/{device_id}/dropoff|status|cmd|ack`.
- Drop-offs use QoS 1 (never lost, duplicates possible). Heartbeats use QoS 0.
- **Dedupe key = (`device_id`, `seq`).**
- Truck files are CSV, one per truck per shift, and idempotent by file name + row hash.

---

## 7. Synthetic data

**Town (calibrated on Sandrigo (VI) 2025, see DATA_SOURCES.md):**
- 3,160 domestic households, by size: 1 person 954, 2 people 857, 3 people 564, 4 people 491, 5 people 147, 6+ people 43. Plus 104 second homes.
- About 60 street bins across 5 fractions (model A), and household 120 L residual bins (model B). Some street bins are press containers that weigh each drop-off (`weight_g`).
- 478 non-domestic users in 23 business categories. Counts, floor areas and €/m² rates are real (Sandrigo 2025). Container sizes per category and how often they are emptied are **estimated**, then tuned so their yearly measured revenue is close to the real €147,253.

**Behaviour (first guesses, to be tuned):**
- Residual (`secco`) 120 L bin emptied above the yearly minimum for most households. Typical: minimum + 0–8 extra per year.
- Residual weight ≈ 0.146 kg/L → a full 120 L bin ≈ 17.5 kg. Fill level per emptying varies.
- Street bins: drop-offs cluster in mornings and evenings, more on weekends. Bigger households drop more often.
- Bins fill up between collection rounds. Full bins refuse openings until emptied.
- Press containers: about one bag per drop-off, 1–6 kg (estimate).

**Faults to inject (rates configurable):**

| Fault | Default rate | What the platform must do |
|---|---|---|
| Duplicate message (QoS 1 resend) | 2% | Store once (dedupe on device_id + seq) |
| Late message (bin offline, sends buffer later) | 1% of devices per day | Accept, count in the right period |
| Malformed / undecodable payload | 0.5% | Send to dead-letter with reason |
| Unknown or blocked card | 0.5% | Reject or flag; never bill an unknown household |
| Wrong device clock | 1 device in 30 | Detect drift (ts_device vs ts_received), correct or flag |
| Device offline for hours/days | 1 device in 50 per week | Offline alert from missing heartbeats |
| Low battery / full bin | natural | Alerts |
| Duplicate truck file upload | occasional | Idempotent file ingest |

**One generator for everything:** a seeded Python library. Small fixed datasets for tests, continuous time-accelerated stream for the demo.

**Privacy:** card IDs and household IDs are random. No real personal data. (In real life drop-offs are personal data under GDPR. Mention pseudonymisation in the README.)

---

## 8. Services

| Service | Tech | Job |
|---|---|---|
| `simulator` | Python, paho-mqtt | Publishes drop-offs and status; obeys downlink commands |
| `truck-sim` | Python | Writes truck CSV files |
| `broker` | Mosquitto | MQTT |
| `decoder` | Python | Subscribes, validates (pydantic), decodes versions, sends bad messages to dead-letter |
| `processor` | Python | Dedupes, enriches (household from card), writes MongoDB |
| `file-ingest` | Python | Watches folder, idempotent CSV import |
| `api` | FastAPI | Read API, exports, whitelist commands, JWT auth |
| `tariff-job` | Python | Computes bill lines → PostgreSQL; idempotent re-runs |
| `monitor` | Python | Offline/full/low-battery/clock-drift alerts, service health |
| `mongodb`, `postgres` | Docker images | Storage |
| `metabase` | optional | Charts |

---

## 9. Storage

Details: [docs/data-model.md](docs/data-model.md).

**MongoDB**
- `raw_messages`: every message as received (TTL 30 days)
- `dropoffs`: a regular collection with the natural key `_id = "{device_id}:{seq}"`. It is **not** time-series, because time-series collections can't have unique indexes.
- `device_status`: a time-series collection (heartbeats; duplicates do no harm)
- `emptyings`: truck events, natural key `_id = "{file_name}:{row_hash}"`
- `devices`, `households`, `cards`, `whitelists`
- `dead_letter`: payload, error code, received_at
- `alerts`: at most one open alert per bin and type

**PostgreSQL**
- `tariff_classes`, `measured_prices`, `minimums`, `bill_runs`, `bill_subjects`, `bill_lines`
- A re-run for the same month inserts the new lines and marks the old run `replaced`, in one transaction.

---

## 10. API (first endpoints)

- `GET /health`
- `GET /households/{id}` · `GET /households/{id}/dropoffs?from=&to=`
- `GET /devices?status=offline|full` · `GET /devices/{id}/status`
- `GET /tariffs/{year}/households/{id}`: bill lines with minimum / counted / billable
- `GET /exports/{town_id}/tariff/{year}.csv`: export for the town's billing software
- `POST /towns/{town_id}/whitelist`: publish a new allowed list to bins; track acks
- Auth: JWT, two roles (`operator`, `readonly`)

---

## 11. Monitoring

- **Offline:** no status message for > 3 × expected interval
- **Full:** fill_pct ≥ 90
- **Low battery:** battery_v below threshold
- **Clock drift:** |ts_device − ts_received| above threshold
- **Data quality:** dead-letter rate per hour, duplicate rate per device
- Structured JSON logs in every service; `/health` checks Mongo, Postgres, broker

---

## 12. Quality and DevOps

- Python 3.12+, type hints, `ruff`, `mypy`, `pytest` (+ coverage)
- One Dockerfile per service; `docker compose up` runs everything
- GitHub Actions: lint, type-check, tests
- Secrets only in `.env` (never in code)
- **Golden test (tariff):** a 3-person household with 80 m² and 9 residual emptyings, using the Sandrigo 2025 numbers:
  - fixed part: 80 × 0.440662 = €35.25
  - variable normalised part: €72.58
  - minimum: 4 × €5.64 = €22.56
  - extra: 5 × €5.64 = €28.20
  - the 12 monthly bill lines add up to the yearly total: €35.25 + €72.58 + €22.56 + €28.20 = **€158.59**

---

## 13. Build order (with "done" criteria)

Tasks, target dates and the Jira + GitHub workflow for each step: [ROADMAP.md](ROADMAP.md).

| Step | What | Done when |
|---|---|---|
| 0 | This spec | Agreed and committed |
| 1 | Data generator (plain Python, no MQTT) | Seeded town + events + faults; unit tests pass |
| 2 | Thin end-to-end slice | One bin → MQTT → decoder → MongoDB → `GET /devices/{id}/...` works in Docker Compose |
| 3 | Correct ingestion | Dedupe, late data, dead-letter, unknown cards; tests for every fault in §7 |
| 4 | Monitoring | Offline/full/battery/drift alerts; `/health` |
| 5 | Tariff job → PostgreSQL | Golden test passes; re-run is idempotent |
| 6 | Complete API + exports | Endpoints in §10 with auth |
| 7 | Charts | Metabase dashboard (drop-offs per day, top bins, households above minimum) |

---

## 14. Scope

**Core (about 5–6 days):** steps 1–5 with the street-bin model (A): volume openings and press-container weights, the domestic tariff per unit and per kg, monthly bill lines.
**Extras:**
- non-domestic users in the tariff (they are in the generated data from step 1)
- the truck CSV path (model B)
- whitelist downlink with acks
- Metabase (CI is part of step 1, see ROADMAP.md)
- kind/Kubernetes
**Later, for general Python jobs:**
- deploy to GCP (Cloud Run) with Terraform
- a small Django back-office
- a simple React dashboard

---

## 15. Working with AI agents

- The agent builds from this spec, one step at a time. Each step ends with green tests.
- The agent does the boilerplate (Docker, project setup, simulator, README).
- **I write or rewrite the core myself:** dedupe, MongoDB aggregation, tariff calculation, API endpoints.
- **Explain-back rule:** after each step, I can explain every file out loud in English without notes.
- The README has a short section on how AI agents were used.

---

## 16. Decisions (2026-12-10)

| Question | Decision |
|---|---|
| Message format | JSON only. No binary payload. |
| Tariff period | Monthly bill lines, with the yearly minimum spread over the months (see §2). |
| Street-bin openings vs truck emptyings | Working assumption: both count as **units**. The price of one opening is decided in step 5 (one option: scale by volume, so a 20 L opening = 20/120 × €5.64 ≈ €0.94). |
| Weight-based tariff | Yes: **per kg** for press containers. Estimated price €0.32/kg (€5.64 per 120 L emptying ÷ 17.5 kg). The yearly minimum is converted to kg the same way. |
| Non-domestic users | Included, using estimates. Categories, counts, areas and €/m² rates are real (Sandrigo 2025). Containers and emptyings are estimated and tuned to the real measured revenue. |
| Repo name | `smart-waste-platform` (display name "Smart Waste Platform"). |

**Still open:** the price of one street-bin opening (step 5).
