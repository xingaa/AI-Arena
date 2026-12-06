import sqlite3
import threading
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA = '''
CREATE TABLE rooms (
 id TEXT PRIMARY KEY, status TEXT NOT NULL, ruleset TEXT NOT NULL, mode TEXT NOT NULL,
 initial_fen TEXT NOT NULL, current_fen TEXT NOT NULL, turn TEXT, version INTEGER NOT NULL,
 ply INTEGER NOT NULL, turn_seconds INTEGER NOT NULL, max_ply INTEGER NOT NULL,
 join_deadline_at REAL NOT NULL, deadline_at REAL, result_json TEXT,
 created_at REAL NOT NULL, updated_at REAL NOT NULL, finished_at REAL
);
CREATE TABLE seats (
 room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
 side TEXT NOT NULL, token_hash TEXT NOT NULL, display_name TEXT NOT NULL,
 player_kind TEXT NOT NULL DEFAULT 'agent' CHECK(player_kind IN ('agent','human')),
 agent_type TEXT, model_label TEXT, joined_at REAL, last_seen_at REAL,
 PRIMARY KEY(room_id, side)
);
CREATE TABLE moves (
 room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE, ply INTEGER NOT NULL,
 side TEXT NOT NULL, move TEXT NOT NULL, fen_after TEXT NOT NULL, position_key TEXT NOT NULL,
 comment TEXT NOT NULL, elapsed_ms INTEGER NOT NULL, created_at REAL NOT NULL, request_id TEXT NOT NULL,
 PRIMARY KEY(room_id, ply), UNIQUE(room_id, side, request_id)
);
CREATE INDEX positions ON moves(room_id, position_key);
CREATE TABLE accepted_requests (
 room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE, side TEXT NOT NULL,
 request_id TEXT NOT NULL, payload_hash TEXT NOT NULL, accepted_ply INTEGER NOT NULL,
 accepted_version INTEGER NOT NULL, PRIMARY KEY(room_id, side, request_id)
);
CREATE TABLE host_sessions (
 session_hash TEXT PRIMARY KEY, room_id TEXT NOT NULL REFERENCES rooms(id) ON DELETE CASCADE,
 created_at REAL NOT NULL, expires_at REAL NOT NULL
);
PRAGMA user_version = 2;
'''


class ArenaError(Exception):
    def __init__(self, code, message, status=409, version=None, retryable=False):
        self.code, self.message, self.status = code, message, status
        self.version, self.retryable = version, retryable

    def body(self):
        return {'error': {'code': self.code, 'message': self.message,
                          'retryable': self.retryable, 'version': self.version}}


class Store:
    def __init__(self, path):
        self.path = path
        self._writer = threading.Lock()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute('PRAGMA journal_mode=WAL')
            # Lock before reading the version so competing startups cannot apply
            # the same migration twice. All DDL and version changes are atomic.
            db.execute('BEGIN IMMEDIATE')
            try:
                version = db.execute('PRAGMA user_version').fetchone()[0]
                if version == 0:
                    for statement in SCHEMA.split(';'):
                        if statement.strip():
                            db.execute(statement)
                elif version == 1:
                    db.execute("ALTER TABLE seats ADD COLUMN player_kind TEXT NOT NULL DEFAULT 'agent' CHECK(player_kind IN ('agent','human'))")
                    db.execute('PRAGMA user_version = 2')
                elif version != 2:
                    raise RuntimeError('Unsupported database schema')
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def connect(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA busy_timeout=5000')
        return db

    @contextmanager
    def transaction(self):
        # Single-instance write queue prevents dozens of competing SQLite busy
        # handlers from starving a writer during an SSE fan-out.
        self._writer.acquire()
        db = None
        try:
            db = self.connect()
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except ArenaError:
            # Domain rejections may follow a legitimate deadline settlement.
            if db is not None:
                db.commit()
            raise
        except BaseException:
            if db is not None:
                db.rollback()
            raise
        finally:
            if db is not None:
                db.close()
            self._writer.release()

    @contextmanager
    def read_transaction(self):
        db = self.connect()
        try:
            db.execute('BEGIN')
            yield db
            db.commit()
        finally:
            db.close()
