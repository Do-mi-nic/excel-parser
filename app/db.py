import sqlite3
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "users.db"


def get_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def ensure_upload_index_column(connection: sqlite3.Connection) -> None:
    columns = connection.execute("PRAGMA table_info(user_files)").fetchall()
    column_names = {column["name"] for column in columns}

    if "upload_index" not in column_names:
        connection.execute(
            "ALTER TABLE user_files ADD COLUMN upload_index INTEGER"
        )
    connection.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_user_files_user_upload_index
        ON user_files(user_id, upload_index)
        WHERE upload_index IS NOT NULL
        """
    )

    users = connection.execute(
        "SELECT DISTINCT user_id FROM user_files ORDER BY user_id"
    ).fetchall()
    for user in users:
        rows = connection.execute(
            """
            SELECT id, upload_index
            FROM user_files
            WHERE user_id = ?
            ORDER BY id
            """,
            (user["user_id"],),
        ).fetchall()

        next_index = 1
        for row in rows:
            current_index = row["upload_index"]
            if current_index is None or current_index != next_index:
                connection.execute(
                    "UPDATE user_files SET upload_index = ? WHERE id = ?",
                    (next_index, row["id"]),
                )
            next_index += 1


def init_db() -> None:
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS user_files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                upload_index INTEGER,
                stored_filename TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id),
                UNIQUE(user_id, stored_filename),
                UNIQUE(user_id, upload_index)
            )
            """
        )
        ensure_upload_index_column(connection)
        connection.commit()
