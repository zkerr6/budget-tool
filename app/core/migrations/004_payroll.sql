-- Payroll has its own approval history. A pay period never implies account coverage.
CREATE TABLE paychecks (
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    file_hash TEXT NOT NULL UNIQUE CHECK(length(file_hash)=64),
    provider TEXT NOT NULL,
    parser TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    period_start TEXT NOT NULL CHECK(date(period_start,'+0 days') IS period_start),
    period_end TEXT NOT NULL CHECK(date(period_end,'+0 days') IS period_end AND period_end>=period_start),
    pay_date TEXT NOT NULL CHECK(date(pay_date,'+0 days') IS pay_date),
    gross INTEGER NOT NULL CHECK(typeof(gross)='integer'),
    net INTEGER NOT NULL CHECK(typeof(net)='integer'),
    imported_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(provider, period_start, period_end, pay_date, gross, net)
);

CREATE TABLE payroll_items (
    id INTEGER PRIMARY KEY,
    paycheck_id INTEGER NOT NULL REFERENCES paychecks(id),
    section TEXT NOT NULL,
    label TEXT NOT NULL,
    current INTEGER CHECK(current IS NULL OR typeof(current)='integer'),
    ytd INTEGER CHECK(ytd IS NULL OR typeof(ytd)='integer'),
    locator TEXT NOT NULL,
    CHECK(current IS NOT NULL OR ytd IS NOT NULL)
);
CREATE INDEX paycheck_detail ON payroll_items(paycheck_id);

CREATE TABLE payroll_controls (
    paycheck_id INTEGER NOT NULL REFERENCES paychecks(id),
    name TEXT NOT NULL,
    expected INTEGER NOT NULL CHECK(typeof(expected)='integer'),
    extracted INTEGER NOT NULL CHECK(typeof(extracted)='integer' AND expected=extracted),
    PRIMARY KEY(paycheck_id,name)
);

-- A net-pay row is eligible only when the statement does not list allocations.
CREATE VIEW payroll_allocations AS
SELECT i.id, i.paycheck_id, p.pay_date, i.label, i.current AS amount
FROM payroll_items i JOIN paychecks p ON p.id=i.paycheck_id
WHERE i.section='Direct deposit' OR
    (i.section='Summary' AND i.label='Net pay' AND i.current>0 AND NOT EXISTS
     (SELECT 1 FROM payroll_items d WHERE d.paycheck_id=p.id AND d.section='Direct deposit'));

CREATE TABLE deposit_links (
    item_id INTEGER PRIMARY KEY REFERENCES payroll_items(id),
    transaction_id INTEGER NOT NULL UNIQUE REFERENCES transactions(id)
);

CREATE INDEX payroll_deposit_lookup ON transactions(amount,date);

CREATE VIEW payroll_candidates AS
SELECT d.id AS item_id, t.id AS transaction_id, a.name AS account, t.date, t.post_date,
       t.description, t.economic_type
FROM payroll_allocations d JOIN transactions t ON t.amount=-d.amount
JOIN accounts a ON a.id=t.account_id
WHERE a.type='checking' AND t.economic_type IN ('income','unresolved')
  AND (abs(julianday(t.date)-julianday(d.pay_date))<=5
    OR abs(julianday(t.post_date)-julianday(d.pay_date))<=5);

CREATE TRIGGER check_deposit BEFORE INSERT ON deposit_links
WHEN NOT EXISTS (SELECT 1 FROM payroll_candidates WHERE item_id=NEW.item_id
                 AND transaction_id=NEW.transaction_id)
BEGIN
    SELECT RAISE(ABORT,'Invalid deposit match');
END;

CREATE TRIGGER replace_deposit BEFORE UPDATE ON deposit_links
BEGIN
    SELECT RAISE(ABORT,'Unlink the deposit first');
END;

-- A later correction to a transfer or refund always takes precedence.
CREATE TRIGGER release_deposit AFTER UPDATE OF economic_type, amount, account_id, date, post_date ON transactions
WHEN EXISTS (SELECT 1 FROM deposit_links WHERE transaction_id=NEW.id)
BEGIN
    DELETE FROM deposit_links WHERE transaction_id=NEW.id AND NOT EXISTS
        (SELECT 1 FROM payroll_candidates c WHERE c.item_id=deposit_links.item_id
            AND c.transaction_id=NEW.id);
END;
