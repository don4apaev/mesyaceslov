PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

-- ============================================================
-- 1. Текущие годы (одна строка)
-- ============================================================
CREATE TABLE current_year (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    gregorian INTEGER NOT NULL,
    CHECK (gregorian BETWEEN 2000 AND 2200)
);

-- ============================================================
-- 2. Справочники
-- ============================================================
CREATE TABLE work_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE fasting_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE
);

CREATE TABLE fasting_type (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE
);

CREATE TABLE crowning_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE civil_type_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- ============================================================
-- 3. Правила перехода (для переходящих праздников)
-- ============================================================
CREATE TABLE transition_rules (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT
);

-- ============================================================
-- 4. Дни года (текущий год + весь декабрь прошлого в g_month = -1)
-- ============================================================
CREATE TABLE days (
    g_month INTEGER NOT NULL,
    g_day INTEGER NOT NULL,
    work_id INTEGER NOT NULL REFERENCES work_meaning(id),
    fasting_id INTEGER NOT NULL REFERENCES fasting_meaning(id),
    fasting_type_id INTEGER NOT NULL REFERENCES fasting_type(id),
    crowning_id INTEGER NOT NULL REFERENCES crowning_meaning(id),
    j_month INTEGER NOT NULL,
    j_day INTEGER NOT NULL,
    name TEXT NOT NULL,
    PRIMARY KEY (g_month, g_day),
    CHECK (g_month BETWEEN -1 AND 12),
    CHECK (g_day BETWEEN 1 AND 31),
    CHECK (j_month BETWEEN 1 AND 12),
    CHECK (j_day BETWEEN 1 AND 31),
    -- g_month = -1 — только декабрь
    CHECK (g_month != -1 OR (g_day BETWEEN 1 AND 31))
);

-- Индекс для запроса «какие праздники в этот юлианский день»
CREATE INDEX idx_days_julian ON days(j_month, j_day);

-- ============================================================
-- 5. Православные события
-- ============================================================
CREATE TABLE ortodox_events (
    id INTEGER,
    sign INTEGER,
    name_id INTEGER,
    j_month INTEGER,
    j_day INTEGER,
    title TEXT NOT NULL,
    rule_id INTEGER REFERENCES transition_rules(id),
    rule_params TEXT,
    PRIMARY KEY (id),
    CHECK (j_month BETWEEN 1 AND 12),
    CHECK (j_day BETWEEN 1 AND 31),
    CHECK (
        (rule_id IS NULL AND rule_params IS NULL)
        OR
        (rule_id IS NOT NULL AND rule_params IS NOT NULL)
    )
);

CREATE INDEX idx_ortodox_events_julian ON ortodox_events(j_month, j_day);
CREATE INDEX idx_ortodox_events_name_id ON ortodox_events(name_id) WHERE name_id IS NOT NULL;
CREATE INDEX idx_ortodox_events_rule ON ortodox_events(rule_id) WHERE rule_id IS NOT NULL;

-- ============================================================
-- 6. гражданские праздники
-- ============================================================
CREATE TABLE civil_events (
    id INTEGER,
    g_month INTEGER,
    g_day INTEGER,
    civil_type_id INTEGER REFERENCES civil_type_meaning(id),
    name TEXT NOT NULL,
    rule_id INTEGER REFERENCES transition_rules(id),
    rule_params TEXT,
    PRIMARY KEY (id),
    CHECK (g_month BETWEEN 1 AND 12),
    CHECK (g_day BETWEEN 1 AND 31),
    CHECK (
        (rule_id IS NULL AND rule_params IS NULL)
        OR
        (rule_id IS NOT NULL AND rule_params IS NOT NULL)
    )
);

CREATE INDEX idx_civil_events_date ON civil_events(g_month, g_day);
CREATE INDEX idx_civil_events_rule ON civil_events(rule_id) WHERE rule_id IS NOT NULL;


-- ============================================================
-- 7. Именины
-- ============================================================
CREATE TABLE name_days (
    name TEXT NOT NULL,
    name_id INTEGER NOT NULL,
    PRIMARY KEY (name),
    CHECK (length(name) > 0)
);

CREATE INDEX idx_name_days_name_id ON name_days(name_id);
