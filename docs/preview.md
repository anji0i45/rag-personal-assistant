# Local preview

Use the source checkout. All options are off by default. Put settings in the ignored .env file at the repository root and run `docker compose up --build -d` after changes. Keep the app on loopback.

## Private workspaces

Each login owns one PostgreSQL schema. The original library stays separate and becomes accessible again when you remove PETAL_WORKSPACES and restart. Reusing an account name gives access to that account's old data.

Generate a separate random access key for each account with Python.

~~~sh
python -c "import secrets,hashlib; k=secrets.token_urlsafe(32); print(k,hashlib.sha256(k.encode()).hexdigest())"
~~~

Save the first value privately as the password. Put only the second value in the JSON below. Replace both placeholders with different 64-character digests. Use lowercase names.

~~~dotenv
PETAL_WORKSPACES='{"alice":"ALICE_DIGEST","bob":"BOB_DIGEST"}'
~~~

Open Petal in separate private browser sessions. Enter the account name and random key in the browser sign-in prompt. Upload a file as Alice and check Bob's empty library. Close private sessions to clear cached HTTP Basic credentials. Rotate keys by changing digests and restarting.

This prototype uses one application database role. It relies on the application selecting the correct schema. It has no shared memberships, role management, database-enforced separation or enterprise SSO. Never expose the UI or Basic credentials over a public network.

## Optional notifications for single-user mode

Scheduled sync still runs every 15 minutes. Each accepted event requests a refresh from the connected provider. Duplicate events are suppressed in memory for ten minutes. A busy or rate-limited connector may wait for the next scheduled sync. Account mode disables these endpoints.

Live delivery requires an independently provisioned HTTPS receiver forwarding only the relevant POST path to loopback with the local Host header and original body. Never forward the entire app. No public receiver or subscriptions are created by Petal.

| Endpoint | Configuration |
| --- | --- |
| /api/hooks/slack | Set PETAL_SLACK_SIGNING_SECRET and subscribe to relevant events. The handler supports Slack's URL challenge. |
| /api/hooks/notion | Complete Notion's initial verification separately through your trusted receiver. Set PETAL_NOTION_WEBHOOK_TOKEN to the verification token for signed events. |
| /api/hooks/drive | Register a watch channel for the connected file. Set PETAL_DRIVE_CHANNEL_ID and a random PETAL_DRIVE_CHANNEL_TOKEN matching the channel. Renew it before expiry. |

Provider references include [Slack signatures](https://docs.slack.dev/authentication/verifying-requests-from-slack/), [Notion subscriptions](https://developers.notion.com/reference/webhooks) and [Drive notifications](https://developers.google.com/workspace/drive/api/guides/push).

## Vector search experiment

Run `python benchmark_search.py` from backend with PETAL_TEST_DSN pointing to a disposable database. A local PGlite run used 10,000 synthetic 384-dimensional vectors and 30 independent queries. Exact median retrieval took 18.11 ms. HNSW took 6.33 ms and recovered 34% of the exact top ten on average. These figures exclude embedding and answer generation. Random vectors do not measure real document accuracy.

Exact search remains the default. PETAL_HNSW=1 builds an index at startup and allows approximate unfiltered queries. Document and provider filters keep exact ranking. Disable the setting to restore exact search. The index stays on disk.
