"""Read-only, bounded provider clients. Resource IDs never select a remote host."""
import os
import hashlib
import re
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from .documents import MAX_BYTES
from . import notion_pages

AUTH = {
    "drive": ("https://accounts.google.com/o/oauth2/v2/auth",
              "https://oauth2.googleapis.com/token",
              {"scope": "https://www.googleapis.com/auth/drive.readonly",
               "access_type": "offline", "prompt": "consent"}),
    "slack": ("https://slack.com/oauth/v2/authorize", "https://slack.com/api/oauth.v2.access",
              {"scope": "channels:history"}),
    "notion": ("https://api.notion.com/v1/oauth/authorize", "https://api.notion.com/v1/oauth/token",
               {"owner": "user"}),
}


def config(provider, field):
    return os.getenv(f"PETAL_{provider.upper()}_{field}", "")


def redirect(provider):
    host = "localhost" if provider == "notion" else "127.0.0.1"
    return config(provider, "REDIRECT") or f"http://{host}:8080/api/connect/{provider}/callback"


def authorize(provider, state, client_id=None):
    url, _, params = AUTH[provider]
    return url + "?" + urlencode(dict(params, response_type="code", state=state,
                                     client_id=client_id or config(provider, "ID"), redirect_uri=redirect(provider)))


def exchange(client, provider, code, refresh=False, credentials=None):
    data = ({"refresh_token": code, "grant_type": "refresh_token"} if refresh else
            {"code": code, "redirect_uri": redirect(provider), "grant_type": "authorization_code"})
    key, secret = credentials or (config(provider, "ID"), config(provider, "SECRET"))
    url = AUTH[provider][1]
    if provider == "notion":
        resp = client.post(url, auth=(key, secret), json=data, headers={"Notion-Version": "2025-09-03"})
    else:
        resp = client.post(url, data=dict(data, client_id=key, client_secret=secret))
    result = resp.raise_for_status().json()
    if not result.get("access_token"):
        raise ValueError("Authorization failed")
    return result


@dataclass
class Item:
    key: str
    name: str
    url: str
    revision: str
    content: bytes
    modified: str = ""


def drive(client, resource, previous):
    url = "https://www.googleapis.com/drive/v3/files/" + resource
    params = {"fields": "name,version,mimeType,trashed,modifiedTime,capabilities(canDownload)",
              "supportsAllDrives": "true"}
    meta = client.get(url, params=params).raise_for_status().json()
    if meta.get("trashed") or not meta.get("capabilities", {}).get("canDownload"):
        return []
    revision = str(meta["version"])
    if previous.get(resource) == revision:
        return None
    name = meta["name"]
    kind = meta["mimeType"].removeprefix("application/vnd.google-apps.")
    if kind in ("document", "presentation", "spreadsheet"):
        url += "/export"
        params = {"mimeType": "application/pdf"}
        name += ".pdf"
    else:
        params = {"alt": "media", "supportsAllDrives": "true"}
    raw = bytearray()
    with client.stream("GET", url, params=params) as response:
        response.raise_for_status()
        for chunk in response.iter_bytes():
            if len(raw) + len(chunk) > MAX_BYTES:
                raise ValueError("File too large")
            raw.extend(chunk)
    return [Item(resource, name, "https://drive.google.com/open?id=" + resource,
                 revision, bytes(raw), meta["modifiedTime"])]


def slack(client, channel, previous):
    data = client.get("https://slack.com/api/conversations.history",
                      params={"channel": channel, "limit": 15}).raise_for_status().json()
    if not data.get("ok"):
        raise ValueError("Channel unavailable")
    items = []
    for msg in data["messages"][:15]:
        text, ts = msg.get("text", "").strip(), msg["ts"]
        if not text or msg.get("subtype") == "message_deleted" or not re.fullmatch(r"\d+\.\d+", ts):
            continue
        link = f"https://slack.com/archives/{channel}/p{ts.replace('.', '')}"
        items.append(Item(channel + "-" + ts, f"Slack {channel} {ts}.txt", link,
                          hashlib.sha256(text.encode()).hexdigest(), text.encode(), ts))
    return items


def notion(client, resource, previous):
    if resource == notion_pages.SHARED:
        return notion_pages.read_pages(client, previous, Item)
    client.headers["Notion-Version"] = "2025-09-03"
    base = "https://api.notion.com/v1/"
    page = client.get(base + "pages/" + resource).raise_for_status().json()
    if page.get("archived") or page.get("in_trash"):
        return []
    revision = page["last_edited_time"]
    if previous.get(resource) == revision:
        return None
    title = next(("".join(t["plain_text"] for t in p["title"])
                  for p in page["properties"].values() if p["type"] == "title"), "Notion")
    lines = [title]
    params = {"page_size": 100}
    for _ in range(10):
        batch = client.get(base + "blocks/" + resource + "/children",
                           params=params).raise_for_status().json()
        for block in batch["results"]:
            rich = block.get(block["type"], {}).get("rich_text", [])
            lines.append("".join(t["plain_text"] for t in rich))
        if not batch["has_more"]:
            break
        params["start_cursor"] = batch["next_cursor"]
    else:
        raise ValueError("Too many blocks")
    link = "https://www.notion.so/" + resource.replace("-", "")
    return [Item(resource, title + ".txt", link, revision, "\n".join(lines).encode(), revision)]


READ = {"drive": drive, "slack": slack, "notion": notion}


def client():
    return httpx.Client(timeout=30, trust_env=False, follow_redirects=False)
