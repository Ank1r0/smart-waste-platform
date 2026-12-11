# Data sources

Public data used to make the synthetic data realistic. Checked on 2026-12-09.

**Key finding:** no public dataset of individual drop-offs or RFID card events exists. Waste companies keep this data private: it is personal data (who threw what, when). That is why this project uses **synthetic data calibrated on public numbers**.

---

## 1. Real tariff rules (pay-as-you-throw)

### Sandrigo (VI), tariff report 2025, by Soraris S.p.A.
<https://www.soraris.it/docs/all_293_10_Relazione%20Tariffe%20anno%202025%20-%20Comune%20di%20Sandrigo.pdf>

- **How it's measured:** counting emptyings of the household bin, which has a **chip (transponder)** that the operator reads at collection time.
- **Domestic households:** 3,160, plus 104 second homes.

| Members | Households | Fixed €/m² | Variable normalised € | Min. residual emptyings |
|---|---|---|---|---|
| 1 | 954 | 0.342737 | 38.56 | 2 |
| 2 | 857 | 0.399860 | 61.77 | 3 |
| 3 | 564 | 0.440662 | 72.58 | 4 |
| 4 | 491 | 0.473304 | 92.08 | 5 |
| 5 | 147 | 0.505946 | 108.77 | 6 |
| 6+ | 43 | 0.530427 | 120.02 | 7 |

- **Residual (secco):** 120 L bin with chip, **€5.64 per emptying**. Emptyings above the minimum are billed at year end. No drop-offs still means the minimum is charged. A partial year means the minimum is pro-rated.
- **Paper/glass (voluntary 120 L bin):** €2.20 per emptying, minimum 2–7 by household size.
- **Non-domestic container prices per emptying (minimum in brackets):**
  - **Residual:** 120 L €5.64 (2) · 240 L €7.85 (2) · 1,100 L €23.69 (8) · 1,500 L €31.06 (8)
  - **Organic:** 60 L €3.58 (2) · 120 L €7.14 (2) · 240 L €14.28 (2)
  - **Paper/glass/multi-material:** 120 L €2.20 · 240 L €2.80 · 1,100 L €7.70 · 1,500 L €9.80 · 6,000 L €19.70 · 27,000 L €43.60
- **Revenue split:** measured part 26.5%, rest 73.5%.
  - **Fixed + normalised part (€619,968):** domestic €425,918 (68.7%), non-domestic €194,050 (31.3%).
  - **Measured part (€223,580):** domestic €76,328, non-domestic €147,253.

#### Non-domestic users (page 8 of the same report)

478 users, 157,353 m² in total. For businesses, **both** the fixed part and the variable normalised part are **€/m²**, set by category. Categories with zero users are left out.

| Cat. | Category | Users | Area m² | Fixed €/m² | Variable €/m² |
|---|---|---|---|---|---|
| 1 | Museums, libraries, schools, associations, places of worship | 13 | 4,368 | 0.372571 | 0.349726 |
| 1.1 | Town-owned buildings | 6 | 5,012 | 0.222431 | 0.208564 |
| 3 | Garages and warehouses (no direct sales) | 36 | 24,710.64 | 0.333646 | 0.311574 |
| 4 | Campsites, fuel stations, sports facilities | 15 | 5,008 | 0.489347 | 0.458459 |
| 6 | Showrooms, car dealers | 10 | 9,384 | 0.283599 | 0.268335 |
| 8 | Hotels without restaurant | 3 | 1,925 | 0.600563 | 0.564649 |
| 9 | Care homes | 5 | 6,486 | 0.695095 | 0.649855 |
| 10 | Hospitals | 1 | 7,596 | 0.717339 | 0.670839 |
| 11 | Offices, agencies | 50 | 8,712.64 | 0.845236 | 0.791653 |
| 12 | Banks, professional offices | 46 | 6,671.6 | 0.339207 | 0.319841 |
| 13 | Shops: clothes, shoes, books, hardware, durable goods | 33 | 4,544 | 0.784068 | 0.734425 |
| 14 | Newsagents, pharmacies, tobacconists | 6 | 702 | 1.000938 | 0.939810 |
| 15 | Special shops: stamps, fabrics, carpets, antiques | 6 | 1,199 | 0.461543 | 0.433025 |
| 17 | Hairdressers, barbers, beauticians | 20 | 1,417 | 0.822993 | 0.770670 |
| 18 | Carpenters, plumbers, smiths, electricians | 22 | 2,539.28 | 0.572759 | 0.539214 |
| 19 | Body shops, car repair | 12 | 566.2 | 0.784068 | 0.734425 |
| 20 | Industry with production buildings | 75 | 41,282 | 0.511590 | 0.478807 |
| 21 | Craft production of specific goods | 68 | 12,733.32 | 0.606123 | 0.566557 |
| 22 | Restaurants, pizzerias, pubs | 17 | 4,917 | 3.097345 | 2.904000 |
| 24 | Bars, cafés, pastry shops | 17 | 2,427 | 2.202063 | 2.062750 |
| 25 | Supermarkets, bakeries, butchers, food shops | 12 | 4,823.52 | 1.534771 | 1.441508 |
| 27 | Greengrocers, fishmongers, florists, pizza by the slice | 4 | 233 | 3.987068 | 3.736349 |
| 30 | Discos, night clubs | 1 | 96 | 1.062106 | 0.997038 |

