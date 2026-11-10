# Database

PostgreSQL 16 in Docker Compose; SQLite only for the quick local start and unit tests.
The schema is owned by Alembic: `backend/migrations/versions/`. Do not edit tables by hand.

* `0001` users, revoked tokens, append-only hash-chained audit log (+ PostgreSQL immutability trigger)
* `0002` applicants, documents, status history, accounts, mock watchlist, risk rules

Verify on a real PostgreSQL: `alembic upgrade head`, then `UPDATE`/`DELETE`/`TRUNCATE audit_logs` must all raise `audit_logs is append-only`.
