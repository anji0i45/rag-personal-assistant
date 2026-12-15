"""Additive upgrades for existing Petal libraries. Each step runs in one transaction."""


def sources(db):
    # A file can exist in several accounts, or as an independent manual upload.
    db.execute("""CREATE TABLE source_items (
        provider TEXT NOT NULL, account TEXT NOT NULL, external_id TEXT NOT NULL,
        document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        original_url TEXT, revision TEXT, modified_at TEXT, synced_at TEXT,
        PRIMARY KEY(provider, account, external_id)
    )""")
    db.execute("CREATE INDEX source_by_document ON source_items(document_id)")
    db.execute("""INSERT INTO source_items(provider, account, external_id, document_id)
                  SELECT 'upload', '', id, id FROM documents""")


def keywords(db):
    # Chunk rowids can change during VACUUM. Use a persistent key for the FTS index.
    db.execute("""CREATE TABLE passage_keys (
        id INTEGER PRIMARY KEY, document_id TEXT NOT NULL, position INTEGER NOT NULL,
        UNIQUE(document_id, position),
        FOREIGN KEY(document_id, position) REFERENCES chunks(document_id, position)
        ON DELETE CASCADE
    )""")
    db.execute("""CREATE VIEW passage_text AS SELECT k.id, c.passage
                  FROM passage_keys k JOIN chunks c USING(document_id, position)""")
    db.execute("""CREATE VIRTUAL TABLE passage_fts USING fts5(
                  passage, content='passage_text', content_rowid='id')""")
    db.execute("""INSERT INTO passage_keys(document_id, position)
                  SELECT document_id, position FROM chunks""")
    db.execute("INSERT INTO passage_fts(passage_fts) VALUES ('rebuild')")
    db.execute("""CREATE TRIGGER keyword_insert AFTER INSERT ON chunks BEGIN
        INSERT INTO passage_keys(document_id, position) VALUES(new.document_id, new.position);
        INSERT INTO passage_fts(rowid, passage) VALUES(last_insert_rowid(), new.passage);
    END""")
    db.execute("""CREATE TRIGGER keyword_delete BEFORE DELETE ON chunks BEGIN
        INSERT INTO passage_fts(passage_fts, rowid, passage)
        SELECT 'delete', id, old.passage FROM passage_keys
        WHERE document_id=old.document_id AND position=old.position;
    END""")
    db.execute("""CREATE TRIGGER keyword_change AFTER UPDATE OF passage ON chunks BEGIN
        INSERT INTO passage_fts(passage_fts, rowid, passage)
        SELECT 'delete', id, old.passage FROM passage_keys
        WHERE document_id=old.document_id AND position=old.position;
        INSERT INTO passage_fts(rowid, passage)
        SELECT id, new.passage FROM passage_keys
        WHERE document_id=new.document_id AND position=new.position;
    END""")


def connected(db):
    db.execute("""CREATE TABLE connections (
        provider TEXT PRIMARY KEY, account TEXT NOT NULL, resource TEXT NOT NULL,
        secret BLOB NOT NULL, status TEXT NOT NULL, checked TEXT, retry_after REAL DEFAULT 0
    )""")
    db.execute("ALTER TABLE turns ADD COLUMN searched TEXT NOT NULL DEFAULT ''")


STEPS = (sources, keywords, connected)


def migrate(db):
    if db.execute("PRAGMA user_version").fetchone()[0] == len(STEPS):
        return
    db.execute("BEGIN IMMEDIATE")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > len(STEPS):
        raise RuntimeError("This library requires a newer version of Petal.")
    for index in range(version, len(STEPS)):
        STEPS[index](db)
        db.execute(f"PRAGMA user_version = {index + 1}")
    db.commit()
