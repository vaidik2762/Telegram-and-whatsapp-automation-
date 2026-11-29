import sqlite3
import os


# ---- Expected schema definition -------------------------------------------
# Each table maps to a list of (column_name, column_type) tuples, in order,
# exactly as they should appear in sqlite's table_info pragma.

EXPECTED_SCHEMA = {
    "task_schedule_time": [
        ("id", "INTEGER"),
        ("time", "TEXT"),
    ],
    "messages": [
        ("id", "INTEGER"),
        ("folder_name", "TEXT"),
        ("use_whatsapp", "BOOLEAN"),
        ("use_telegram", "BOOLEAN"),
        ("description", "TEXT"),
        ("title", "TEXT"),
        ("price", "TEXT"),
        ("out_of_stock", "BOOLEAN"),
        ("created_at", "DATETIME"),
    ],
    "message_schedule_times": [
        ("message_id", "INTEGER"),
        ("time_id", "INTEGER"),
    ],
}

CREATE_STATEMENTS = [
    """
    CREATE TABLE task_schedule_time (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        time TEXT NOT NULL
    );
    """,
    """
    CREATE TABLE messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        folder_name TEXT NOT NULL,
        use_whatsapp BOOLEAN NOT NULL DEFAULT 0,
        use_telegram BOOLEAN NOT NULL DEFAULT 0,
        description TEXT,
        title TEXT,
        price TEXT,
        out_of_stock BOOLEAN NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    """,
    """
    CREATE TABLE message_schedule_times (
        message_id INTEGER NOT NULL,
        time_id INTEGER NOT NULL,
        PRIMARY KEY (message_id, time_id),
        FOREIGN KEY (message_id) REFERENCES messages(id) ON DELETE CASCADE,
        FOREIGN KEY (time_id) REFERENCES task_schedule_time(id) ON DELETE CASCADE
    );
    """,
    "CREATE INDEX idx_mst_message_id ON message_schedule_times(message_id);",
    "CREATE INDEX idx_mst_time_id ON message_schedule_times(time_id);",
]


def _get_actual_schema(conn):
    """
    Reads the current schema of the open sqlite connection and returns it
    in the same shape as EXPECTED_SCHEMA: {table_name: [(col_name, col_type), ...]}
    Only includes user tables (ignores sqlite_* internal tables).
    """
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';")
    table_names = [row[0] for row in cur.fetchall()]

    actual = {}
    for table in table_names:
        cur.execute(f"PRAGMA table_info('{table}');")
        # row layout: (cid, name, type, notnull, dflt_value, pk)
        columns = [(row[1], row[2].upper()) for row in cur.fetchall()]
        actual[table] = columns
    return actual


def _schema_matches_expected(actual_schema):
    """
    Compares actual_schema against EXPECTED_SCHEMA.
    Requires the same set of tables, and for each table, the same
    columns in the same order with matching types.
    """
    if set(actual_schema.keys()) != set(EXPECTED_SCHEMA.keys()):
        return False

    for table, expected_cols in EXPECTED_SCHEMA.items():
        actual_cols = actual_schema.get(table, [])
        if actual_cols != expected_cols:
            return False

    return True


def _create_schema(db_path):
    """Creates a fresh database file at db_path with the full expected schema."""
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        cur = conn.cursor()
        for statement in CREATE_STATEMENTS:
            cur.execute(statement)
        conn.commit()
    finally:
        conn.close()


def ensure_database(db_path="data.db"):
    """
    Ensures a sqlite database exists at db_path with the correct schema.

    Behavior:
      - If db_path does not exist: creates it with the expected schema.
      - If db_path exists and its schema matches the expected schema: leaves it untouched.
      - If db_path exists but its schema does NOT match: deletes the file and
        recreates it fresh with the expected schema.

    Returns:
      str: the db_path, for convenience chaining.
    """
    if not os.path.exists(db_path):
        _create_schema(db_path)
        print(f"Database not found. Created new database at '{db_path}'.")
        return db_path

    # File exists -- check whether its schema matches what we expect.
    try:
        conn = sqlite3.connect(db_path)
        try:
            actual_schema = _get_actual_schema(conn)
        finally:
            conn.close()
    except sqlite3.DatabaseError:
        # File exists but isn't a valid sqlite database at all.
        actual_schema = None

    if actual_schema is not None and _schema_matches_expected(actual_schema):
        print(f"Database at '{db_path}' already matches expected schema. No changes made.")
        return db_path

    # Schema mismatch (or corrupt/invalid file) -- delete and recreate.
    os.remove(db_path)
    _create_schema(db_path)
    print(f"Schema mismatch found at '{db_path}'. Deleted and recreated with correct schema.")
    return db_path

import sqlite3
from contextlib import contextmanager


DB_PATH = "data.db"  # change if your db file lives elsewhere, or pass db_path explicitly to each function


