# Smart Waste Platform — Roadmap

The build plan, step by step. Each **step** becomes one **Jira epic**. Each **checkbox** becomes one **Jira task**.
The details (data model, messages, storage, API) live in [SPEC.md](SPEC.md).

Status: in progress, last updated 2026-12-11. Once the Jira board exists, Jira tracks the status and this file keeps the plan.

---

## Overview

| Step | What | Why here | Target | Status |
|---|---|---|---|---|
| 0 | Spec | Everything depends on it | Thu 10 Dec | ✅ Done |
| 1 | Data generator | The core of the problem. The tests use it too | Thu 10 Dec | 🔄 In progress, about 1 day behind |
| 2 | Thin end-to-end version | Proves the pieces connect | Fri 11 Dec | ⏳ Not started |
| 3 | Correct ingestion | The heart of the KGN job. Spend the most time here | Sat 12 Dec | ⏳ Not started |
| 4 | Monitoring | "Monitoraggio dei servizi" in the ad | Sun 13 Dec (minimal), rest later | ⏳ Not started |
| 5 | Tariff job | Billing correctness + SQL | Sun 13 Dec | ⏳ Not started |
| 6 | Complete the API | "Programmazione backend" | After the interview | ⏳ Not started |
| 7 | Charts | Last, least important for KGN | After the interview | ⏳ Not started |
| 8 | Cloud deploy | Real-world setup on GCP | Later | ⏳ Not started |

Mon 14 Dec: README, architecture diagram, push to GitHub, update the CV.
Tue 15 Dec onward: buffer and interview practice.

---

## Step 0 — Spec ✅ closed 2026-12-10

- [x] Answer the open questions in SPEC.md §16
- [x] Review [docs/data-model.md](docs/data-model.md)
- [x] Review [docs/message-contract.md](docs/message-contract.md), including the fault examples

**Done when:** no open questions are left. The spec goes into git with the first commit of step 1.

## Step 1 — Data generator 🔄 in progress

Plain Python, no MQTT yet.

- [x] Repo skeleton: git, **public** GitHub repo (`Ank1r0/smart-waste-platform`), `.gitignore`; first commit includes the spec and docs
- [x] Python project with uv: `pyproject.toml`, `uv.lock`, Python 3.13, `src/smart_waste_platform/`
- [ ] Commit and push the Python setup
- [x] Tools: ruff and pytest work locally (run tests with `uv run python -m pytest`); mypy is installed
  - Windows Smart App Control blocks mypy on this laptop, so mypy runs only in CI
- [ ] CI: GitHub Actions runs lint, type check and tests on every push and pull request. Add it after the first test exists, because pytest fails when there are no tests
- [ ] Fake town: households (sizes calibrated on Sandrigo), cards, bins by type (volume limiters and press containers)
- [ ] Non-domestic users: Sandrigo's 23 categories with real counts and areas; containers and emptyings estimated
- [ ] Habits: how often each household size uses each waste type
- [ ] Faults from SPEC §7 at the rates given there
- [ ] Fixed random seed: same seed → same output, every time
- [ ] Output as JSON lines files, so later steps and tests can reuse them
- [ ] Unit tests

**Done when:** one command makes a seeded town plus 30 days of events, the output is identical on every run, and CI is green.

## Step 2 — Thin end-to-end version

- [ ] Docker Compose: Mosquitto + MongoDB
- [ ] MongoDB set up like the cloud: single-server replica set, password on, pinned version
- [ ] All settings from the environment (`MONGODB_URI`, `MQTT_HOST`, …), never in code; `.env.example` lists them (moved here from step 1, which has no settings yet)
- [ ] Simulator publishes generator events to the MQTT topics in SPEC §6
- [ ] Ingest service subscribes and saves every message to `raw_messages`
- [ ] FastAPI: `GET /health`, `GET /devices/{id}/dropoffs`
- [ ] Smoke test: one bin → MQTT → MongoDB → API

**Done when:** `docker compose up` plus one command shows drop-offs through the API.

## Step 3 — Correct ingestion

Spend the most time here.

- [ ] Validate messages with pydantic; check the message version `v`
- [ ] Bad messages → `dead_letter` with the error
- [ ] Duplicates: natural key `_id = "{device_id}:{seq}"`; duplicates are counted, not crashed on
- [ ] Late data: accepted and stored with `received_at`; totals stay correct
- [ ] Unknown cards: stored and flagged, never billed
- [ ] Clock drift: keep both the device time and the received time
- [ ] `dropoffs` indexes; `device_status` as a time-series collection
- [ ] One test for every fault in SPEC §7
- [ ] (extra) Truck CSV import, idempotent by file name + row hash

