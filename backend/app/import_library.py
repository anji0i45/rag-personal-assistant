"""One-time import of a current SQLite library into an empty Petal PostgreSQL database."""
import sqlite3
from contextlib import closing

from . import documents, migrations, postgres

TABLES = {
    "documents": "id,name,size,page_count,pages,original",
    "chunks": "document_id,position,page,passage,embedding,model",
    "source_items": "provider,account,external_id,document_id,original_url,revision,modified_at,synced_at",
    "chats": "id,title,latest",
    "turns": "id,chat_id,question,answer,scope,searched",
    "citations": "turn_id,document_id,position",
    "connections": "provider,account,resource,secret,status,checked,retry_after",
}


def copy_library(path, dsn):
    from .workspaces import accounts
    if accounts():
        raise ValueError("Import only supports the original single-user library.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as src:
        src.execute("BEGIN")
        if src.execute("PRAGMA user_version").fetchone()[0] != len(migrations.STEPS):
            raise ValueError("Open the library in current SQLite Petal before importing.")
        with postgres.connect(dsn) as conn:
            conn.prepare_threshold = None
            postgres.initialize(conn)
            conn.execute("LOCK TABLE " + ",".join(TABLES) + " IN ACCESS EXCLUSIVE MODE")
            counts = {}
            for table, columns in TABLES.items():
                if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone():
                    raise ValueError("Import requires an empty database")
                rows = src.execute(f"SELECT {columns} FROM {table} ORDER BY rowid")
                if table == "chunks":
                    postgres.Postgres(conn).insert_chunks(rows)
                else:
                    params = ",".join(["%s"] * len(columns.split(",")))
                    with conn.cursor() as cursor:
                        cursor.executemany(f"INSERT INTO {table}({columns}) VALUES ({params})", rows)
                counts[table] = src.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                if counts[table] != conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]:
                    raise ValueError(f"Count mismatch in {table}")
            conn.execute("""SELECT setval(pg_get_serial_sequence('turns','id'),
                            coalesce(max(id),0)+1, false) FROM turns""")
            return counts


if __name__ == "__main__":
    print(copy_library(documents.DATA_DIR / "documents.sqlite3", postgres.dsn()))
