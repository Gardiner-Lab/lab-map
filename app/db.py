"""The map's own database: each lab's floor plans and the places marked on them."""

import os
import sqlite3
from contextlib import contextmanager
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS maps (
    id TEXT PRIMARY KEY,
    lab_id TEXT NOT NULL,                     -- the suite's lab (suite.db labs.id) whose map it is
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    width INTEGER NOT NULL,                   -- the drawing, as stored (pixels)
    height INTEGER NOT NULL,
    source_name TEXT NOT NULL DEFAULT '',     -- the file it was made from
    suggestions TEXT NOT NULL DEFAULT '[]',   -- places found in a PDF's labels, not yet taken up (JSON)
    inside_of TEXT,                           -- the place this is the inside of (a freezer's towers,
                                              -- a shelving unit's shelves); NULL for a floor plan
    created_by TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);
CREATE INDEX IF NOT EXISTS maps_by_lab ON maps (lab_id);
CREATE TABLE IF NOT EXISTS places (
    id TEXT PRIMARY KEY,
    map_id TEXT NOT NULL REFERENCES maps(id),
    kind TEXT NOT NULL,                       -- fridge, freezer20, freezer80, ... (places.KINDS)
    name TEXT NOT NULL,
    room TEXT NOT NULL DEFAULT '',
    shape TEXT NOT NULL,                      -- JSON: {"rect": [x, y, w, h]} or {"poly": [[x, y], ...]}, fractions of the drawing
    resource_id TEXT NOT NULL DEFAULT '',     -- Booking's id for the equipment here
    match TEXT NOT NULL DEFAULT '',           -- words in Stocks' free-text locations that mean this place
    notes TEXT NOT NULL DEFAULT '',
    created_by TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
    updated_by TEXT
);
CREATE INDEX IF NOT EXISTS places_by_map ON places (map_id);

-- A place taken off a map: its row goes, but stocks and links still carry its id. Kept so that
-- following one says the place was removed, when and by whom, rather than that it is on a map
-- nobody may see -- the only thing that could be said once the row had gone.
CREATE TABLE IF NOT EXISTS removed_places (
    id TEXT PRIMARY KEY,
    map_id TEXT NOT NULL,
    name TEXT NOT NULL,
    removed_by TEXT,
    removed_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M', 'now'))
);
-- Each map's drawing as PNG: the whole of it ('full') and a small copy with its lines thickened ('overview').
CREATE TABLE IF NOT EXISTS drawings (
    map_id TEXT NOT NULL,
    size TEXT NOT NULL CHECK (size IN ('full', 'overview')),
    png BLOB NOT NULL,
    PRIMARY KEY (map_id, size)
);
"""

_path: Optional[str] = None


def path() -> str:
    return _path or os.environ.get('MAP_DATABASE_PATH', '/map/map.db')


def initialize(db_path: Optional[str] = None) -> None:
    global _path
    if db_path:
        _path = db_path
    os.makedirs(os.path.dirname(path()) or '.', exist_ok=True)
    with connect() as conn:
        # The ordinary rollback journal, not WAL: the suite's backup reads the
        # database from a read-only mount, where SQLite cannot open WAL.
        conn.execute('PRAGMA journal_mode = DELETE')
        conn.executescript(SCHEMA)
        _add_columns(conn)
        _bring_in_files(conn)


def _add_columns(conn) -> None:
    """
    Columns added after a database was first made. CREATE TABLE above does nothing to a table that
    is already there, so a column added later is added here instead — and anything that depends on
    it, such as its index, belongs here too rather than in the schema above.
    """
    have = {r['name'] for r in conn.execute('PRAGMA table_info(maps)')}
    if 'inside_of' not in have:
        conn.execute('ALTER TABLE maps ADD COLUMN inside_of TEXT')
    conn.execute('CREATE INDEX IF NOT EXISTS maps_by_inside ON maps (inside_of)')


@contextmanager
def connect():
    conn = sqlite3.connect(path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _bring_in_files(conn) -> None:
    """Drawings kept as files beside the database before 0.1.0 kept them in it: taken in, once."""
    folder = os.path.join(os.path.dirname(path()), 'plans')
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        if not name.endswith('.png'):
            continue
        map_id, size = (name[:-len('-overview.png')], 'overview') if name.endswith('-overview.png') else (name[:-4], 'full')
        with open(os.path.join(folder, name), 'rb') as f:
            conn.execute('INSERT OR IGNORE INTO drawings (map_id, size, png) VALUES (?, ?, ?)', (map_id, size, f.read()))
