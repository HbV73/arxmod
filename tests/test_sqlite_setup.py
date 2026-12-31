import sqlite3
import subprocess
import sys
import time
from contextlib import closing

import pytest

from kernel.extensions.sqlite_setup import initialize


def test_concurrent_startup(tmp_path):
    services = tmp_path / "services.db"
    jobs = tmp_path / "jobs.db"
    script = """
import sys
from kernel.extensions.jobs import Jobs
from kernel.extensions.local import Local
print("starting",flush=True)
Local(sys.argv[1],True)
Jobs(sys.argv[2],True,True)
"""
    with closing(sqlite3.connect(services)) as db:
        db.execute("BEGIN IMMEDIATE")
        workers = [
            subprocess.Popen(
                [sys.executable, "-c", script, str(services), str(jobs)], stdout=subprocess.PIPE
            )
            for _ in range(3)
        ]
        try:
            for proc in workers:
                assert proc.stdout.readline() == b"starting\n"
            # Hold longer than the previous sqlite3 default timeout.
            time.sleep(5.5)
            db.commit()
            for proc in workers:
                assert proc.wait(timeout=15) == 0
            assert db.execute("SELECT COUNT(*) FROM accounts").fetchone() == (0,)
        finally:
            for proc in workers:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
    with closing(sqlite3.connect(jobs)) as db:
        assert db.execute("SELECT COUNT(*) FROM schedules").fetchone() == (0,)


def test_failed_schema_is_atomic(tmp_path):
    path = str(tmp_path / "db")
    with pytest.raises(sqlite3.OperationalError, match="syntax error"):
        initialize(path, "CREATE TABLE sample(id INTEGER); INVALID SQL;")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name='sample'").fetchone() is None
        db.execute("BEGIN IMMEDIATE")
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            initialize(path, "CREATE TABLE sample(id INTEGER);", timeout=0.05)
