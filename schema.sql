-- ═══════════════════════════════════════════════════════
--  KART SAGE – Database Schema  (schema.sql)
--  SQLite 3  ·  Run:  sqlite3 kartsage.db < schema.sql
-- ═══════════════════════════════════════════════════════

-- Drop existing tables for a clean slate
DROP TABLE IF EXISTS cart;
DROP TABLE IF EXISTS items;

-- ── ITEMS TABLE (product catalogue) ─────────────────────
CREATE TABLE items (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    name     TEXT    NOT NULL,
    price    REAL    NOT NULL,
    position TEXT    NOT NULL          -- Aisle code e.g. "A3"
);

-- ── CART TABLE (current shopping session) ───────────────
CREATE TABLE cart (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id  INTEGER NOT NULL,
    name     TEXT    NOT NULL,
    qty      INTEGER NOT NULL DEFAULT 1,
    price    REAL    NOT NULL,         -- total line price (unit_price × qty)
    FOREIGN KEY (item_id) REFERENCES items(id)
);

-- ── SEED: ITEMS CATALOGUE ────────────────────────────────
INSERT INTO items (name, price, position) VALUES
    ('Amul Full Cream Milk',    55.00, 'B1'),
    ('Britannia Biscuits',      45.00, 'A3'),
    ('Basmati Rice 5kg',       480.00, 'C3'),
    ('Maggi Noodles Pack',      55.00, 'D2'),
    ('Colgate Toothpaste',      84.00, 'E1'),
    ('Sunflower Oil 1L',       170.00, 'C2'),
    ('Haldiram Namkeen',        95.00, 'A4'),
    ('Parle-G Biscuits',        20.00, 'A3'),
    ('Aashirvaad Atta 10kg',   550.00, 'C1'),
    ('Bournvita 500g',         340.00, 'B3'),
    ('Dove Soap Pack',         210.00, 'E2'),
    ('Tata Salt 1kg',           21.00, 'C4'),
    ('Lipton Green Tea',       195.00, 'B2'),
    ('Cadbury Dairy Milk',      70.25, 'A1'),
    ('Lays Classic Chips',      30.00, 'A5'),
    ('Tropicana Juice 1L',     120.00, 'F1'),
    ('Nescafe Classic 50g',    275.00, 'B4'),
    ('Kissan Jam',              95.00, 'D3'),
    ('Surf Excel 1kg',         210.00, 'E4'),
    ('Head & Shoulders 200ml', 299.00, 'E3');

-- ── SEED: DEFAULT CART (matches original dummy data) ────
INSERT INTO cart (item_id, name, qty, price) VALUES
    (1,  'Amul Full Cream Milk',    2, 120.00),
    (2,  'Britannia Biscuits',      3, 135.00),
    (3,  'Basmati Rice 5kg',        1, 480.00),
    (4,  'Maggi Noodles Pack',      4, 220.00),
    (5,  'Colgate Toothpaste',      2, 168.00),
    (6,  'Sunflower Oil 1L',        2, 340.00),
    (7,  'Haldiram Namkeen',        2, 190.00),
    (8,  'Parle-G Biscuits',        5, 100.00),
    (9,  'Aashirvaad Atta 10kg',    1, 550.00),
    (10, 'Bournvita 500g',          1, 340.00),
    (11, 'Dove Soap Pack',          1, 210.00),
    (12, 'Tata Salt 1kg',           2,  42.00),
    (13, 'Lipton Green Tea',        1, 195.00),
    (14, 'Cadbury Dairy Milk',      3, 210.75);
