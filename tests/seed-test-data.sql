-- Known test data for the isolated test stack (docker-compose.test.yml).
-- Loaded by the "seed" service AFTER the Alembic migrations created the tables.
-- Schema lives in migrations/, test data lives here: the two are kept separate.
--
-- Plain INSERTs, no DELETE: if this were ever run against a database that already has
-- scores, it fails on the duplicate key instead of overwriting real data.

INSERT INTO users_scores (user_id, score) VALUES (1, 100);

INSERT INTO player_scores (player_name, score, wins, last_win_at) VALUES
    ('Tester', 50, 3, '2026-01-01 10:00:00.000000'),
    ('Bob',    30, 2, '2026-01-01 11:00:00.000000'),
    ('Ana',    20, 1, '2026-01-01 12:00:00.000000');