**Done when:** the generator with all faults on gives exactly the expected counts in MongoDB, and sending the same data again changes nothing.

## Step 4 — Monitoring

- [ ] Store status messages (heartbeats) per device
- [ ] Alerts, opened and closed in `alerts`: offline, full, low battery, clock drift
- [ ] `GET /devices?status=offline|full`
- [ ] `/health` checks MongoDB, PostgreSQL and the broker
- [ ] Structured JSON logs in every service
- [ ] Data-quality numbers: dead-letter rate, duplicate rate

**Minimal version for 13 Dec:** the offline alert + `/health`.
**Done when:** stopping a simulated bin opens an "offline" alert, starting it again closes it, and every rule has a test.

## Step 5 — Tariff job

- [ ] PostgreSQL tables: `tariff_rules`, `bill_runs`, `bill_lines`
- [ ] Load the Sandrigo 2025 tariff rules (domestic)
- [ ] MongoDB aggregation: units and kg per user, per waste type, per month
- [ ] Monthly calculation: 1/12 of the fixed, variable and minimum parts, plus units above the yearly minimum (year-to-date)
- [ ] Rounding to cents; December takes the difference so the year adds up
- [ ] Per-kg mode for press containers
- [ ] Decide the price of one street-bin opening (SPEC §16)
- [ ] A re-run for a period replaces that period's lines in one transaction
- [ ] Golden test from SPEC §12: the 12 monthly lines add up to €158.59
- [ ] (extra) Non-domestic users: €/m² by category, container prices and minimums

**Done when:** the golden test passes and running the job twice gives the same result.

## Step 6 — Complete the API

- [ ] All endpoints in SPEC §10
- [ ] JWT auth with two roles: `operator`, `readonly`
- [ ] CSV export per town for its billing software
- [ ] API tests; check the OpenAPI docs page
- [ ] (extra) Whitelist downlink to bins, with acks

**Done when:** every endpoint in SPEC §10 works with auth and has tests.

## Step 7 — Charts

- [ ] Metabase in Docker Compose
- [ ] Dashboard: drop-offs per day, top bins, households above the minimum, open alerts

**Done when:** the dashboard works and a screenshot is in the README.

## Step 8 — Cloud deploy (later)

- [ ] MongoDB Atlas Free cluster on Google Cloud, EU region, same region as the app
- [ ] App on Cloud Run; connection string in Secret Manager
- [ ] Decide where the MQTT broker runs (Cloud Run only accepts HTTP, not plain MQTT): small VM, managed broker, or Pub/Sub behind the MQTT adapter
- [ ] Everything in Terraform: `google` + `mongodbatlas` providers
- [ ] GCP budget alert
- [ ] README section "What production would look like": M10+ three-server cluster, Private Service Connect, continuous backups, EU region for GDPR

**Done when:** the demo URL works and `terraform destroy` removes everything.

---

## Rules for every step

- One Jira task → one branch → one pull request.
- Local MongoDB is as strict as the cloud one: replica set, password, pinned version. The code only reads `MONGODB_URI`, so moving to Atlas or a VM means changing one setting.
- Secrets only in `.env` (git-ignored). `.env.example` goes in git.
- Every step ends with green tests and green CI.
- Explain-back rule (SPEC §15): I can explain every file out loud in English.

---

## Jira + GitHub workflow

- **Jira:** free plan, project **Smart Waste Platform**, key **SWP**, Kanban board.
- **Board columns:** To Do → In Progress → In Review (pull request open) → Done (pull request merged).
- **Epics and tasks:** one epic per step above, one task per checkbox.
- **Connect GitHub:** install the free **GitHub for Jira** app from Atlassian and link the repo. Each Jira task then shows its branches, commits, pull requests and CI builds.
- **Put the Jira key everywhere:**
  - branch: `SWP-12-dedupe-dropoffs`
  - commit: `SWP-12 Use device_id:seq as the drop-off key`
  - pull request title: `SWP-12 Dedupe drop-offs`
- **Smart commits (optional):** `SWP-12 #comment Handles QoS 1 redelivery` or `#time 1h` in a commit message updates the Jira task. They only work if the git commit email matches the Jira account email.
- **Automation (optional):** a Jira rule moves a task to Done when its pull request is merged. The free plan limits how many automation runs you get per month.
