"""Database connection helpers and schema initialization for Online Blood Bank."""

from contextlib import contextmanager
from pathlib import Path
import os
import pymysql
from pymysql.cursors import DictCursor
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True, interpolate=False)

SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"


def get_db_config(include_database: bool = True) -> dict:
    """Return MySQL connection settings loaded from environment variables."""
    config = {
        "host": os.environ.get("DB_HOST", "localhost"),
        "port": int(os.environ.get("DB_PORT", 3306)),
        "user": os.environ.get("DB_USER", "root"),
        "password": os.environ.get("DB_PASSWORD", ""),
        "charset": "utf8mb4",
        "cursorclass": DictCursor,
        "autocommit": False,
    }
    if include_database:
        config["database"] = os.environ.get("DB_NAME", "online_blood_bank")
    return config


def get_connection(include_database: bool = True):
    """Create and return a new PyMySQL connection."""
    return pymysql.connect(**get_db_config(include_database=include_database))


@contextmanager
def db_cursor(commit: bool = False):
    """Context manager yielding a DictCursor with automatic commit/rollback."""
    conn = get_connection(include_database=True)
    cursor = conn.cursor()
    try:
        yield cursor
        if commit:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()


def query_one(sql: str, params=None):
    """Execute a SELECT query and return a single row dictionary or None."""
    with db_cursor(commit=False) as cursor:
        if params is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, params)
        return cursor.fetchone()


def query_all(sql: str, params=None):
    """Execute a SELECT query and return all matching row dictionaries."""
    with db_cursor(commit=False) as cursor:
        if params is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, params)
        return cursor.fetchall()


def execute_query(sql: str, params=None) -> int:
    """Execute an INSERT, UPDATE, or DELETE statement and return lastrowid."""
    with db_cursor(commit=True) as cursor:
        if params is None:
            cursor.execute(sql)
        else:
            cursor.execute(sql, params)
        return cursor.lastrowid


def check_db_connection() -> tuple[bool, str | None]:
    """Check whether the MySQL database is reachable and initialized."""
    try:
        row = query_one("SELECT COUNT(*) AS cnt FROM blood_inventory")
        if row is not None:
            return True, None
        return False, "Database connected, but tables appear empty."
    except Exception as exc:
        return False, str(exc)


def _split_sql_statements(sql_text: str) -> list[str]:
    """Split an SQL script into individual statements while respecting quoted strings."""
    lines = []
    for raw_line in sql_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("--") or not stripped:
            continue
        lines.append(raw_line)
    cleaned = "\n".join(lines)

    statements = []
    current = []
    in_single_quote = False
    i = 0
    length = len(cleaned)
    while i < length:
        ch = cleaned[i]
        if ch == "\\" and in_single_quote and i + 1 < length:
            current.append(ch)
            current.append(cleaned[i + 1])
            i += 2
            continue
        if ch == "'":
            if in_single_quote and i + 1 < length and cleaned[i + 1] == "'":
                current.append("''")
                i += 2
                continue
            in_single_quote = not in_single_quote
            current.append(ch)
        elif ch == ";" and not in_single_quote:
            stmt = "".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
        else:
            current.append(ch)
        i += 1

    trailing = "".join(current).strip()
    if trailing:
        statements.append(trailing)
    return statements


def init_db() -> None:
    """Create the online_blood_bank database, tables, and sample data from schema.sql."""
    if not SCHEMA_PATH.exists():
        raise FileNotFoundError(f"Schema file not found: {SCHEMA_PATH}")

    sql_text = SCHEMA_PATH.read_text(encoding="utf-8")
    statements = _split_sql_statements(sql_text)

    conn = get_connection(include_database=False)
    try:
        with conn.cursor() as cursor:
            for statement in statements:
                cursor.execute(statement)
        conn.commit()
    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
    print("Database 'online_blood_bank' initialized and seeded successfully.")
