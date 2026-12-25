# PostgreSQL storage

Both Compose files start PostgreSQL 17 with pgvector. The database port stays inside Docker. Keep the pgdata and credentials volumes together. The first launch generates a random password. If upgrading the earlier optional PostgreSQL setup, keep the original PETAL_DB_PASSWORD in .env for the first start.

## Upgrade from SQLite

Stop the old app and back up its library volume and connector keys. Use the same Compose project and library volume. Before adding new files, run these commands from the source checkout.

~~~sh
docker compose stop
docker compose build api
docker compose up -d --wait postgres
docker compose run --rm --no-deps api python -m app.import_library
docker compose up -d --build
~~~

For the published images, replace the build step with `docker compose pull` and omit --build. Use an image containing this upgrade.

The importer reads the old documents.sqlite3 file without modifying it. It checks row counts and rolls back if the target contains data or the copy fails. Check the reported counts, open a saved chat and verify a citation. Keep the library volume for the local Notion key. New edits only go to PostgreSQL.

For native development set PETAL_DATABASE_URL to a PostgreSQL connection URL. To import the old data/uploads library run `python -m app.import_library` from backend before starting the API. Tests and benchmarks require PETAL_TEST_DSN pointing to a disposable pgvector database. Set PETAL_COMPARE=1 to include the handbook benchmark.
