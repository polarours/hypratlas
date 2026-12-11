#!/usr/bin/env python3
"""Render the HyprAtlas static site into docs/.

Reads data/items.json, data/configs.json, data/migration.json and
data/briefs/*.json. Requires jinja2 only.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TPL = ROOT / "templates"
DOCS = ROOT / "docs"
CFG = json.loads((ROOT / "config.json").read_text())
TZ = ZoneInfo(CFG["site"]["timezone"])

STATUS = {
    "open": ("开放", "Open"),
    "confirmed": ("已确认", "Confirmed"),
    "workaround": ("有绕行方案", "Workaround"),
    "fixed": ("已修复", "Fixed"),
    "answered": ("已有答复", "Answered"),
    "released": ("已发布", "Released"),
    "tracker": ("追踪器", "Tracker"),
    "unknown": ("待确认", "Unverified"),
}

KIND = {
    "issue": ("GitHub Issue", "GitHub Issue"),
    "discussion": ("讨论", "Discussion"),
    "forum": ("论坛", "Forum"),
    "release": ("版本", "Release"),
    "wiki": ("文档变更", "Wiki change"),
    "news": ("公告", "Announcement"),
}

FORMAT = {
    "lua": ("Lua 原生", "Lua-native"),
    "legacy": ("旧语法", "Legacy"),
    "mixed": ("混合", "Mixed"),
    "unknown": ("未知", "Unknown"),
}


def load(name: str, default):
    p = DATA / name
    if not p.exists():
        return default
    return json.loads(p.read_text())


def fmt_date(value: str | None, lang: str = "zh") -> str:
    if not value:
        return ""
    date = value[:10]
    try:
        d = datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        return date
    if lang == "zh":
        return f"{d.year} 年 {d.month} 月 {d.day} 日"
    return d.strftime("%B %d, %Y").replace(" 0", " ")


def days_ago(value: str | None) -> int | None:
    if not value:
        return None
    try:
        d = datetime.strptime(value[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return (datetime.now(timezone.utc) - d).days


def short(text: str, n: int = 160) -> str:
    if not text:
        return ""
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def ensure_screenshots(configs: list[dict]) -> None:
    """Copy license-clear, repo-committed screenshots into docs/assets/configs/."""
    cache = DATA / "assets" / "configs"
    cache.mkdir(parents=True, exist_ok=True)
    out = DOCS / "assets" / "configs"
    out.mkdir(parents=True, exist_ok=True)
    for c in configs:
        url = c.get("screenshot_url")
        if not url or not c.get("license"):
            continue
        ext = url.split("?")[0].rsplit(".", 1)[-1].lower()
        if ext not in ("png", "jpg", "jpeg", "webp", "gif"):
            continue
        name = f"{c['id']}.{ext}"
        local = cache / name
        if not local.exists():
            try:
                r = requests.get(
                    url,
                    headers={"User-Agent": "HyprAtlas/0.1"},
                    timeout=25,
                )
                if r.status_code == 200 and r.headers.get("Content-Type", "").startswith("image/"):
                    if len(r.content) <= 2_500_000:
                        local.write_bytes(r.content)
            except Exception as e:  # noqa: BLE001
                print(f"  ! screenshot {name}: {e}", file=sys.stderr)
        if local.exists():
            shutil.copyfile(local, out / name)
            c["screenshot_local"] = name


def tile_svg(seed: str, label: str, fmt: str) -> str:
    """Deterministic contour tile, original art generated from repo name."""
    h = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    rng = _Rng(h)
    w, ht = 640, 360
    paths = []
    for i in range(7):
        y0 = rng.uniform(-40, ht + 40)
        amp = rng.uniform(10, 46)
        freq = rng.uniform(0.006, 0.016)
        phase = rng.uniform(0, math.tau)
        pts = []
        for x in range(0, w + 20, 20):
            y = y0 + amp * math.sin(freq * x + phase) + rng.uniform(-2, 2)
            pts.append(f"{x},{y:.1f}")
        paths.append(f"M {' L '.join(pts)}")
    glow = rng.uniform(0.35, 0.72)
    return f"""<svg viewBox="0 0 {w} {ht}" class="tile-svg" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">
