"""Offline restore checks and non-destructive database snapshots."""

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit, unquote

from src.config import (
    DATABASE_URL,
    SQLITE_DATABASE_DIR,
    PROJECT_ROOT,
    _connect_database,
)
from scripts.migrate_sqlite_to_postgres import TABLES


def copy_checked(source, target):
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(target)) as dest,
    ):
        src.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Integrity check failed for " + source.name)


def pg_tool(name):
    found = shutil.which(name)
    if found:
        return found
    candidates = sorted(
        Path("C:/Program Files/PostgreSQL").glob("*/bin/" + name + ".exe")
    )
    if not candidates:
        raise RuntimeError("Install PostgreSQL client tools")
    return str(candidates[-1])


def backup():
    folder = Path(PROJECT_ROOT, "backups", datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    folder.mkdir(parents=True, mode=0o700)
    files = list(Path(SQLITE_DATABASE_DIR).glob("*.db"))
    files += list(Path(PROJECT_ROOT, "data").glob("*/*.sqlite"))
    with tempfile.TemporaryDirectory() as tmp:
        for path in files:
            copy_checked(path, folder / path.name)
            copy_checked(folder / path.name, Path(tmp) / path.name)
    if DATABASE_URL:
        url = urlsplit(DATABASE_URL)
        env = dict(
            os.environ,
            PGHOST=url.hostname or "localhost",
            PGPORT=str(url.port or 5432),
            PGDATABASE=unquote(url.path.lstrip("/")),
            PGUSER=unquote(url.username or ""),
            PGPASSWORD=unquote(url.password or ""),
        )
        archive = str(folder / "postgres.dump")
        subprocess.run(
            [pg_tool("pg_dump"), "-w", "-Fc", "-f", archive], check=True, env=env
        )
        subprocess.run(
            [pg_tool("pg_restore"), "--file", os.devnull, archive], check=True, env=env
        )
    (folder / "verified.json").write_text(
        json.dumps(dict(sqlite_restored=len(files), postgres_read=bool(DATABASE_URL)))
    )
    print(folder)


def backup_if_due():
    today = datetime.now().strftime("%Y%m%d")
    if not any(Path(PROJECT_ROOT, "backups").glob(today + "-*/verified.json")):
        backup()


def verify():
    if not DATABASE_URL:
        raise SystemExit("Set DATABASE_URL for migration verification")
    missing = 0
    with closing(_connect_database("traffic_registry.db")) as db:
        for filename, (table, _) in TABLES.items():
            path = Path(SQLITE_DATABASE_DIR, filename)
            if not path.exists():
                print(table, "No local source")
                continue
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
            ) as source:
                keys = (
                    "timestamp_ms,track_id,plate"
                    if table == "highway_telemetry"
                    else {
                        "citizen_reports": "report_id",
                        "blockchain_blocks": "block_index",
                        "vahan_registry": "plate",
                    }[table]
                )
                local = set(source.execute(f"SELECT {keys} FROM {table}"))
                cursor = db.cursor()
                cursor.execute(f"SELECT {keys} FROM {table}")
                difference = local.difference(map(tuple, cursor.fetchall()))
                print(table, "source keys", len(local), "missing", len(difference))
                missing += len(difference)
    if missing:
        raise SystemExit("Migration incomplete. No data changed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["backup", "verify"])
    {"backup": backup, "verify": verify}[parser.parse_args().command]()
