CREATE TABLE IF NOT EXISTS calendar (
    day INTEGER PRIMARY KEY CHECK(day > 0),
    sale_date TEXT UNIQUE NOT NULL,
    week INTEGER NOT NULL CHECK(week > 0)
);
CREATE TABLE IF NOT EXISTS series (
    series_id INTEGER PRIMARY KEY,
    source_id TEXT UNIQUE NOT NULL,
    store TEXT NOT NULL,
    item TEXT NOT NULL,
    department TEXT NOT NULL,
    category TEXT NOT NULL,
    state TEXT NOT NULL,
    UNIQUE(store, item)
);
CREATE TABLE IF NOT EXISTS prices (
    store TEXT NOT NULL,
    item TEXT NOT NULL,
    week INTEGER NOT NULL CHECK(week > 0),
    cents INTEGER NOT NULL CHECK(cents > 0),
    PRIMARY KEY(store, item, week)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS sales (
    series_id INTEGER REFERENCES series NOT NULL,
    day INTEGER REFERENCES calendar NOT NULL,
    units INTEGER NOT NULL CHECK(units >= 0),
    PRIMARY KEY(series_id, day)
) WITHOUT ROWID;
CREATE VIEW IF NOT EXISTS daily_sales AS
SELECT s.store, s.item, c.sale_date, a.units, p.cents AS price_cents
FROM sales a JOIN series s USING(series_id) JOIN calendar c USING(day)
LEFT JOIN prices p ON p.store=s.store AND p.item=s.item AND p.week=c.week;
