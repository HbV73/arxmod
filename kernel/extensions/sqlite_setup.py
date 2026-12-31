"""Serialize startup DDL across processes on one host."""

import os
import sqlite3
from contextlib import closing


def initialize(path: str, schema: str, *, timeout: float = 60.0) -> None:
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    with closing(sqlite3.connect(path, timeout=timeout)) as db, db:
        # Keep BEGIN inside the script because executescript can implicitly commit.
        db.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")