**Not in the report, so estimated by us:** which containers each category has, and how often they are emptied. These are tuned so the non-domestic measured revenue is close to €147,253.

#### Price per kg (estimated)

No per-kg price in the Sandrigo report. Derived: €5.64 per 120 L residual emptying ÷ (120 L × 0.146 kg/L = 17.5 kg) ≈ **€0.32/kg**.

Other Soraris tariff reports, with similar structure: [Bolzano Vicentino 2025](https://www.soraris.it/docs/all_293_10_Relazione%20Tariffe%20anno%202025%20-%20Comune%20di%20Bolzano%20Vicentino.pdf), [Torri di Quartesolo 2024](https://www.soraris.it/docs/all_293_9_Relazione%20Tariffe%20anno%202024%20-%20Comune%20di%20Torri%20di%20Quartesolo.pdf), [Quinto Vicentino 2024](https://www.soraris.it/docs/all_293_9_Relazione%20Tariffe%20anno%202024%20-%20Comune%20di%20Quinto%20Vicentino.pdf).

### Venezia Ambiente, PAYT tariffs 2026
<https://veneziaambiente.it/sites/default/files/20260724Assemblea/4_tariffe_tcp/4_approvazione%20TCP%202026.pdf>

- **Average specific weight of residual waste: 0.146 kg/litre**, the average of measured weights for 2025. So a full 120 L bin ≈ 17.5 kg.
- **Two price models proposed:**
  - **Option 1:** €5.80 per emptying, or €4.95 for on-demand emptyings
  - **Option 2:** €20/year (+ €10 per extra 240 L bin), plus €3.60 per emptying (€3.00 on demand)
- **Larger bins:** prices are scaled by volume.

---

## 2. Totals per town (to check overall volumes)

- **ISPRA Catasto Rifiuti:** <https://www.catasto-rifiuti.isprambiente.it/>
  - Per-town data 2010–2024, with tables downloadable as CSV (use the town search on the site).
  - **Italy 2024:** 29.94 million tonnes of urban waste, 67.69% separately collected.
- **ISTAT "Dati per comune":** indicators per town as Excel/CSV.
- **ISTAT report on separate collection 2024–2025:** <https://www.istat.it/wp-content/uploads/2026/10/Report_Raccolta-differenziata_Anni-2024-2025.pdf>
- **ARPAE Emilia-Romagna, urban waste per town** (with collection systems): <https://dati.arpae.it/dataset/rifiuti-urbani-per-comune>
- **Pisa open data**, drop-offs and visits at recycling centres: <https://dati.toscana.it/organization/comune-pisa>

To do: download the Sandrigo / Montecchio Precalcino rows from ISPRA (kg per inhabitant per fraction) and use them for the yearly totals.

---

## 3. Real sensor data (fill levels)

- **City of Melbourne, Argyle Square smart bins:** fill level, last report date, lat/lon (CSV/JSON). <https://discover.data.vic.gov.au/dataset/argyle-square-smart-bins-real-time-status>
- **City of Melbourne, Netvox R718X bin sensor:** fill-level readings. <https://data.gov.au/data/dataset/netvox-r718x-bin-sensor1>
- **Wyndham City, smart bin fill level:** <https://www.data.gov.au/data/dataset/groups/wyndham-smart-bin-fill-level>

Use: realistic fill-level curves and reporting intervals for the `status` messages.

---

## 4. Real equipment purchases (context, not data)

- **ETRA S.p.A.** (Bassano del Grappa) awarded contracts to a Vicenza bin maker. Both were PNRR-funded framework agreements:
  - **Underground 5 m³ bins:** €2,204,240.17, concluded 27/10/2023 ([TED 68583-2024](https://ted.europa.eu/en/notice/068583-2024/pdf))
  - **Multi-user street glass bins:** €846,586.52 ([TED 69250-2024](https://ted.europa.eu/en/notice/069250-2024/pdf))
- These show that **underground** and **multi-user street bins** are being bought in the area right now. Both are modelled as device types.