<defs><linearGradient id="g{seed[:4]}" x1="0" y1="0" x2="1" y2="1">
<stop offset="0" stop-color="#221913"/><stop offset="1" stop-color="#17110d"/></linearGradient></defs>
<rect width="{w}" height="{ht}" fill="url(#g{seed[:4]})"/>
<g fill="none" stroke="#f2b84b" stroke-opacity="{glow:.2f}" stroke-width="1">
{''.join(f'<path d="{p}"/>' for p in paths)}
</g>
<g fill="none" stroke="#7cffb2" stroke-opacity="0.38" stroke-width="1">
<circle cx="{rng.uniform(120, 520):.0f}" cy="{rng.uniform(80, 280):.0f}" r="{rng.uniform(16, 70):.0f}"/>
<circle cx="{rng.uniform(120, 520):.0f}" cy="{rng.uniform(80, 280):.0f}" r="{rng.uniform(40, 120):.0f}"/>
</g>
</svg>"""


class _Rng:
    """Tiny deterministic PRNG so tiles are stable across builds."""

    def __init__(self, seed: int):
        self.s = seed % (2**64) or 1

    def _next(self):
        self.s = (self.s * 6364136223846793005 + 1442695040888963407) % 2**64
        return self.s

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * (self._next() / 2**64)


def main() -> int:
    items = load("items.json", [])
    configs = load("configs.json", [])
    migration = load("migration.json", [])
    brief_dir = DATA / "briefs"
    briefs = []
    if brief_dir.exists():
        for p in sorted(brief_dir.glob("*.json"), reverse=True):
            briefs.append(json.loads(p.read_text()))

    for item in items:
        item.setdefault("tags", [])
        item["status_zh"], item["status_en"] = STATUS.get(item.get("status", "open"), STATUS["open"])
        item["kind_zh"], item["kind_en"] = KIND.get(item["kind"], (item["kind"], item["kind"]))
        item.setdefault("title_zh", item.get("title", ""))
        item.setdefault("summary_zh", "")
        item.setdefault("summary_en", "")
        item["date"] = (item.get("updated_at") or item.get("published") or item.get("first_seen") or "")[:10]
        item["ago"] = days_ago(item["date"])

    for c in configs:
        c["format_zh"], c["format_en"] = FORMAT.get(c.get("config_format", "unknown"), FORMAT["unknown"])
        c["compat_label_zh"] = "0.57 可用" if c.get("compat_057") else ("0.57 需迁移" if c.get("compat_057") is False else "0.57 未知")
        c["compat_label_en"] = "0.57 ready" if c.get("compat_057") else ("0.57 needs port" if c.get("compat_057") is False else "0.57 unknown")
        c["tile"] = tile_svg(c.get("full_name", ""), c.get("full_name", "")[:34], c.get("config_format", "?").upper())

    env = Environment(
        loader=FileSystemLoader(str(TPL)),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["fdate"] = fmt_date
    env.filters["short"] = short
    env.filters["date_only"] = lambda v: (v or "")[:10]

    now = datetime.now(TZ)
    stats = {
        "entries": len(items),
        "threads": sum(1 for i in items if i["kind"] in ("issue", "discussion", "forum")),
        "configs": len(configs),
        "editions": len(briefs),
        "lua": sum(1 for c in configs if c.get("config_format") in ("lua", "mixed")),
        "legacy": sum(1 for c in configs if c.get("config_format") == "legacy"),
    }
    base = dict(
        cfg=CFG,
        site=CFG["site"],
        stats=stats,
        now=now,
        today=now.strftime("%Y-%m-%d"),
        edition=briefs[0] if briefs else None,
        nav=[
            ("index.html", "测绘", "Survey"),
            ("issues.html", "问题库", "Issues"),
            ("configs.html", "配置库", "Configs"),
            ("migration.html", "迁移", "Migration"),
            ("briefs.html", "日报", "Editions"),
            ("about.html", "关于", "About"),
        ],
    )

    DOCS.mkdir(exist_ok=True)
    (DOCS / "assets").mkdir(parents=True, exist_ok=True)
    (DOCS / "api").mkdir(parents=True, exist_ok=True)
    ensure_screenshots(configs)

    def render(template: str, out: str, **kw):
        html = env.get_template(template).render(**base, **kw)
        (DOCS / out).write_text(html)
        print(f"  {out}: {len(html)} bytes")

    tags = sorted({t for i in items for t in i.get("tags", [])})
    render("index.html", "index.html", items=items, configs=configs, migration=migration, briefs=briefs, active="index.html")
    render(
        "issues.html",
        "issues.html",
        items=[i for i in items if i["kind"] in ("issue", "discussion", "forum", "wiki", "release", "news")],
        tags=tags,
        active="issues.html",
    )
    render("configs.html", "configs.html", configs=configs, active="configs.html")
    render("migration.html", "migration.html", migration=migration, active="migration.html")
    render("briefs.html", "briefs.html", briefs=briefs, active="briefs.html")
    render("about.html", "about.html", active="about.html")

    style = TPL / "style.css"
    shutil.copyfile(style, DOCS / "assets" / "style.css")
    app = TPL / "app.js"
    shutil.copyfile(app, DOCS / "assets" / "app.js")
    mark = TPL / "mark.svg"
    shutil.copyfile(mark, DOCS / "assets" / "mark.svg")
    shutil.copyfile(TPL / "fonts.css", DOCS / "assets" / "fonts.css")
    shutil.copytree(TPL / "fonts", DOCS / "assets" / "fonts", dirs_exist_ok=True)

    (DOCS / "api" / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1))
    (DOCS / "api" / "configs.json").write_text(json.dumps(configs, ensure_ascii=False, indent=1))
    (DOCS / "api" / "migration.json").write_text(json.dumps(migration, ensure_ascii=False, indent=1))
    (DOCS / "api" / "meta.json").write_text(
        json.dumps(
            {
                "site": CFG["site"]["name"],
                "generated_at": now.isoformat(),
                "counts": stats,
                "editions": [b["date"] for b in briefs],
            },
            ensure_ascii=False,
            indent=1,
        )
    )
    (DOCS / ".nojekyll").write_text("")

    print(f"\nrendered {len(list(DOCS.glob('*.html')))} pages, {stats}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
