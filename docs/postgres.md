# Try PostgreSQL with Petal

SQLite remains the default. This optional setup uses PostgreSQL 17, exact cosine search with pgvector and PostgreSQL keyword ranking. It keeps the same local models and UI.

Run these steps from the repository root with Docker Compose. Add PETAL_DB_PASSWORD to the ignored .env file using a long random password made of letters and numbers. Keep the original PETAL_TOKEN_KEY if you have connected accounts.

## Start a fresh database

```sh
docker compose -f compose.yaml -f compose.postgres.yaml up -d --build
```

Open http://127.0.0.1:8080. The database stays in the pgdata volume and has no published port.

## Copy an existing Docker library instead

Stop the old app and back up the library volume first. Use the same Compose project and original library volume. Run these commands before starting the PostgreSQL app for the first time.

```sh
docker compose stop
docker compose -f compose.yaml -f compose.postgres.yaml build api
docker compose -f compose.yaml -f compose.postgres.yaml up -d --wait postgres
docker compose -f compose.yaml -f compose.postgres.yaml run --rm --no-deps api python -m app.import_library
```

Check the printed counts before starting the app with the command above. The importer reads SQLite without changing it, checks row counts and rolls back on error. It requires an empty target. Check a saved chat and its citations after startup.

To switch back, stop the combined stack and run the original configuration.

```sh
docker compose -f compose.yaml -f compose.postgres.yaml down
docker compose up -d
```

The two databases do not sync. Later PostgreSQL edits stay in pgdata. Avoid deleting volumes.

## Verify

From backend, set PETAL_TEST_DSN to a disposable PostgreSQL database with pgvector available. Set PETAL_COMPARE=1 for the optional handbook replay. Run `python -m pytest tests/test_postgres.py -q -s` with the local embedding and reranking models installed.