@contextmanager
def _get_connection(db_path=DB_PATH):
    """
    Opens a sqlite connection with foreign keys enabled and row access by
    column name, commits on success, rolls back on error, always closes.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def normalize_time_value(time_value):
    """Normalize incoming time input to HH:MM:SS format."""
    if not isinstance(time_value, str):
        time_value = str(time_value or "")

    value = time_value.strip()
    if not value:
        return value

    parts = value.split(":")
    if len(parts) >= 2:
        hours = parts[0].zfill(2)
        minutes = parts[1].zfill(2)
        seconds = parts[2].zfill(2) if len(parts) > 2 else "00"
        return f"{hours}:{minutes}:{seconds}"

    return value


def ensure_task_schedule_time(time_value, db_path=DB_PATH):
    """Create a schedule time if it does not already exist and return its id."""
    normalized_time = normalize_time_value(time_value)
    if not normalized_time:
        return None

    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM task_schedule_time WHERE time = ? LIMIT 1;",
            (normalized_time,)
        ).fetchone()
        if row:
            return row["id"]

        cur = conn.execute(
            "INSERT INTO task_schedule_time (time) VALUES (?);",
            (normalized_time,)
        )
        return cur.lastrowid


def link_message_to_times(message_id, times, db_path=DB_PATH):
    """Ensure each supplied time exists and link it to the message."""
    if not message_id:
        return 0

    if not times:
        return 0

    time_ids = []
    for time_value in times:
        time_id = ensure_task_schedule_time(time_value, db_path)
        if time_id is not None:
            time_ids.append(time_id)

    if not time_ids:
        return 0

    return add_message_schedule_time(message_id, time_ids, db_path)


# =============================================================================
# task_schedule_time  (id, time)
# =============================================================================

def add_task_schedule_time(time_value, db_path=DB_PATH):
    """
    Inserts a new time entry into task_schedule_time.
    Normalizes the value first so the same time is stored consistently.

    Args:
        time_value (str): time string, e.g. '09:30:00'
        db_path (str): path to the .db file

    Returns:
        int: the id (primary key) of the newly inserted row
    """
    normalized_time = normalize_time_value(time_value)
    if not normalized_time:
        return None

    with _get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM task_schedule_time WHERE time = ? LIMIT 1;",
            (normalized_time,),
        ).fetchone()
        if existing:
            return existing["id"]

        cur = conn.execute(
            "INSERT INTO task_schedule_time (time) VALUES (?);",
            (normalized_time,)
        )
        return cur.lastrowid


def get_all_task_schedule_times(db_path=DB_PATH):
    """
    Reads every row from task_schedule_time.

    Returns:
        list[dict]: e.g. [{'id': 1, 'time': '09:00:00'}, ...]
    """
    with _get_connection(db_path) as conn:
        rows = conn.execute("SELECT id, time FROM task_schedule_time ORDER BY time;").fetchall()
        return [dict(row) for row in rows]


def get_task_schedule_time_by_id(time_id, db_path=DB_PATH):
    """
    Reads a single task_schedule_time row by its id.

    Returns:
        dict | None: {'id': ..., 'time': ...} or None if not found
    """
    with _get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, time FROM task_schedule_time WHERE id = ?;",
            (time_id,)
        ).fetchone()
        return dict(row) if row else None


def update_task_schedule_time(time_id, new_time, db_path=DB_PATH):
    """
    Updates the time value of a task_schedule_time row by its id.
 
    Args:
        time_id (int): id of the row to update
        new_time (str): new time string, e.g. '14:30:00'
        db_path (str): path to the .db file
 
    Returns:
        int | None: the same time_id if the row was found and updated,
            or None if no row with that id existed
    """
    with _get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE task_schedule_time SET time = ? WHERE id = ?;",
            (new_time, time_id)
        )
        return time_id if cur.rowcount > 0 else None

def delete_task_schedule_time(time_id, db_path=DB_PATH):
    """
    Deletes a row from task_schedule_time by its id.
    Prevents deletion when any message is still linked to this time.

    Args:
        time_id (int): id of the row to delete
        db_path (str): path to the .db file

    Returns:
        int | None: the same time_id if a row was deleted, or None if no
            row with that id existed (nothing to delete)

    Raises:
        ValueError: if there are any message links using this time.
    """
    with _get_connection(db_path) as conn:
        linked_row = conn.execute(
            "SELECT 1 FROM message_schedule_times WHERE time_id = ? LIMIT 1;",
            (time_id,),
        ).fetchone()
        if linked_row is not None:
            raise ValueError("Message with this time is exist")

        cur = conn.execute("DELETE FROM task_schedule_time WHERE id = ?;", (time_id,))
        return time_id if cur.rowcount > 0 else None


# =============================================================================
# messages  (id, folder_name, use_whatsapp, use_telegram, description, title, price, out_of_stock, created_at)
# =============================================================================

def add_message(folder_name, use_whatsapp=False, use_telegram=False, description=None,
                title=None, price=None, out_of_stock=False, db_path=DB_PATH):
    """
    Inserts a new message/task entry into the messages table.
    created_at is filled automatically by the database (CURRENT_TIMESTAMP).

    Args:
        folder_name (str): folder this entry applies to
        use_whatsapp (bool): whether to send via WhatsApp
        use_telegram (bool): whether to send via Telegram
        description (str | None): optional description text
        title (str | None): optional title text
        price (str | None): optional price text (stored as TEXT, e.g. '299.99' or '₹499')
        out_of_stock (bool): whether the item is out of stock (default False)
        db_path (str): path to the .db file

    Returns:
        int: the id (primary key) of the newly inserted row
    """
    with _get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO messages
                (folder_name, use_whatsapp, use_telegram, description, title, price, out_of_stock)
            VALUES (?, ?, ?, ?, ?, ?, ?);
            """,
            (
                folder_name,
                int(bool(use_whatsapp)),
                int(bool(use_telegram)),
                description,
                title,
                price,
                int(bool(out_of_stock)),
            )
        )
        return cur.lastrowid


