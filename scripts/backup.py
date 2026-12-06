"""SQLite online backup: includes committed WAL content without stopping games."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sqlite3

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', default='data/arena.sqlite3')
    parser.add_argument('--output')
    args = parser.parse_args()
    source = Path(args.database).resolve()
    if not source.is_file():
        raise SystemExit('Database does not exist')
    output = Path(args.output or f"data/backups/arena-{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.sqlite3").resolve()
    if output == source or output.exists():
        raise SystemExit('Backup destination must be a new file, different from the source')
    output.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(output) as dst:
        src.backup(dst)
        assert dst.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    print(f'Backup verified: {output}')
