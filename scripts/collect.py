#!/usr/bin/env python3
"""HyprAtlas collector.

Pulls every deterministic source into data/raw/<date>/ and writes unreviewed
candidates to data/staging.json. Never publishes anything: the AI editor
reviews staging, writes bilingual summaries into data/items.json, and only
scripts/build.py renders the site.

Usage:
    python3 scripts/collect.py [--date YYYY-MM-DD] [--offline-fixture DIR]

Network access goes through HTTP(S)_PROXY when set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CFG = json.loads((ROOT / "config.json").read_text())

UA = {"User-Agent": "HyprAtlas/0.1 (+https://github.com/polarours/hypratlas)"}
TIMEOUT = 30
RETRIES = 2


def now(tz: str) -> datetime:
    return datetime.now(ZoneInfo(tz))


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slug(text: str, limit: int = 64) -> str:
    text = re.sub(r"^[a-z]+/[a-z]*", "", text.lower())
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:limit]


def item_id(prefix: str, number) -> str:
    return f"{prefix}-{number}"


def load_token() -> str | None:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok
    cred = Path.home() / ".git-credentials"
    if cred.exists():
        for line in cred.read_text().splitlines():
            m = re.match(r"https://([^:]+):([^@]+)@github\.com", line.strip())
            if m:
                return m.group(2)
    return None


class Client:
    def __init__(self, token: str | None):
        self.s = requests.Session()
        self.s.headers.update(UA)
        if token:
            self.s.headers["Authorization"] = f"token {token}"
        self.s.headers["Accept"] = "application/vnd.github+json"

    def get(self, url: str, *, params=None, timeout=TIMEOUT, is_json=True):
        last = None
        for attempt in range(RETRIES + 1):
            try:
                r = self.s.get(url, params=params, timeout=timeout)
                if r.status_code == 429 or (r.status_code == 403 and "rate limit" in r.text.lower()):
                    wait = int(r.headers.get("Retry-After", 30))
                    print(f"  rate-limited, sleeping {wait}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                if r.status_code >= 400:
                    print(f"  ! {r.status_code} {url}", file=sys.stderr)
                    return None
                return r.json() if is_json else r.text
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(2 + attempt * 2)
        print(f"  ! failed {url}: {last}", file=sys.stderr)
        return None

    def graphql(self, query: str, variables: dict | None = None):
        last = None
        for attempt in range(RETRIES + 1):
            try:
                r = self.s.post(
                    "https://api.github.com/graphql",
                    json={"query": query, "variables": variables or {}},
                    timeout=TIMEOUT,
                )
                if r.status_code >= 400:
                    print(f"  ! graphql {r.status_code}: {r.text[:160]}", file=sys.stderr)
                    return None
                payload = r.json()
                if "errors" in payload:
                    print(f"  ! graphql errors: {payload['errors'][:1]}", file=sys.stderr)
                return payload.get("data")
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(2 + attempt * 2)
        print(f"  ! graphql failed: {last}", file=sys.stderr)
        return None


def fetch_forum(client: Client, pages: int) -> list[dict]:
    out = []
    base = CFG["forum"]["base"]
    for page in range(pages):
        # Discourse pages are 0-indexed: page=1 would silently skip the newest page.
        payload = client.get(f"{base}/latest.json", params={"page": page}, is_json=True)
        if not payload:
            break
        for t in payload.get("topic_list", {}).get("topics", []):
            out.append(
                {
                    "id": f"forum-{t['id']}",
                    "kind": "forum",
                    "title": t["title"],
                    "url": f"{base}/t/{t['slug']}/{t['id']}",
                    "source": "forum.hypr.land",
                    "created_at": t.get("created_at"),
                    "updated_at": t.get("last_posted_at") or t.get("created_at"),
                    "replies": max(0, t.get("posts_count", 1) - 1),
                    "views": t.get("views", 0),
                    "tags": t.get("tags") or [],
                    "raw": {
                        "excerpt": t.get("excerpt"),
                        "category_id": t.get("category_id"),
                    },
                }
            )
    return out


def fetch_news(client: Client, limit: int) -> list[dict]:
    html = client.get(CFG["news"]["url"], is_json=False)
    if not html:
        return []
    out = []
    for href, label in re.findall(r'<a[^>]+href="(/news/[^"]+)"[^>]*>(.*?)</a>', html, re.S):
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", label)).strip()
        m = re.match(r"(\w+ \d{1,2}, \d{4})\s+(.*)", text)
        if not m:
            continue
        date_txt, title = m.group(1), m.group(2).strip()
        try:
            published = datetime.strptime(date_txt, "%B %d, %Y").strftime("%Y-%m-%d")
        except ValueError:
            continue
        out.append(
            {
                "id": f"news-{href.rsplit('/', 1)[-1]}",
                "kind": "release" if "/update" in href else "news",
                "title": title,
                "url": f"https://hypr.land{href}",
                "source": "hypr.land/news",
                "published": published,
                "tags": ["release"] if "/update" in href else ["hyprland"],
            }
        )
        if len(out) >= limit:
            break
    return out


def fetch_releases(client: Client, repo: str, limit: int = 8) -> list[dict]:
    payload = client.get(f"https://api.github.com/repos/{repo}/releases", params={"per_page": limit})
    out = []
    if not payload:
        return out
    for r in payload:
        if r.get("draft"):
            continue
        out.append(
            {
                "id": f"release-{r['tag_name']}",
                "kind": "release",
                "title": r.get("name") or r["tag_name"],
                "url": r["html_url"],
                "source": f"github:{repo}/releases",
                "published": (r.get("published_at") or "")[:10],
                "version": r["tag_name"],
                "tags": ["release"],
                "raw": {"body": (r.get("body") or "")[:6000]},
            }
        )
    return out


def fetch_issues(client: Client, repo: str, limit: int) -> list[dict]:
    # The repo is PR-heavy: /issues sorted by updated returns mostly PRs.
    # The search endpoint with is:issue filters them server-side.
    payload = client.get(
        "https://api.github.com/search/issues",
        params={
            "q": f"repo:{repo} is:issue is:open",
            "sort": "updated",
            "order": "desc",
            "per_page": min(limit, 100),
        },
    )
    out = []
    if not payload:
        return out
    for it in payload.get("items", [])[:limit]:
        if "pull_request" in it:
            continue
        labels = [lb["name"] for lb in it.get("labels", [])]
        out.append(
            {
                "id": item_id("gh-issue", it["number"]),
                "kind": "issue",
                "number": it["number"],
                "title": it["title"],
                "url": it["html_url"],
                "source": repo,
                "created_at": it["created_at"],
                "updated_at": it["updated_at"],
                "comments": it.get("comments", 0),
                "reactions": it.get("reactions", {}).get("total_count", 0),
                "labels": labels,
                "tags": guess_tags(it["title"], labels),
                "raw": {"body": (it.get("body") or "")[:5000]},
            }
        )
    return out


def fetch_discussions(client: Client, repo: str, limit: int) -> list[dict]:
    owner, name = repo.split("/")
    query = """
    query($owner: String!, $name: String!, $first: Int!) {
      repository(owner: $owner, name: $name) {
        discussions(first: $first, orderBy: {field: UPDATED_AT, direction: DESC}) {
          nodes {
            number title createdAt updatedAt url
            category { name }
            answer { url }
            labels(first: 8) { nodes { name } }
            comments { totalCount }
          }
        }
      }
    }
    """
    data = client.graphql(query, {"owner": owner, "name": name, "first": limit})
    if not data:
        return []
    out = []
    for d in data["repository"]["discussions"]["nodes"]:
        labels = [n["name"] for n in d.get("labels", {}).get("nodes", [])]
        out.append(
            {
                "id": item_id("gh-discussion", d["number"]),
                "kind": "discussion",
                "number": d["number"],
                "title": d["title"],
                "url": d["url"],
                "source": f"{repo}/discussions",
                "created_at": d["createdAt"],
                "updated_at": d["updatedAt"],
                "category": (d.get("category") or {}).get("name"),
                "answered": bool(d.get("answer")),
                "comments": d.get("comments", {}).get("totalCount", 0),
                "tags": guess_tags(d["title"], labels),
            }
        )
    return out


def fetch_wiki_commits(client: Client, repo: str, limit: int) -> list[dict]:
    payload = client.get(f"https://api.github.com/repos/{repo}/commits", params={"per_page": limit})
    out = []
    if not payload:
        return out
    for c in payload:
        msg = (c["commit"]["message"] or "").splitlines()[0]
        out.append(
            {
                "id": f"wiki-{c['sha'][:8]}",
                "kind": "wiki",
                "title": msg,
                "url": c["html_url"],
                "source": f"{repo}/commits",
                "published": c["commit"]["author"]["date"][:10],
                "author": (c["commit"]["author"].get("name") or "").strip(),
                "tags": ["lua-migration"] if re.search(r"lua", msg, re.I) else ["hyprland"],
            }
        )
    return out


WORD_TAGS = [
    (r"nvidia|nouveau|gsp", "nvidia"),
    (r"monitor|display|screen|edid|dpms|hdr|vrr", "monitors"),
    (r"keybind|bind|keyboard|keysym|submap", "keybinds"),
    (r"windowrule|window rule|rule", "window-rules"),
    (r"workspace|special", "workspaces"),
    (r"xwayland|x11", "xwayland"),
    (r"portal|screenshare|screen share|obs", "portals"),
    (r"lua|hyprlang|migrat|config", "lua-migration"),
    (r"mouse|touchpad|tablet|input|gesture", "input"),
    (r"crash|freeze|hang|segfault|leak", "performance"),
    (r"plugin|hyprpm", "plugins"),
    (r"package|aur|nix|arch|distro", "packaging"),
]


def guess_tags(title: str, labels: list[str]) -> list[str]:
    text = " ".join([title] + labels).lower()
    tags = [tag for pattern, tag in WORD_TAGS if re.search(pattern, text)]
    return tags[:4]


def fetch_config_candidates(client: Client, cfg: dict) -> list[dict]:
    seen: dict[str, dict] = {}
    for q in cfg["queries"]:
        payload = client.get(
            "https://api.github.com/search/repositories",
            params={"q": q, "sort": "stars", "order": "desc", "per_page": 30},
        )
        if not payload:
            continue
        for repo in payload.get("items", []):
            full = repo["full_name"]
            if full in seen or full.lower().startswith("hyprwm/"):
                continue
            if repo.get("archived") or repo.get("disabled"):
                continue
            if repo.get("stargazers_count", 0) < cfg["min_stars"]:
                continue
            seen[full] = {
                "full_name": full,
                "url": repo["html_url"],
                "description": repo.get("description") or "",
                "stars": repo.get("stargazers_count", 0),
                "forks": repo.get("forks_count", 0),
                "license": (repo.get("license") or {}).get("spdx_id"),
                "pushed_at": (repo.get("pushed_at") or "")[:10],
                "default_branch": repo.get("default_branch") or "main",
                "topics": repo.get("topics") or [],
            }
            if len(seen) >= cfg["limit"]:
                break
        if len(seen) >= cfg["limit"]:
            break

    out = []
    # A stalled tree/readme/image probe can otherwise burn the whole run: TIMEOUT*RETRIES
    # per request, times every candidate repo. Cap the stage and shorten the per-call
    # timeout so a slow repo is skipped instead of blocking the edition.
    deadline = time.monotonic() + float(cfg.get("budget_s", 150))
    for full, meta in seen.items():
        if time.monotonic() > deadline:
            print(f"  ! config budget spent, skipped the remaining {len(seen) - len(out)} repos", file=sys.stderr)
            break
        tree = client.get(
            f"https://api.github.com/repos/{full}/git/trees/{meta['default_branch']}",
            params={"recursive": 1},
            timeout=min(TIMEOUT, 12),
        )
        paths = [t["path"] for t in (tree or {}).get("tree", []) if t.get("type") == "blob"]
        lua = [p for p in paths if p.endswith("hyprland.lua")]
        conf = [p for p in paths if p.endswith("hyprland.conf")]
        meta["has_lua"] = bool(lua)
        meta["has_legacy"] = bool(conf)
        meta["config_format"] = (
            "mixed" if lua and conf else "lua" if lua else "legacy" if conf else "unknown"
        )
        meta["compat_057"] = True if lua else (False if conf else None)
        meta["screenshot"] = None
        if cfg.get("allow_screenshots") and meta["license"]:
            try:
                shot = find_screenshot(client, full, meta["default_branch"], paths)
            except Exception as e:  # noqa: BLE001
                print(f"  ! screenshot probe failed for {full}: {e}", file=sys.stderr)
                shot = None
            if shot:
                meta["screenshot"] = shot
        out.append(meta)
        print(f"  config {full}: {meta['config_format']} stars={meta['stars']}", file=sys.stderr)
    return out


IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)")


def find_screenshot(client: Client, repo: str, branch: str, paths: list[str]) -> dict | None:
    readme = None
    for name in ("README.md", "readme.md", "README.org"):
        if name in paths:
            readme = client.get(
                f"https://raw.githubusercontent.com/{repo}/{branch}/{name}", is_json=False
            )
            break
    if not readme:
        return None
    candidates = []
    for raw_url in IMG_RE.findall(readme):
        url = raw_url.strip()
        if url.startswith("./"):
            url = url[2:]
        if url.startswith("http"):
            m = re.match(
                rf"https://(?:raw\.githubusercontent\.com|github\.com)/{re.escape(repo)}/(?:raw/)?{re.escape(branch)}/(.*)", url
            )
            if m:
                candidates.append((m.group(1), url))
        else:
            rel = url.lstrip("/")
            if rel in paths:
                candidates.append((rel, f"https://raw.githubusercontent.com/{repo}/{branch}/{rel}"))
    for rel, url in candidates:
        if not rel.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            continue
        try:
            head = client.s.get(url, timeout=TIMEOUT, stream=True)
        except Exception as e:  # noqa: BLE001
            print(f"  ! image probe failed {url}: {e}", file=sys.stderr)
            continue
        size = int(head.headers.get("Content-Length", 0))
        if head.status_code == 200 and 0 < size <= CFG["configs"]["max_image_bytes"]:
            return {"path_in_repo": rel, "url": url, "bytes": size}
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=None, help="edition date (YYYY-MM-DD), defaults to today in HKT")
    args = ap.parse_args()

    day = args.date or now(CFG["site"]["timezone"]).strftime("%Y-%m-%d")
    raw_dir = DATA / "raw" / day
    raw_dir.mkdir(parents=True, exist_ok=True)

    token = load_token()
    client = Client(token)
    print(f"HyprAtlas survey {day} (token: {'yes' if token else 'no'})")

    repo = CFG["github"]["main_repo"]
    sources = {
        "releases": fetch_releases(client, repo, 8),
        "issues": fetch_issues(client, repo, CFG["limits"]["issues"]),
        "discussions": fetch_discussions(client, repo, CFG["limits"]["discussions"]),
        "forum": fetch_forum(client, CFG["forum"]["pages"]),
        "news": fetch_news(client, CFG["news"]["limit"]),
        "wiki_commits": fetch_wiki_commits(client, CFG["github"]["wiki_repo"], CFG["limits"]["wiki_commits"]),
    }
    for name, items in sources.items():
        (raw_dir / f"{name}.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
        print(f"  {name}: {len(items)}")

    configs = fetch_config_candidates(client, CFG["configs"])
    (raw_dir / "configs.json").write_text(json.dumps(configs, ensure_ascii=False, indent=1))
    print(f"  configs: {len(configs)}")

    items_path = DATA / "items.json"
    reviewed = json.loads(items_path.read_text()) if items_path.exists() else []
    known_urls = {i["url"] for i in reviewed}
    # data/ignored.json is the editor's record of reviewed-and-skipped candidates
    # (superseded duplicates, bot artefacts). Without this filter they come back
    # in staging every day until they fall out of the freshness window.
    ignored_path = DATA / "ignored.json"
    ignored_ids = set()
    if ignored_path.exists():
        ignored_ids = {e["id"] for e in json.loads(ignored_path.read_text()) if "id" in e}
    known_configs = set()
    configs_path = DATA / "configs.json"
    if configs_path.exists():
        known_configs = {c["full_name"] for c in json.loads(configs_path.read_text())}

    thread_window = CFG.get("staging", {}).get("thread_window_days", 3)
    publish_window = CFG.get("staging", {}).get("publish_window_days", 7)
    today = now(CFG["site"]["timezone"]).date()

    def fresh(item: dict) -> bool:
        stamp = item.get("updated_at") or item.get("published") or item.get("created_at")
        if not stamp:
            return False
        try:
            d = datetime.strptime(stamp[:10], "%Y-%m-%d").date()
        except ValueError:
            return False
        window = publish_window if item["kind"] in ("release", "news", "wiki") else thread_window
        return (today - d).days <= window

    candidates = []
    dropped = 0
    for name in ("releases", "issues", "discussions", "forum", "news", "wiki_commits"):
        for item in sources[name]:
            if item["url"] in known_urls or item.get("id") in ignored_ids:
                continue
            if not fresh(item):
                dropped += 1
                continue
            item["needs_summary"] = True
            candidates.append(item)

    # A daily edition is curated, not exhaustive. Keep the newest N per kind so one
    # run stays readable; older items inside the window fall out on later runs.
    caps = CFG.get("staging", {}).get("max_per_kind", {})
    candidates.sort(
        key=lambda x: x.get("updated_at") or x.get("published") or x.get("created_at") or "",
        reverse=True,
    )
    capped: list[dict] = []
    for kind, limit in caps.items():
        capped.extend([c for c in candidates if c["kind"] == kind][:limit])
    if caps:
        candidates = sorted(
            capped,
            key=lambda x: x.get("updated_at") or x.get("published") or x.get("created_at") or "",
            reverse=True,
        )

    new_configs = [c for c in configs if c["full_name"] not in known_configs and c["config_format"] != "unknown"]

    staging = {
        "date": day,
        "generated_at": iso(now("UTC")),
        "counts": {k: len(v) for k, v in sources.items()},
        "dropped_older_than_window": dropped,
        "items": candidates,
        "configs": new_configs,
        "open_issue_numbers": [i["number"] for i in sources["issues"]],
    }
    (DATA / "staging.json").write_text(json.dumps(staging, ensure_ascii=False, indent=1))

    print(f"staging: {len(candidates)} new items, {len(new_configs)} new configs -> data/staging.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
