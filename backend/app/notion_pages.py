"""Discover authorized Notion pages and read their text, including nested blocks."""
import re
import time
from urllib.parse import urlparse

BASE = "https://api.notion.com/v1/"
VERSION = "2025-09-03"
SHARED = "@shared"


def title_of(page):
    for prop in page.get("properties", {}).values():
        if prop.get("type") == "title":
            return "".join(t["plain_text"] for t in prop["title"]).strip() or "Untitled"
    return "Untitled"


def read_pages(client, previous, item_type):
    """Reconcile only after a complete search. Recheck pages omitted by Notion search."""
    import httpx
    client.headers["Notion-Version"] = VERSION
    last = 0.0

    def request(method, path, **options):
        nonlocal last
        time.sleep(max(0, last + 0.36 - time.monotonic()))
        last = time.monotonic()
        return client.request(method, BASE + path, **options).raise_for_status().json()

    def batches(path, search=False):
        params = {"page_size": 100}
        if search:
            params["filter"] = {"property": "object", "value": "page"}
        while True:
            data = request("POST", path, json=params) if search else request("GET", path, params=params)
            yield from data["results"]
            if not data["has_more"]:
                return
            cursor = data["next_cursor"]
            if not cursor or cursor == params.get("start_cursor"):
                raise ValueError("Invalid pagination")
            params["start_cursor"] = cursor

    def read_blocks(parent, lines, depth=0):
        if depth > 15:
            raise ValueError("Nested block limit")
        for block in batches("blocks/" + parent + "/children"):
            kind = block["type"]
            if kind in ("child_page", "child_database") or block.get("archived") or block.get("in_trash"):
                continue
            content = block.get(kind, {})
            runs = content.get("rich_text", [])
            if kind == "table_row":
                runs = [part for cell in content["cells"] for part in [*cell, {"plain_text": " "}]]
            lines.append("".join(t["plain_text"] for t in runs))
            if len(lines) > 1001:
                raise ValueError("Block limit")
            if block.get("has_children") and re.fullmatch(r"[a-fA-F0-9-]{32,36}", block["id"]):
                read_blocks(block["id"], lines, depth + 1)

    ids = {p["id"] for p in batches("search", search=True) if p.get("object") == "page"}
    items = []
    for key in sorted(ids | previous.keys()):
        if not re.fullmatch(r"[a-fA-F0-9-]{32,36}", key):
            continue
        try:
            page = request("GET", "pages/" + key)
            if page.get("archived") or page.get("in_trash"):
                continue
            revision = page["last_edited_time"]
            title = title_of(page)
            url = page.get("url", "")
            if urlparse(url).scheme != "https" or urlparse(url).hostname not in ("notion.so", "www.notion.so"):
                url = "https://www.notion.so/" + key.replace("-", "")
            content = b""
            if previous.get(key) != revision:
                lines = [title]
                read_blocks(key, lines)
                content = "\n".join(lines).encode()
            items.append(item_type(key, title[:180] + ".txt", url, revision, content, revision))
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code not in (403, 404):
                raise
    return items
