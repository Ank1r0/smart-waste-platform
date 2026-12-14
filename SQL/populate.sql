-- Smart Waste Platform: create the tables and load the clean-42 data.
-- Safe to run again: it drops and rebuilds everything.

-- 0. Clean start
DROP TABLE IF EXISTS bill_lines, monthly_usage, unit_price, tariff_classes,
                     dropoffs, cards, devices, households CASCADE;
DROP TABLE IF EXISTS raw_households, raw_cards, raw_devices, raw_dropoffs;

-- 1. Load the JSON lines files into temporary tables: one JSON object per row.
--    (The odd QUOTE/DELIMITER characters never appear in the files, so each line stays whole.)
CREATE TEMP TABLE raw_households (doc jsonb);
CREATE TEMP TABLE raw_cards      (doc jsonb);
CREATE TEMP TABLE raw_devices    (doc jsonb);
CREATE TEMP TABLE raw_dropoffs   (doc jsonb);

COPY raw_households FROM '/data/clean-42/town/households.jsonl'  WITH (FORMAT csv, QUOTE E'\x01', DELIMITER E'\x02');
COPY raw_cards      FROM '/data/clean-42/town/cards.jsonl'       WITH (FORMAT csv, QUOTE E'\x01', DELIMITER E'\x02');
COPY raw_devices    FROM '/data/clean-42/town/devices.jsonl'     WITH (FORMAT csv, QUOTE E'\x01', DELIMITER E'\x02');
COPY raw_dropoffs   FROM '/data/clean-42/truth/dropoffs.jsonl'   WITH (FORMAT csv, QUOTE E'\x01', DELIMITER E'\x02');

-- 2. Town tables
CREATE TABLE households (
    household_id text PRIMARY KEY,
    kind         text NOT NULL CHECK (kind IN ('domestic', 'second_home', 'non_domestic')),
    members      int,                       -- null for businesses
    category     text,                      -- businesses only
    area_m2      numeric(10,2) NOT NULL,
    zone         text NOT NULL,
    measure_mode text NOT NULL CHECK (measure_mode IN ('unit', 'kg')),
    start_date   date NOT NULL
);

INSERT INTO households
SELECT doc->>'household_id',
       doc->>'kind',
       (doc->>'members')::int,
       doc->>'category',
       (doc->>'area_m2')::numeric,
       doc->>'zone',
       doc->>'measure_mode',
       (doc->>'start_date')::date
FROM raw_households;

CREATE TABLE cards (
    card_id      text PRIMARY KEY,
    household_id text NOT NULL REFERENCES households,
    status       text NOT NULL CHECK (status IN ('active', 'blocked')),
    issued_at    timestamptz NOT NULL,
    blocked_at   timestamptz
);

INSERT INTO cards
SELECT doc->>'card_id',
       doc->>'household_id',
       doc->>'status',
       (doc->>'issued_at')::timestamptz,
       (doc->>'blocked_at')::timestamptz
FROM raw_cards;

CREATE TABLE devices (
    device_id        text PRIMARY KEY,
    type             text NOT NULL,         -- volume_limiter, underground, press_container
    fraction         text NOT NULL,         -- secco, umido, carta, plastica, vetro
    zone             text NOT NULL,
    capacity_l       int  NOT NULL,
    opening_volume_l int,                   -- null for press containers
    lat              double precision,
    lon              double precision
);

INSERT INTO devices
SELECT doc->>'device_id',
       doc->>'type',
       doc->>'fraction',
       doc->>'zone',
       (doc->>'capacity_l')::int,
       (doc->>'opening_volume_l')::int,
       (doc->'location'->>'lat')::double precision,
       (doc->'location'->>'lon')::double precision
FROM raw_devices;

-- 3. Drop-offs (the clean truth). Primary key = the same dedupe key as in MongoDB.
CREATE TABLE dropoffs (
    device_id    text NOT NULL REFERENCES devices,
    seq          int  NOT NULL,
    ts           timestamptz NOT NULL,
    household_id text NOT NULL REFERENCES households,
    card_id      text NOT NULL REFERENCES cards,
    fraction     text NOT NULL,
    volume_l     int,                       -- volume bins
    weight_g     int,                       -- press containers
    PRIMARY KEY (device_id, seq)
);

INSERT INTO dropoffs
SELECT doc->>'device_id',
       (doc->>'seq')::int,
       (doc->>'ts')::timestamptz,
       doc->>'household_id',
       doc->>'card_id',
       doc->>'fraction',
       (doc->>'volume_l')::int,
       (doc->>'weight_g')::int
FROM raw_dropoffs;

CREATE INDEX ON dropoffs (household_id, ts);

-- 4. Tariff (Sandrigo 2025, residual waste)
CREATE TABLE tariff_classes (
    members      int PRIMARY KEY,           -- 6 means "6 or more"; second homes use 1
    fixed_eur_m2 numeric(10,6) NOT NULL,
    variable_eur numeric(10,2) NOT NULL,    -- per household per year
    min_units    int NOT NULL               -- yearly minimum of 120 L units
);

INSERT INTO tariff_classes VALUES
    (1, 0.342737,  38.56, 2),
    (2, 0.399860,  61.77, 3),
    (3, 0.440662,  72.58, 4),
    (4, 0.473304,  92.08, 5),
    (5, 0.505946, 108.77, 6),
    (6, 0.530427, 120.02, 7);

CREATE TABLE unit_price (
    litres_per_unit int NOT NULL,
    price_eur       numeric(8,2) NOT NULL
);

INSERT INTO unit_price VALUES (120, 5.64);

-- 5. Monthly residual litres per household (Italian months).
--    Later this comes from the MongoDB aggregation; for now it's computed here.
CREATE TABLE monthly_usage (
    household_id text REFERENCES households,
    month        date,                      -- first day of the month
    litres       int NOT NULL,
    PRIMARY KEY (household_id, month)
);

INSERT INTO monthly_usage
SELECT d.household_id,
       date_trunc('month', d.ts AT TIME ZONE 'Europe/Rome')::date AS month,
       sum(d.volume_l)
FROM dropoffs d
JOIN households h USING (household_id)
WHERE d.fraction = 'secco'
  AND h.measure_mode = 'unit'
GROUP BY 1, 2;

-- 6. Bills: empty. Filling this table is your exercise.
CREATE TABLE bill_lines (
    household_id text REFERENCES households,
    month        date,
    component    text CHECK (component IN ('fixed', 'variable', 'minimum', 'extra')),
    amount_eur   numeric(12,2) NOT NULL,
    PRIMARY KEY (household_id, month, component)
);

-- 7. Check: how many rows in each table
SELECT 'households' AS table_name, count(*) FROM households
UNION ALL SELECT 'cards',          count(*) FROM cards
UNION ALL SELECT 'devices',        count(*) FROM devices
UNION ALL SELECT 'dropoffs',       count(*) FROM dropoffs
UNION ALL SELECT 'tariff_classes', count(*) FROM tariff_classes
UNION ALL SELECT 'monthly_usage',  count(*) FROM monthly_usage;