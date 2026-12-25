-- ============================================================
-- 1. Справочники
-- ============================================================
CREATE TABLE content_type_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    mark TEXT NOT NULL UNIQUE
);

CREATE TABLE day_type_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    mark TEXT NOT NULL UNIQUE
);

CREATE TABLE platform_meaning (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

-- ============================================================
-- 2. Таблица пользователей
-- ============================================================
CREATE TABLE users (
    id INTEGER NOT NULL,
    platform INTEGER NOT NULL REFERENCES platform_meaning(id),
    admin BOOLEAN DEFAULT 0,
    mailing BOOLEAN DEFAULT NULL,
    timezone INTEGER DEFAULT 3,
    PRIMARY KEY (id, platform)
);

-- ============================================================
-- 3. Рассылки по типу, дням, времени
-- ============================================================
CREATE TABLE mailings (
    id INTEGER NOT NULL,
    platform INTEGER NOT NULL,
    content_type INTEGER NOT NULL REFERENCES content_type_meaning(id),
    day_type INTEGER REFERENCES day_type_meaning(id),
    hour_utc INTEGER,                -- NULL = рассылка отключена
    PRIMARY KEY (id, platform, content_type),
    FOREIGN KEY (id, platform) REFERENCES users(id, platform)
);

-- ============================================================
-- 4. Заполнение справочников
-- ============================================================
INSERT INTO content_type_meaning  (id, name, mark) VALUES
    (0, '📅 Гражданские праздники', 'civil'),
    (1, '☦️ Церковные праздники', 'holy'),
    (2, '🔮 Предсказания', 'sign');

INSERT INTO day_type_meaning  (id, name, mark) VALUES
    (1, 'за сегодня', 'tdy'),
    (2, 'на завтра', 'tmr');

INSERT INTO platform_meaning  (id, name) VALUES
    (0, 'ВК'),
    (1, 'Telegram');