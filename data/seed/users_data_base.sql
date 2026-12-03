CREATE TABLE IF NOT EXISTS users (
    id INTEGER NOT NULL,
    type INTEGER NOT NULL,
    admin BOOLEAN DEFAULT 0,
    mailing BOOLEAN DEFAULT NULL,
    timezone INTEGER DEFAULT 3,
    today INTEGER DEFAULT NULL,
    tomorrow INTEGER DEFAULT NULL,
    PRIMARY KEY (id, type)
);
CREATE INDEX idx_users_mailing_today ON users(type, mailing, today);
CREATE INDEX idx_users_mailing_tomorrow ON users(type, mailing, tomorrow);