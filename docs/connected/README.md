# Connected apps | MVP 2 preview

The app supports **one selected resource per provider**. Manual uploads work without credentials. Real account sign-in requires your own app registrations and has not been verified in this environment.

## Setup

1. Keep the UI on [127.0.0.1:8080](http://127.0.0.1:8080). Register the exact callback for each enabled provider. Use the same hostname for sign-in and return so the browser can send the short-lived state cookie.
2. Generate a Fernet key once, for example with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` in the backend virtual environment. Keep it private and stable. Resetting it makes saved tokens unreadable.
3. Create a private `.env` next to your Compose file using only the variables you need below. For native development export these as process environment variables before starting FastAPI. Native mode does not read this file automatically.
4. Run `docker compose up -d --wait` after configuration. For a local source build include `--build`. Open **Connected apps**, paste the resource ID and choose **Connect**. Authorize on the provider's own page. Check the item count after sync.

```dotenv
PETAL_TOKEN_KEY=
PETAL_DRIVE_ID=
PETAL_DRIVE_SECRET=
PETAL_DRIVE_REDIRECT=http://127.0.0.1:8080/api/connect/drive/callback
PETAL_SLACK_ID=
PETAL_SLACK_SECRET=
PETAL_SLACK_REDIRECT=https://127.0.0.1:8443/api/connect/slack/callback
PETAL_NOTION_ID=
PETAL_NOTION_SECRET=
PETAL_NOTION_REDIRECT=http://127.0.0.1:8080/api/connect/notion/callback
```

| App | Registration and resource | Current scope |
|---|---|---|
| [Google Drive](https://developers.google.com/identity/protocols/oauth2/web-server) | Enable Drive API and register a web OAuth client. Enter a file ID from the sharing URL. | Requests drive.readonly, which grants broader read access than the single selected file. Downloads supported files and exports Docs, Sheets or Slides as PDF. |
| [Slack](https://docs.slack.dev/authentication/installing-with-oauth/) | Register a bot with channels:history, invite it to a public channel and enter the channel ID. | Up to 15 recent [channel messages](https://docs.slack.dev/reference/methods/conversations.history/) with text. Older messages leave the index. No thread expansion. |
| [Notion](https://developers.notion.com/guides/authorization/overview) | Create a public OAuth integration with read content permission and grant the page during authorization. Enter its page UUID. | Title and top-level rich text from up to 1,000 [blocks](https://developers.notion.com/reference/get-block-children). Nested blocks and databases are outside this preview. |

Slack requires HTTPS. Configure a trusted local TLS proxy on the same host before enabling it. Forward only the exact callback path and query string to Petal on port 8080, preserving cookies and the loopback Host header. Disable callback URL logging. Use a loopback HTTPS redirect for other providers if their registration requires it. No TLS proxy ships with Petal.

## Sync and privacy

- A single APScheduler worker polls on startup and every 15 minutes. **Sync now** runs an extra check. Drive and Notion skip unchanged revisions. Slack uses message IDs and text hashes. Updates replace changed documents and embeddings.
- Petal searches the local snapshot. Permission changes can take until the next sync to take effect. Errors clear that provider's cached documents and schedule a later retry. Rate limits respect numeric Retry-After values. Disconnect clears the local credential and synced documents. Revoke the grant at the provider too.
- Tokens are encrypted in SQLite. Client secrets and the encryption key live in the environment. File contents and saved answers remain plaintext. Deleting a source clears its citation text but saved answers can still contain private information. Delete affected chats separately.
- LangGraph uses rule-based routing and can broaden a weak search once. The manual source filter limits both search branches. The cross-encoder reranks up to ten candidates per provider. Model guidance is labeled separately from grounded answers.

## What was tested

The [edited walkthrough](Petal.mp4) uses browser captures from a temporary library, [fictional HTTP responses](../../backend/tests/workspace_fixture.py), real MiniLM, ONNX reranking and local Qwen 2.5 1.5B. It skips waiting time. It demonstrates retrieval and citations, not a live authorization.

| Question | Observed response | Original demo run |
|---|---|---|
| Why was the Atlas launch delayed and what is the approved launch date? | Payment tests failed. 25 January 2027. Slack and Drive cited. | 6.96 s |
| What does the Notion release policy require for Atlas? | QA lead approval. Notion cited. | 2.48 s |
| What is the approved Atlas launch date in the Drive plan? | Declined despite finding the correct source. | 1.96 s |

**Citation fix and retest**  Qwen returned the right date with an empty quote list. Petal now accepts a missing quote for a narrow class of direct factual questions when a unique matching statement supplies the entire answer. Invalid supplied quotes still fail validation. On a follow-up browser run the standalone answer was 25 January 2027 with the Drive citation in both hybrid (1.79 s) and reranked (2.55 s) search. The compound and policy answers passed again. Petal correctly declined to name an undocumented project manager.

The first version missed the date in the compound question. The updated workflow splits two explicit questions and checks the citations for each part. These three cases informed development and are not a held-out accuracy estimate.

Run `python -m pytest tests -q` in the configured backend environment. Connector tests simulate OAuth and provider HTTP responses. Run `python compare_retrieval.py` for a separate retrieval comparison on the original PDF. That script uses a temporary database and includes query embedding time. Neither benchmark measures live cloud latency.
