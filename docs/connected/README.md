# Connected apps | MVP 2 preview

Petal supports one Drive file, one Slack channel and multiple authorized Notion pages. Manual uploads work without credentials. Real account sign-in requires your own app registrations and has not been verified in this environment.

## Connect Notion from Petal

1. Open [Connected apps](http://localhost:8080/?connected=setup) and choose **Set up Notion**. If credentials are already configured, choose **Continue to Notion**.
2. For first-time setup, create a read-content OAuth integration in the [Notion developer portal](https://www.notion.so/my-integrations). Use the exact redirect URL shown by Petal. Enter the client ID and client secret only in your local Petal window. No page ID is needed.
3. Select **Continue to Notion**, sign in on Notion and choose which pages to share. Petal imports the pages this integration can access, including already shared pages and accessible children. For a limited workspace use a dedicated integration.
4. Check **Indexed Notion pages**. Newly shared pages can take time to appear in [Notion search](https://developers.notion.com/reference/search-optimizations-and-limitations). Use **Sync now** to retry. Page discovery uses titles and IDs, then Petal reads the actual blocks for local content search.
5. Ask *What information do I have about jitter in Notion?* or select **Notion** as the source. Expand a citation for the original page link.

With no environment key, Notion setup generates a private key beside the database in the local library volume. Protect this directory. Anyone with both the key and the database can decrypt credentials. Changing key configuration can require reconnecting. No credentials are needed to use uploads.

## Environment setup for Drive, Slack or preconfigured Notion

1. Open [localhost:8080](http://localhost:8080) for Notion or [127.0.0.1:8080](http://127.0.0.1:8080) for the other defaults. Register the exact callback for each enabled provider. Use the same hostname for sign-in and return so the browser can send the short-lived state cookie.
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
PETAL_NOTION_REDIRECT=http://localhost:8080/api/connect/notion/callback
```

| App | Registration and resource | Current scope |
|---|---|---|
| [Google Drive](https://developers.google.com/identity/protocols/oauth2/web-server) | Enable Drive API and register a web OAuth client. Enter a file ID from the sharing URL. | Requests drive.readonly, which grants broader read access than the single selected file. Downloads supported files and exports Docs, Sheets or Slides as PDF. |
| [Slack](https://docs.slack.dev/authentication/installing-with-oauth/) | Register a bot with channels:history, invite it to a public channel and enter the channel ID. | Up to 15 recent [channel messages](https://docs.slack.dev/reference/methods/conversations.history/) with text. Older messages leave the index. No thread expansion. |
| [Notion](https://developers.notion.com/guides/authorization/overview) | Create a public OAuth integration with read content permission and grant the page during authorization. Select pages on the Notion authorization screen. | Page titles, rich text, table rows and nested [blocks](https://developers.notion.com/reference/get-block-children). Limits are 1,000 blocks per page and 15 levels of nesting. Legacy page-ID connections retain their old scope until reconnected. |

Slack requires HTTPS. Configure a trusted local TLS proxy on the same host before enabling it. Forward only the exact callback path and query string to Petal on port 8080, preserving cookies and the loopback Host header. Disable callback URL logging. Use a loopback HTTPS redirect for other providers if their registration requires it. No TLS proxy ships with Petal.

## Sync and privacy

- A single APScheduler worker polls on startup and every 15 minutes. **Sync now** runs an extra check. Drive and Notion skip unchanged revisions. Slack uses message IDs and text hashes. Updates replace changed documents and embeddings.
- Petal searches the local snapshot. Permission changes can take until the next sync to take effect. Errors clear that provider's cached documents and schedule a later retry. Rate limits respect numeric Retry-After values. Disconnect clears the local credential and synced documents. Revoke the grant at the provider too.
- Tokens are encrypted in PostgreSQL. Credentials entered through the Notion form are encrypted alongside the token after authorization. Environment credentials remain supported. File contents and saved answers remain plaintext. Deleting a source clears its citation text but saved answers can still contain private information. Delete affected chats separately.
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