def get_all_messages(db_path=DB_PATH):
    """
    Reads every row from the messages table.

    Returns:
        list[dict]: one dict per row, e.g.
            {'id': 1, 'folder_name': 'invoices', 'use_whatsapp': 1,
             'use_telegram': 0, 'description': '...', 'created_at': '2026-06-24 ...'}
    """
    with _get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM messages ORDER BY id;").fetchall()
        return [dict(row) for row in rows]


def get_message_by_id(message_id, db_path=DB_PATH):
    """
    Reads a single message row by its id.

    Returns:
        dict | None
    """
    with _get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM messages WHERE id = ?;", (message_id,)).fetchone()
        return dict(row) if row else None


def update_message(message_id, folder_name, use_whatsapp=False, use_telegram=False, description=None,
                   title=None, price=None, out_of_stock=False, db_path=DB_PATH):
    """Updates an existing message row in the messages table."""
    with _get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE messages
            SET folder_name = ?, use_whatsapp = ?, use_telegram = ?, description = ?,
                title = ?, price = ?, out_of_stock = ?
            WHERE id = ?;
            """,
            (
                folder_name,
                int(bool(use_whatsapp)),
                int(bool(use_telegram)),
                description,
                title,
                price,
                int(bool(out_of_stock)),
                message_id,
            )
        )
        return message_id if cur.rowcount > 0 else None


def delete_message(message_id, db_path=DB_PATH):
    """
    Deletes a message and its schedule links.
    The junction-table rows are removed first, then the message row.
    """
    with _get_connection(db_path) as conn:
        conn.execute("DELETE FROM message_schedule_times WHERE message_id = ?;", (message_id,))
        cur = conn.execute("DELETE FROM messages WHERE id = ?;", (message_id,))
        return message_id if cur.rowcount > 0 else None


# =============================================================================
# message_schedule_times  (message_id, time_id)  -- junction table
# =============================================================================

def add_message_schedule_time(message_id, time_id, db_path=DB_PATH):
    """
    Links one message to one or more schedule times.

    Args:
        message_id (int): id from the messages table
        time_id (int | list[int]): a single time_id, or a list of time_ids,
            from task_schedule_time
        db_path (str): path to the .db file

    Returns:
        int: number of links inserted
    """
    time_ids = time_id if isinstance(time_id, (list, tuple, set)) else [time_id]

    with _get_connection(db_path) as conn:
        conn.executemany(
            "INSERT OR IGNORE INTO message_schedule_times (message_id, time_id) VALUES (?, ?);",
            [(message_id, tid) for tid in time_ids]
        )
        return len(time_ids)


def delete_message_schedule_times(message_id, db_path=DB_PATH):
    """Remove all schedule links for a message."""
    with _get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM message_schedule_times WHERE message_id = ?;", (message_id,))
        return cur.rowcount


def get_schedule_times_for_message(message_id, db_path=DB_PATH):
    """
    Reads all schedule times linked to a given message, joined against
    task_schedule_time so you get the actual time strings, not just ids.

    Returns:
        list[dict]: e.g. [{'id': 1, 'time': '09:00:00'}, {'id': 3, 'time': '21:00:00'}]
    """
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT t.id, t.time
            FROM task_schedule_time t
            JOIN message_schedule_times m ON t.id = m.time_id
            WHERE m.message_id = ?
            ORDER BY t.time;
            """,
            (message_id,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_messages_for_schedule_time(time_id, db_path=DB_PATH):
    """
    Reverse lookup: all messages that run at a given schedule time.

    Returns:
        list[dict]: full message rows
    """
    with _get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT msg.*
            FROM messages msg
            JOIN message_schedule_times m ON msg.id = m.message_id
            WHERE m.time_id = ?
            ORDER BY msg.id;
            """,
            (time_id,)
        ).fetchall()
        return [dict(row) for row in rows]


def get_all_message_schedule_links(db_path=DB_PATH):
    """
    Reads every row in the junction table as-is (no join).

    Returns:
        list[dict]: e.g. [{'message_id': 1, 'time_id': 1}, {'message_id': 1, 'time_id': 2}, ...]
    """
    with _get_connection(db_path) as conn:
        rows = conn.execute("SELECT message_id, time_id FROM message_schedule_times;").fetchall()
        return [dict(row) for row in rows]


if __name__ == "__main__":
    ensure_database("data.db")
