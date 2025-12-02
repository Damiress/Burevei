#!/usr/bin/env python
"""Apply migrations to test database"""
import subprocess
import os
import sys

# Set environment variable to use test database
test_db_url = "postgresql+asyncpg://postgres:password@localhost:5432/multi_account_db_test"
os.environ["TEST_DATABASE_URL"] = test_db_url

backend_dir = os.path.dirname(os.path.abspath(__file__))
os.chdir(backend_dir)

# Run alembic upgrade with test database
print(f"Applying migrations to test database: {test_db_url}")
result = subprocess.run(
    [
        sys.executable, "-m", "alembic",
        "upgrade", "head",
        "-x", f"database_url={test_db_url}"
    ],
    env={**os.environ, "SQLALCHEMY_DATABASE_URL": test_db_url}
)

sys.exit(result.returncode)
