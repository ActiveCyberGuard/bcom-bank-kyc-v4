"""Guards against model/migration drift: the REAL migrations must yield a working schema."""

import os
import subprocess
import sys

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.models import Base


def test_migrations_match_models_and_work(tmp_path):
    db = tmp_path / "mig.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db}"}
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env
    )
    eng = create_engine(f"sqlite:///{db}")
    names = set(inspect(eng).get_table_names())
    assert {
        "users",
        "audit_logs",
        "revoked_tokens",
        "applicants",
        "application_documents",
        "status_history",
        "accounts",
        "watchlist_entries",
        "risk_rules",
    } <= names
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"Models and migrations have drifted: {diff}"
    with eng.begin() as c:  # autoincrement id must work on the migrated schema
        for i in range(2):
            c.execute(
                text(
                    "INSERT INTO audit_logs (timestamp, username, user_role, action, result, details,"
                    " prev_hash, entry_hash) VALUES ('2026-01-01', 'u', 'none', 'T', 'SUCCESS', '{}', :p, :e)"
                ),
                {"p": f"p{i}", "e": f"e{i}"},
            )
        assert c.execute(text("SELECT COUNT(*) FROM audit_logs")).scalar() == 2
