PRAGMA user_version = 0;
CREATE TABLE ledger_v0 (
  limit_amount INTEGER NOT NULL,
  spent_amount INTEGER NOT NULL,
  reserved_amount INTEGER NOT NULL
);
CREATE TABLE requests_v0 (
  seq INTEGER PRIMARY KEY,
  key TEXT UNIQUE NOT NULL,
  amount INTEGER NOT NULL,
  state TEXT NOT NULL
);
INSERT INTO ledger_v0 VALUES (10, 7, 2);
INSERT INTO requests_v0 VALUES (1, 'legacy-done', 7, 'COMPLETED');
INSERT INTO requests_v0 VALUES (2, 'legacy-pending', 2, 'PREPARED');
