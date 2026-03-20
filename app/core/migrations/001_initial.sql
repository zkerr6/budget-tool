-- Initial schema for CashCompass

CREATE TABLE IF NOT EXISTS accounts (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL,
    institution TEXT NOT NULL,
    last_import TEXT,
    created_at  TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id      INTEGER PRIMARY KEY,
    name    TEXT UNIQUE NOT NULL,
    icon    TEXT,
    color   TEXT
);

CREATE TABLE IF NOT EXISTS subcategories (
    id          INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL REFERENCES categories(id),
    name        TEXT NOT NULL,
    UNIQUE(category_id, name)
);

CREATE TABLE IF NOT EXISTS transactions (
    id              INTEGER PRIMARY KEY,
    account_id      INTEGER NOT NULL REFERENCES accounts(id),
    date            TEXT NOT NULL,
    post_date       TEXT,
    description     TEXT NOT NULL,
    amount          INTEGER NOT NULL,
    direction       TEXT NOT NULL,
    category_id     INTEGER REFERENCES categories(id),
    subcategory_id  INTEGER REFERENCES subcategories(id),
    hash            TEXT UNIQUE NOT NULL,
    raw_source      TEXT,
    created_at      TEXT DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS category_rules (
    id              INTEGER PRIMARY KEY,
    pattern         TEXT NOT NULL,
    category_id     INTEGER NOT NULL REFERENCES categories(id),
    subcategory_id  INTEGER REFERENCES subcategories(id),
    priority        INTEGER DEFAULT 0,
    source          TEXT DEFAULT 'user'
);

CREATE TABLE IF NOT EXISTS imports (
    id          INTEGER PRIMARY KEY,
    account_id  INTEGER NOT NULL REFERENCES accounts(id),
    filename    TEXT NOT NULL,
    file_hash   TEXT NOT NULL,
    tx_count    INTEGER,
    imported_at TEXT DEFAULT (datetime('now'))
);

-- Seed default categories
INSERT OR IGNORE INTO categories (name, icon, color) VALUES
    ('Restaurants',    '🍔', '#F97316'),
    ('Groceries',      '🛒', '#22C55E'),
    ('Housing',        '🏠', '#3B82F6'),
    ('Transportation', '🚗', '#EAB308'),
    ('Utilities',      '⚡', '#6366F1'),
    ('Entertainment',  '🎬', '#EC4899'),
    ('Shopping',       '🛍️', '#8B5CF6'),
    ('Health',         '💊', '#14B8A6'),
    ('Income',         '💰', '#4ADE80'),
    ('Transfers',      '🔄', '#64748B'),
    ('Uncategorized',  '❓', '#8888A0');
