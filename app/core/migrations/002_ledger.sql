-- A content hash is evidence, not identity. Rebuild to remove 001's UNIQUE
-- constraint while keeping the original primary keys and source text.
CREATE TABLE transactions_new (
    id              INTEGER PRIMARY KEY,
    account_id      INTEGER NOT NULL REFERENCES accounts(id),
    date            TEXT NOT NULL,
    post_date       TEXT,
    description     TEXT NOT NULL,
    amount          INTEGER NOT NULL CHECK (typeof(amount) = 'integer'),
    direction       TEXT NOT NULL,
    category_id     INTEGER REFERENCES categories(id),
    subcategory_id  INTEGER REFERENCES subcategories(id),
    hash            TEXT,
    raw_source      TEXT,
    created_at      TEXT DEFAULT (datetime('now')),
    economic_type   TEXT NOT NULL DEFAULT 'unresolved'
                    CHECK (economic_type IN ('expense', 'income', 'refund',
                                             'internal_transfer', 'unresolved')),
    merchant        TEXT,
    type_overridden INTEGER NOT NULL DEFAULT 0 CHECK (type_overridden IN (0, 1)),
    category_overridden INTEGER NOT NULL DEFAULT 0 CHECK (category_overridden IN (0, 1)),
    merchant_overridden INTEGER NOT NULL DEFAULT 0 CHECK (merchant_overridden IN (0, 1)),
    UNIQUE (account_id, id)
);

-- 001 did not distinguish manual assignments from suggestions. Protect both.
INSERT INTO transactions_new (
    id, account_id, date, post_date, description, amount, direction,
    category_id, subcategory_id, hash, raw_source, created_at, category_overridden
)
SELECT id, account_id, date, post_date, description, amount, direction,
       category_id, subcategory_id, hash, raw_source, created_at,
       category_id IS NOT NULL OR subcategory_id IS NOT NULL
FROM transactions;
DROP TABLE transactions;
ALTER TABLE transactions_new RENAME TO transactions;

-- Keep every historical import, including repeated hashes. No reliable foreign
-- key connected these rows to the old ledger, so leave their coverage unknown.
CREATE TABLE imports_new (
    id               INTEGER PRIMARY KEY,
    account_id       INTEGER NOT NULL REFERENCES accounts(id),
    filename         TEXT NOT NULL,
    file_hash        TEXT NOT NULL,
    tx_count         INTEGER,
    imported_at      TEXT DEFAULT (datetime('now')),
    status           TEXT NOT NULL DEFAULT 'legacy',
    validation_state TEXT NOT NULL DEFAULT 'unknown',
    parser           TEXT,
    parser_version   TEXT,
    coverage_start   TEXT,
    coverage_end     TEXT,
    UNIQUE (account_id, id),
    CHECK (
        (status = 'legacy' AND validation_state = 'unknown'
            AND coverage_start IS NULL AND coverage_end IS NULL)
        OR (status = 'failed' AND validation_state = 'failed')
        OR (status = 'approved' AND validation_state IN ('reconciled', 'confirmed_csv')
            AND length(trim(file_hash)) > 0
            AND parser IS NOT NULL AND length(trim(parser)) > 0
            AND parser_version IS NOT NULL AND length(trim(parser_version)) > 0
            AND typeof(tx_count) = 'integer' AND tx_count >= 0
            AND coverage_start IS NOT NULL AND coverage_end IS NOT NULL
            AND date(coverage_start, '+0 days') IS coverage_start
            AND date(coverage_end, '+0 days') IS coverage_end
            AND coverage_start <= coverage_end)
    )
);

INSERT INTO imports_new (id, account_id, filename, file_hash, tx_count, imported_at)
SELECT id, account_id, filename, file_hash, tx_count, imported_at FROM imports;
DROP TABLE imports;
ALTER TABLE imports_new RENAME TO imports;

CREATE UNIQUE INDEX approved_file ON imports(account_id, file_hash)
    WHERE status = 'approved';

CREATE TABLE import_totals (
    import_id       INTEGER NOT NULL REFERENCES imports(id),
    name            TEXT NOT NULL,
    expected_cents  INTEGER NOT NULL CHECK (typeof(expected_cents) = 'integer'),
    extracted_cents INTEGER NOT NULL CHECK (typeof(extracted_cents) = 'integer'),
    PRIMARY KEY (import_id, name)
);

-- A locator identifies an occurrence (e.g. page and row), even if every
-- financial field repeats. Both parents must belong to the same account.
CREATE TABLE source_observations (
    id                 INTEGER PRIMARY KEY,
    account_id         INTEGER NOT NULL,
    import_id          INTEGER NOT NULL,
    transaction_id     INTEGER NOT NULL,
    locator            TEXT NOT NULL CHECK (length(trim(locator)) > 0),
    provider_reference TEXT,
    date               TEXT NOT NULL CHECK (date(date, '+0 days') IS date),
    post_date          TEXT CHECK (date(post_date, '+0 days') IS post_date),
    description        TEXT NOT NULL,
    amount             INTEGER NOT NULL CHECK (typeof(amount) = 'integer'),
    raw_source         TEXT NOT NULL,
    FOREIGN KEY (account_id, import_id) REFERENCES imports(account_id, id),
    FOREIGN KEY (account_id, transaction_id) REFERENCES transactions(account_id, id),
    UNIQUE (import_id, locator),
    UNIQUE (import_id, transaction_id)
);
CREATE INDEX observations_by_transaction ON source_observations(transaction_id);

-- Only confirmed pairs are stored. A known one-sided payment can be typed
-- as an internal transfer without a link.
CREATE TABLE transfer_links (
    debit_id  INTEGER PRIMARY KEY REFERENCES transactions(id),
    credit_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id),
    CHECK (debit_id <> credit_id)
);

CREATE TRIGGER validate_transfer BEFORE INSERT ON transfer_links
WHEN NOT EXISTS (
    SELECT 1 FROM transactions d, transactions c
    WHERE d.id = NEW.debit_id AND c.id = NEW.credit_id
      AND d.account_id <> c.account_id AND d.amount > 0 AND d.amount = -c.amount
      AND d.economic_type = 'internal_transfer' AND c.economic_type = 'internal_transfer'
)
BEGIN
    SELECT RAISE(ABORT, 'Invalid transfer pair');
END;

CREATE TRIGGER replace_transfer BEFORE UPDATE ON transfer_links
BEGIN
    SELECT RAISE(ABORT, 'Remove the old transfer link before relinking');
END;

CREATE TRIGGER protect_transfer BEFORE UPDATE OF amount, account_id, economic_type ON transactions
WHEN (NEW.amount <> OLD.amount OR NEW.account_id <> OLD.account_id
      OR NEW.economic_type <> OLD.economic_type)
 AND EXISTS (SELECT 1 FROM transfer_links WHERE debit_id = OLD.id OR credit_id = OLD.id)
BEGIN
    SELECT RAISE(ABORT, 'Unlink the transfer before changing a leg');
END;
